from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session
from app.db import get_db
from app.models import Book, BookCopy, User
from app.schemas.books import BookAvailabilityOut, BookDetailOut, BookListResponse, CopySummary
from app.services.auth import get_current_user

router = APIRouter(prefix="/api/v1/books", tags=["Catalogue"])


def _copy_counts_subquery():
    return (
        select(
            BookCopy.book_id.label("book_id"),
            func.count(BookCopy.id).label("total_copies"),
            func.coalesce(
                func.sum(case((BookCopy.status == "AVAILABLE", 1), else_=0)), 0
            ).label("available_count"),
            func.coalesce(
                func.sum(case((BookCopy.status == "RESERVED", 1), else_=0)), 0
            ).label("reserved_count"),
            func.coalesce(
                func.sum(case((BookCopy.status == "BORROWED", 1), else_=0)), 0
            ).label("borrowed_count"),
        )
        .group_by(BookCopy.book_id)
        .subquery()
    )


def _to_availability(row) -> BookAvailabilityOut:
    book: Book = row[0]
    return BookAvailabilityOut(
        id=book.id,
        isbn_13=book.isbn_13,
        title=book.title,
        authors=book.authors,
        edition=book.edition,
        publisher=book.publisher,
        department=book.department,
        course_codes=book.course_codes,
        shelf_code=book.shelf_code,
        total_copies=int(row.total_copies or 0),
        available_count=int(row.available_count or 0),
        reserved_count=int(row.reserved_count or 0),
        borrowed_count=int(row.borrowed_count or 0),
    )


@router.get("", response_model=BookListResponse)
def list_books(
    q: str | None = Query(default=None, max_length=120, description="Search title, author, ISBN-13, or course code"),
    department: str | None = Query(default=None, max_length=64),
    course_code: str | None = Query(default=None, max_length=32),
    available_only: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BookListResponse:
    counts = _copy_counts_subquery()
    available_expr = func.coalesce(counts.c.available_count, 0)

    filters = []
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        filters.append(
            or_(
                Book.title.ilike(pattern),
                Book.authors.ilike(pattern),
                Book.isbn_13.ilike(pattern),
                Book.course_codes.ilike(pattern),
            )
        )
    if department and department.strip():
        filters.append(func.upper(Book.department) == department.strip().upper())
    if course_code and course_code.strip():
        filters.append(Book.course_codes.ilike(f"%{course_code.strip().upper()}%"))
    if available_only:
        filters.append(available_expr > 0)

    total = db.scalar(
        select(func.count(Book.id))
        .outerjoin(counts, counts.c.book_id == Book.id)
        .where(*filters)
    ) or 0

    rows = db.execute(
        select(
            Book,
            func.coalesce(counts.c.total_copies, 0).label("total_copies"),
            available_expr.label("available_count"),
            func.coalesce(counts.c.reserved_count, 0).label("reserved_count"),
            func.coalesce(counts.c.borrowed_count, 0).label("borrowed_count"),
        )
        .outerjoin(counts, counts.c.book_id == Book.id)
        .where(*filters)
        .order_by(Book.title.asc(), Book.id.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    return BookListResponse(
        items=[_to_availability(row) for row in rows],
        total=int(total),
        page=page,
        page_size=page_size,
    )


@router.get("/{book_id}", response_model=BookDetailOut)
def get_book_detail(
    book_id: int,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BookDetailOut:
    counts = _copy_counts_subquery()
    row = db.execute(
        select(
            Book,
            func.coalesce(counts.c.total_copies, 0).label("total_copies"),
            func.coalesce(counts.c.available_count, 0).label("available_count"),
            func.coalesce(counts.c.reserved_count, 0).label("reserved_count"),
            func.coalesce(counts.c.borrowed_count, 0).label("borrowed_count"),
        )
        .outerjoin(counts, counts.c.book_id == Book.id)
        .where(Book.id == book_id)
    ).first()

    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Book not found.",
        )

    copies = db.scalars(
        select(BookCopy).where(BookCopy.book_id == book_id).order_by(BookCopy.id.asc())
    ).all()

    base = _to_availability(row)
    return BookDetailOut(
        **base.model_dump(),
        copies=[CopySummary.model_validate(c) for c in copies],
    )
