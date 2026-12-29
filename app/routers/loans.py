from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.db import get_db
from app.models import Fine, Loan, User, Waitlist
from app.schemas.loans import (
    FineOut,
    LoanHistoryResponse,
    LoanOut,
    ReserveLoanRequest,
    WaitlistOut,
)
from app.services.auth import require_roles
from app.services.loans import join_waitlist, renew_loan, reserve_copy

router = APIRouter(prefix="/api/v1", tags=["Loans & Waitlist"])


def _serialize_loan(db: Session, loan: Loan) -> LoanOut:
    fine = db.scalar(select(Fine).where(Fine.loan_id == loan.id))
    data = LoanOut.model_validate(loan)
    if fine is not None:
        data.fine = FineOut.model_validate(fine)
    return data


@router.post("/loans", response_model=LoanOut, status_code=status.HTTP_201_CREATED)
def create_reservation(
    payload: ReserveLoanRequest,
    current_user: User = Depends(require_roles("student", "faculty")),
    db: Session = Depends(get_db),
) -> LoanOut:
    loan = reserve_copy(db, current_user, payload.book_id)
    return _serialize_loan(db, loan)


@router.get("/loans/me", response_model=list[LoanOut])
def my_active_loans(
    current_user: User = Depends(require_roles("student", "faculty")),
    db: Session = Depends(get_db),
) -> list[LoanOut]:
    loans = db.scalars(
        select(Loan)
        .where(
            Loan.user_id == current_user.id,
            Loan.status.in_(("RESERVED", "BORROWED")),
        )
        .order_by(Loan.reserved_at.desc(), Loan.id.desc())
    ).all()
    return [_serialize_loan(db, loan) for loan in loans]


@router.get("/loans/me/history", response_model=LoanHistoryResponse)
def my_loan_history(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(require_roles("student", "faculty")),
    db: Session = Depends(get_db),
) -> LoanHistoryResponse:
    total = db.scalar(
        select(func.count(Loan.id)).where(Loan.user_id == current_user.id)
    ) or 0
    loans = db.scalars(
        select(Loan)
        .where(Loan.user_id == current_user.id)
        .order_by(Loan.reserved_at.desc(), Loan.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return LoanHistoryResponse(
        items=[_serialize_loan(db, loan) for loan in loans],
        total=int(total),
        page=page,
        page_size=page_size,
    )


@router.post("/loans/{loan_id}/renew", response_model=LoanOut)
def renew_my_loan(
    loan_id: int,
    current_user: User = Depends(require_roles("student", "faculty")),
    db: Session = Depends(get_db),
) -> LoanOut:
    loan = renew_loan(db, current_user, loan_id)
    return _serialize_loan(db, loan)


@router.post("/books/{book_id}/waitlist", response_model=WaitlistOut, status_code=status.HTTP_201_CREATED)
def enter_waitlist(
    book_id: int,
    current_user: User = Depends(require_roles("student", "faculty")),
    db: Session = Depends(get_db),
) -> Waitlist:
    return join_waitlist(db, current_user, book_id)
