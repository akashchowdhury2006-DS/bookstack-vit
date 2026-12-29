from pwdlib import PasswordHash
from sqlalchemy import select
from app.db import SessionLocal
from app.models import Book, BookCopy, User

password_hasher = PasswordHash.recommended()

SEED_USERS = [
    ("LIB001", "Central Library Desk", "librarian@vit.ac.in", "StaffPass@2026", "staff", "LIBRARY"),
    ("FAC101", "Dr. Ananya Rao", "ananya.rao@vit.ac.in", "FacultyPass@2026", "faculty", "SCOPE"),
    ("23BCE0101", "Aarav Sharma", "aarav.sharma2023@vitstudent.ac.in", "StudentPass@2026", "student", "SCOPE"),
    ("23BEC0204", "Diya Nair", "diya.nair2023@vitstudent.ac.in", "StudentPass@2026", "student", "SENSE"),
]

SEED_BOOKS = [
    (
        "9780078022159",
        "Database System Concepts",
        "Abraham Silberschatz, Henry F. Korth, S. Sudarshan",
        "7th",
        "McGraw Hill",
        "SCOPE",
        "BCSE302L,BCSE302P",
        "CS-A12",
        ["VIT-DBMS-001", "VIT-DBMS-002", "VIT-DBMS-003"],
    ),
    (
        "9780262046305",
        "Introduction to Algorithms",
        "Thomas H. Cormen, Charles E. Leiserson, Ronald L. Rivest, Clifford Stein",
        "4th",
        "MIT Press",
        "SCOPE",
        "BCSE204L",
        "CS-B04",
        ["VIT-CLRS-001", "VIT-CLRS-002"],
    ),
    (
        "9781119456339",
        "Advanced Engineering Mathematics",
        "Erwin Kreyszig",
        "10th",
        "Wiley",
        "SAS",
        "BMAT101L,BMAT201L",
        "MA-C02",
        ["VIT-MATH-001", "VIT-MATH-002"],
    ),
    (
        "9780134217314",
        "Microelectronic Circuits",
        "Adel S. Sedra, Kenneth C. Smith",
        "8th",
        "Oxford University Press",
        "SENSE",
        "BECE204L",
        "EC-D07",
        ["VIT-ECKT-001"],
    ),
]


def run_seed() -> None:
    with SessionLocal() as db:
        for reg_no, full_name, email, raw_password, role, dept in SEED_USERS:
            existing = db.scalar(select(User).where(User.email == email))
            if existing is None:
                db.add(
                    User(
                        reg_no=reg_no,
                        full_name=full_name,
                        email=email,
                        password_hash=password_hasher.hash(raw_password),
                        role=role,
                        department=dept,
                    )
                )

        for isbn, title, authors, edition, publisher, dept, codes, shelf, barcodes in SEED_BOOKS:
            book = db.scalar(select(Book).where(Book.isbn_13 == isbn))
            if book is None:
                book = Book(
                    isbn_13=isbn,
                    title=title,
                    authors=authors,
                    edition=edition,
                    publisher=publisher,
                    department=dept,
                    course_codes=codes,
                    shelf_code=shelf,
                )
                db.add(book)
                db.flush()

            for code in barcodes:
                copy_exists = db.scalar(select(BookCopy).where(BookCopy.barcode == code))
                if copy_exists is None:
                    db.add(BookCopy(book_id=book.id, barcode=code, status="AVAILABLE"))

        db.commit()
    print("Seed completed.")


if __name__ == "__main__":
    run_seed()
