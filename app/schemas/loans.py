from datetime import datetime
from pydantic import BaseModel, ConfigDict


class ReserveLoanRequest(BaseModel):
    book_id: int


class FineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    loan_id: int
    amount_inr: int
    status: str
    assessed_at: datetime
    paid_at: datetime | None


class LoanOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    copy_id: int
    book_id: int
    status: str
    reserved_at: datetime
    hold_expires_at: datetime
    borrowed_at: datetime | None
    due_date: datetime | None
    returned_at: datetime | None
    renew_count: int
    fine: FineOut | None = None


class LoanHistoryResponse(BaseModel):
    items: list[LoanOut]
    total: int
    page: int
    page_size: int


class WaitlistOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    book_id: int
    user_id: int
    status: str
    created_at: datetime
    notified_at: datetime | None
