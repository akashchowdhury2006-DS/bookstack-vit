from datetime import datetime, timedelta, timezone
import pytest
from pydantic import ValidationError
from app.schemas.auth import RegisterRequest
from app.schemas.staff import AddCopiesRequest, CreateBookRequest
from app.services.auth import hash_password, infer_role_from_email, verify_password
from app.services.loans import calculate_overdue_fine_inr


def test_vit_domain_validation_and_role_inference() -> None:
    student = RegisterRequest(
        reg_no=" 23bce0101 ",
        full_name="Aarav Sharma",
        email="aarav.sharma2023@vitstudent.ac.in",
        password="StrongPassword@2026",
        department=" scope ",
    )
    assert student.reg_no == "23BCE0101"
    assert student.department == "SCOPE"
    assert infer_role_from_email(str(student.email)) == "student"
    assert infer_role_from_email("ananya.rao@vit.ac.in") == "faculty"

    with pytest.raises(ValidationError):
        RegisterRequest(
            reg_no="23BCE0102",
            full_name="External User",
            email="user@gmail.com",
            password="StrongPassword@2026",
            department="SCOPE",
        )


def test_argon2_password_hash_round_trip() -> None:
    hashed = hash_password("CatExamPass@2026")
    assert hashed != "CatExamPass@2026"
    assert verify_password("CatExamPass@2026", hashed) is True
    assert verify_password("WrongPassword@2026", hashed) is False


def test_overdue_fine_inr_calculation() -> None:
    due = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)
    assert calculate_overdue_fine_inr(due, due, 5) == 0
    assert calculate_overdue_fine_inr(due, due - timedelta(hours=3), 5) == 0
    assert calculate_overdue_fine_inr(due, due + timedelta(minutes=1), 5) == 5
    assert calculate_overdue_fine_inr(due, due + timedelta(hours=25), 5) == 10


def test_book_and_barcode_validators() -> None:
    book = CreateBookRequest(
        isbn_13="9780078022159",
        title="Database System Concepts",
        authors="Silberschatz, Korth, Sudarshan",
        department="scope",
        shelf_code="cs-a12",
    )
    assert book.department == "SCOPE"
    assert book.shelf_code == "CS-A12"

    with pytest.raises(ValidationError):
        CreateBookRequest(
            isbn_13="978007802215X",
            title="Invalid ISBN",
            authors="Author",
            department="SCOPE",
            shelf_code="CS-A12",
        )

    with pytest.raises(ValidationError):
        AddCopiesRequest(barcodes=["VIT-001", "vit-001"])
