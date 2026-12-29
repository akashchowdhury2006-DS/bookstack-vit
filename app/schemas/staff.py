from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field, field_validator


class CreateBookRequest(BaseModel):
    isbn_13: str = Field(min_length=13, max_length=13, examples=["9780134685991"])
    title: str = Field(min_length=2, max_length=255, examples=["Effective Java"])
    authors: str = Field(min_length=2, max_length=255, examples=["Joshua Bloch"])
    edition: str = Field(default="1st", min_length=1, max_length=32, examples=["3rd"])
    publisher: str = Field(default="", max_length=120, examples=["Addison-Wesley"])
    department: str = Field(min_length=2, max_length=64, examples=["SCOPE"])
    course_codes: str = Field(default="", max_length=255, examples=["BCSE103E"])
    shelf_code: str = Field(min_length=2, max_length=32, examples=["CS-C09"])

    @field_validator("isbn_13")
    @classmethod
    def validate_isbn13(cls, value: str) -> str:
        digits = value.strip()
        if not digits.isdigit() or len(digits) != 13:
            raise ValueError("isbn_13 must be exactly 13 numeric digits.")
        return digits

    @field_validator("department", "shelf_code")
    @classmethod
    def uppercase_codes(cls, value: str) -> str:
        return value.strip().upper()


class AddCopiesRequest(BaseModel):
    barcodes: list[str] = Field(min_length=1, max_length=50, examples=[["VIT-JAVA-001", "VIT-JAVA-002"]])
    condition: str = Field(default="GOOD", min_length=2, max_length=32)

    @field_validator("barcodes")
    @classmethod
    def clean_barcodes(cls, values: list[str]) -> list[str]:
        cleaned = [v.strip().upper() for v in values if v.strip()]
        if not cleaned or len(cleaned) != len(set(cleaned)):
            raise ValueError("Provide non-empty, unique barcodes.")
        return cleaned


class UpdateCopyStatusRequest(BaseModel):
    status: Literal["AVAILABLE", "MAINTENANCE", "LOST"]
    condition: str | None = Field(default=None, min_length=2, max_length=32)


class OverdueLoanRow(BaseModel):
    loan_id: int
    user_id: int
    reg_no: str
    book_id: int
    title: str
    copy_id: int
    barcode: str
    due_date: datetime
    estimated_fine_inr: int
