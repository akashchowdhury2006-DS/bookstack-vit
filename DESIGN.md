# BookStack Architecture & Design Decisions

## 1. Architecture Overview

- `app/routers/` - Request routing, query filters, response serialization, and role guards (`auth`, `books`, `loans`, `staff`).
- `app/schemas/` - Pydantic v2 input/output contracts (VIT domain checks, ISBN-13 digits, deduplicated barcodes).
- `app/services/` - Authentication (`auth.py`) and the transactional loan/waitlist/fine state machine (`loans.py`).
- `app/models/` - SQLAlchemy 2.0 declarative schema with `CHECK` and partial unique constraints.
- `app/jobs/` - Standalone `expire_holds` sweep releasing unclaimed reservations and promoting waitlisted borrowers.

## 2. Database Design

- `users` - Campus identity (`reg_no`, `email`, `password_hash`, `role` in `student | faculty | staff`, `department`).
- `books` - Shared bibliographic metadata (`isbn_13`, `title`, `authors`, `edition`, `publisher`, `department`, `course_codes`, `shelf_code`).
- `book_copies` - Physical barcoded inventory (`book_id`, `barcode`, `status` in `AVAILABLE | RESERVED | BORROWED | LOST | MAINTENANCE`, `condition`).
- `loans` - Reservation and loan lifecycle with partial unique index `uq_loans_active_copy` on `copy_id` where `status IN (RESERVED, BORROWED)`.
- `waitlist` - FIFO queue per title with partial unique index `uq_waitlist_active_user_book` on `(book_id, user_id)` where `status = WAITING`.
- `fines` - One-to-one fine ledger per overdue loan (`amount_inr`, `status` in `UNPAID | PAID | WAIVED`).
- `audit_logs` - Append-only JSONB audit trail for borrower and staff mutations.

## 3. API Structure

- `GET /health` - Service liveness probe.
- `POST /api/v1/auth/register`, `POST /api/v1/auth/login`, `POST /api/v1/auth/refresh`, `GET /api/v1/auth/me`
- `GET /api/v1/books`, `GET /api/v1/books/{book_id}` - Aggregated live counts (`total_copies`, `available_count`, `reserved_count`, `borrowed_count`).
- `POST /api/v1/loans`, `GET /api/v1/loans/me`, `GET /api/v1/loans/me/history`, `POST /api/v1/loans/{loan_id}/renew`, `POST /api/v1/books/{book_id}/waitlist`
- `POST /api/v1/staff/books`, `POST /api/v1/staff/books/{book_id}/copies`, `PATCH /api/v1/staff/copies/{copy_id}`, `POST /api/v1/staff/loans/{loan_id}/checkout`, `POST /api/v1/staff/loans/{loan_id}/return`, `GET /api/v1/staff/operations/overdue`

## 4. Key Decisions & Trade-offs

- **Title vs. physical copy split:** Separating `books` from `book_copies` supports exact barcode tracking at the desk and live availability counts without duplicating metadata.
- **Two-step reservation (`RESERVED` -> `BORROWED`):** Before CAT exams, a student can lock an available copy from a hostel for `HOLD_HOURS` (default 4 hours), while staff confirm physical handover at checkout.
- **PostgreSQL row locks over Redis locks:** Locking `users` (`SELECT ... FOR UPDATE`) followed by `book_copies` (`FOR UPDATE SKIP LOCKED`) enforces quotas and copy allocation inside one ACID transaction alongside `uq_loans_active_copy`.
- **Waitlist promotion:** Returning a copy or expiring an unclaimed hold promotes the oldest `WAITING` borrower in FIFO order and blocks renewals while a waitlist exists.

## 5. Assumptions

- Self-registration infers `student` for `@vitstudent.ac.in` and `faculty` for `@vit.ac.in`; `staff` accounts are provisioned via seed/admin tooling.
- Overdue fines accrue at `DAILY_FINE_INR` (default INR 5) per started 24-hour period past `due_date`.
