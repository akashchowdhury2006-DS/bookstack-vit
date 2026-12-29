from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.config import get_settings
from app.db import get_db
from app.models import Book, BookCopy, Loan, User
from app.schemas.books import CopySummary
from app.schemas.loans import FineOut, LoanOut
from app.schemas.staff import (
    AddCopiesRequest,
    CreateBookRequest,
    OverdueLoanRow,
    UpdateCopyStatusRequest,
)
from app.services.auth import require_roles
from app.services.loans import (
    calculate_overdue_fine_inr,
    checkout_loan,
    record_audit,
    return_loan,
    utcnow,
)

router = APIRouter(prefix="/api/v1/staff", tags=["Staff Operations"])


@router.post("/books", status_code=status.HTTP_201_CREATED)
def add_book(
    payload: CreateBookRequest,
    staff: User = Depends(require_roles("staff")),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    existing = db.scalar(select(Book).where(Book.isbn_13 == payload.isbn_13))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A catalogue title with this ISBN-13 already exists.",
        )

    book = Book(
        isbn_13=payload.isbn_13,
        title=payload.title.strip(),
        authors=payload.authors.strip(),
        edition=payload.edition.strip(),
        publisher=payload.publisher.strip(),
        department=payload.department,
        course_codes=payload.course_codes.strip().upper(),
        shelf_code=payload.shelf_code,
    )
    db.add(book)
    db.flush()
    record_audit(
        db,
        actor_id=staff.id,
        action="BOOK_CREATED",
        entity_type="book",
        entity_id=book.id,
        payload={"isbn_13": book.isbn_13, "title": book.title},
    )
    db.commit()
    db.refresh(book)
    return {
        "id": book.id,
        "isbn_13": book.isbn_13,
        "title": book.title,
        "department": book.department,
        "shelf_code": book.shelf_code,
    }


@router.post("/books/{book_id}/copies", response_model=list[CopySummary], status_code=status.HTTP_201_CREATED)
def add_book_copies(
    book_id: int,
    payload: AddCopiesRequest,
    staff: User = Depends(require_roles("staff")),
    db: Session = Depends(get_db),
) -> list[BookCopy]:
    book = db.scalar(select(Book).where(Book.id == book_id))
    if book is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Book not found.")

    clashes = db.scalars(
        select(BookCopy.barcode).where(BookCopy.barcode.in_(payload.barcodes))
    ).all()
    if clashes:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Barcode(s) already registered: {', '.join(clashes)}",
        )

    created: list[BookCopy] = []
    for barcode in payload.barcodes:
        copy = BookCopy(
            book_id=book_id,
            barcode=barcode,
            status="AVAILABLE",
            condition=payload.condition.strip().upper(),
        )
        db.add(copy)
        created.append(copy)
    db.flush()

    record_audit(
        db,
        actor_id=staff.id,
        action="COPIES_ADDED",
        entity_type="book",
        entity_id=book_id,
        payload={"barcodes": payload.barcodes},
    )
    db.commit()
    for copy in created:
        db.refresh(copy)
    return created


@router.patch("/copies/{copy_id}", response_model=CopySummary)
def update_copy_status(
    copy_id: int,
    payload: UpdateCopyStatusRequest,
    staff: User = Depends(require_roles("staff")),
    db: Session = Depends(get_db),
) -> BookCopy:
    copy = db.scalar(select(BookCopy).where(BookCopy.id == copy_id).with_for_update())
    if copy is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Book copy not found.")
    if copy.status in ("RESERVED", "BORROWED"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot manually change copy while status is {copy.status}.",
        )

    old_status = copy.status
    copy.status = payload.status
    if payload.condition is not None:
        copy.condition = payload.condition.strip().upper()

    record_audit(
        db,
        actor_id=staff.id,
        action="COPY_STATUS_UPDATED",
        entity_type="book_copy",
        entity_id=copy.id,
        payload={"from": old_status, "to": copy.status},
    )
    db.commit()
    db.refresh(copy)
    return copy


@router.post("/loans/{loan_id}/checkout", response_model=LoanOut)
def desk_checkout(
    loan_id: int,
    staff: User = Depends(require_roles("staff")),
    db: Session = Depends(get_db),
) -> LoanOut:
    loan = checkout_loan(db, staff, loan_id)
    return LoanOut.model_validate(loan)


@router.post("/loans/{loan_id}/return", response_model=LoanOut)
def desk_return(
    loan_id: int,
    staff: User = Depends(require_roles("staff")),
    db: Session = Depends(get_db),
) -> LoanOut:
    loan, fine = return_loan(db, staff, loan_id)
    result = LoanOut.model_validate(loan)
    if fine is not None:
        result.fine = FineOut.model_validate(fine)
    return result


@router.get("/operations/overdue", response_model=list[OverdueLoanRow])
def list_overdue_loans(
    _: User = Depends(require_roles("staff")),
    db: Session = Depends(get_db),
) -> list[OverdueLoanRow]:
    settings = get_settings()
    now = utcnow()
    rows = db.execute(
        select(Loan, User.reg_no, Book.title, BookCopy.barcode)
        .join(User, User.id == Loan.user_id)
        .join(Book, Book.id == Loan.book_id)
        .join(BookCopy, BookCopy.id == Loan.copy_id)
        .where(Loan.status == "BORROWED", Loan.due_date < now)
        .order_by(Loan.due_date.asc())
    ).all()

    return [
        OverdueLoanRow(
            loan_id=loan.id,
            user_id=loan.user_id,
            reg_no=reg_no,
            book_id=loan.book_id,
            title=title,
            copy_id=loan.copy_id,
            barcode=barcode,
            due_date=loan.due_date,
            estimated_fine_inr=calculate_overdue_fine_inr(
                loan.due_date, now, settings.daily_fine_inr
            ),
        )
        for loan, reg_no, title, barcode in rows
        if loan.due_date is not None
    ]
