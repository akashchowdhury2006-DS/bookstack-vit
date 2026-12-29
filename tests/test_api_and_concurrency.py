from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker
from app.main import app
from app.models import Book, BookCopy, Loan, User
from app.services.auth import hash_password, issue_token_pair
from app.services.loans import expire_stale_holds, utcnow


def _auth_header(user: User) -> dict[str, str]:
    tokens = issue_token_pair(user)
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def _seed_actors_and_book(db: Session, copy_count: int = 1) -> tuple[User, list[User], Book]:
    staff = User(
        reg_no="LIB900",
        full_name="Desk Staff",
        email="desk900@vit.ac.in",
        password_hash=hash_password("StaffPass@2026"),
        role="staff",
        department="LIBRARY",
    )
    students = [
        User(
            reg_no=f"23BCE100{i}",
            full_name=f"Student {i}",
            email=f"student{i}@vitstudent.ac.in",
            password_hash=hash_password("StudentPass@2026"),
            role="student",
            department="SCOPE",
        )
        for i in range(1, 6)
    ]
    book = Book(
        isbn_13="9780078022159",
        title="Database System Concepts",
        authors="Silberschatz, Korth, Sudarshan",
        edition="7th",
        publisher="McGraw Hill",
        department="SCOPE",
        course_codes="BCSE302L",
        shelf_code="CS-A12",
    )
    db.add_all([staff, *students, book])
    db.flush()
    for idx in range(1, copy_count + 1):
        db.add(BookCopy(book_id=book.id, barcode=f"VIT-DBMS-90{idx}", status="AVAILABLE"))
    db.commit()
    return staff, students, book


def test_parallel_students_racing_for_last_copy(session_factory: sessionmaker[Session]) -> None:
    with session_factory() as db:
        _, students, book = _seed_actors_and_book(db, copy_count=1)
        headers = [_auth_header(s) for s in students]
        book_id = book.id

    def _attempt(hdr: dict[str, str]) -> int:
        with TestClient(app) as local_client:
            resp = local_client.post("/api/v1/loans", json={"book_id": book_id}, headers=hdr)
            return resp.status_code

    with ThreadPoolExecutor(max_workers=5) as pool:
        statuses = sorted(pool.map(_attempt, headers))

    assert statuses == [201, 409, 409, 409, 409]


def test_rbac_duplicate_waitlist_renewal_fine_and_expiry(
    client: TestClient,
    session_factory: sessionmaker[Session],
) -> None:
    with session_factory() as db:
        staff, students, book = _seed_actors_and_book(db, copy_count=1)
        staff_hdr = _auth_header(staff)
        s1_hdr = _auth_header(students[0])
        s2_hdr = _auth_header(students[1])
        book_id = book.id

    forbidden = client.post(
        "/api/v1/staff/books",
        json={
            "isbn_13": "9780262046305",
            "title": "Introduction to Algorithms",
            "authors": "Cormen et al.",
            "department": "SCOPE",
            "shelf_code": "CS-B04",
        },
        headers=s1_hdr,
    )
    assert forbidden.status_code == 403

    r1 = client.post("/api/v1/loans", json={"book_id": book_id}, headers=s1_hdr)
    assert r1.status_code == 201
    loan_id = r1.json()["id"]

    dup = client.post("/api/v1/loans", json={"book_id": book_id}, headers=s1_hdr)
    assert dup.status_code == 409

    wl = client.post(f"/api/v1/books/{book_id}/waitlist", headers=s2_hdr)
    assert wl.status_code == 201

    checkout = client.post(f"/api/v1/staff/loans/{loan_id}/checkout", headers=staff_hdr)
    assert checkout.status_code == 200
    assert checkout.json()["status"] == "BORROWED"

    blocked_renew = client.post(f"/api/v1/loans/{loan_id}/renew", headers=s1_hdr)
    assert blocked_renew.status_code == 409

    with session_factory() as db:
        loan_row = db.scalar(select(Loan).where(Loan.id == loan_id))
        assert loan_row is not None
        loan_row.due_date = utcnow() - timedelta(hours=30)
        db.commit()

    returned = client.post(f"/api/v1/staff/loans/{loan_id}/return", headers=staff_hdr)
    assert returned.status_code == 200
    assert returned.json()["status"] == "RETURNED"
    assert returned.json()["fine"]["amount_inr"] == 10

    s2_active = client.get("/api/v1/loans/me", headers=s2_hdr)
    assert s2_active.status_code == 200
    assert len(s2_active.json()) == 1
    assert s2_active.json()[0]["status"] == "RESERVED"

    with session_factory() as db:
        released = expire_stale_holds(db, now=utcnow() + timedelta(hours=10))
        assert released == 1
