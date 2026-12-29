import math
from datetime import datetime, timedelta, timezone
from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.config import Settings, get_settings
from app.models import AuditLog, Book, BookCopy, Fine, Loan, User, Waitlist


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def role_limits(role: str, settings: Settings) -> tuple[int, int]:
    if role == "faculty":
        return settings.faculty_max_active, settings.faculty_loan_days
    return settings.student_max_active, settings.student_loan_days


def calculate_overdue_fine_inr(due_date: datetime, returned_at: datetime, daily_rate_inr: int) -> int:
    if returned_at <= due_date:
        return 0
    overdue_seconds = (returned_at - due_date).total_seconds()
    overdue_days = math.ceil(overdue_seconds / 86400)
    return overdue_days * daily_rate_inr


def record_audit(
    db: Session,
    actor_id: int | None,
    action: str,
    entity_type: str,
    entity_id: int,
    payload: dict[str, object] | None = None,
) -> None:
    db.add(
        AuditLog(
            actor_id=actor_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            payload=payload or {},
        )
    )


def _promote_waitlist_or_release(
    db: Session,
    copy: BookCopy,
    now: datetime,
    settings: Settings,
) -> Loan | None:
    next_entry = db.scalar(
        select(Waitlist)
        .where(Waitlist.book_id == copy.book_id, Waitlist.status == "WAITING")
        .order_by(Waitlist.created_at.asc(), Waitlist.id.asc())
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if next_entry is None:
        copy.status = "AVAILABLE"
        return None

    next_entry.status = "PROMOTED"
    next_entry.notified_at = now
    copy.status = "RESERVED"
    promoted_loan = Loan(
        user_id=next_entry.user_id,
        copy_id=copy.id,
        book_id=copy.book_id,
        status="RESERVED",
        reserved_at=now,
        hold_expires_at=now + timedelta(hours=settings.hold_hours),
    )
    db.add(promoted_loan)
    db.flush()
    record_audit(
        db,
        actor_id=None,
        action="WAITLIST_PROMOTED",
        entity_type="loan",
        entity_id=promoted_loan.id,
        payload={"waitlist_id": next_entry.id, "copy_id": copy.id},
    )
    return promoted_loan


def reserve_copy(db: Session, user: User, book_id: int) -> Loan:
    settings = get_settings()
    book = db.scalar(select(Book).where(Book.id == book_id))
    if book is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Book not found.")

    db.execute(select(User.id).where(User.id == user.id).with_for_update())

    max_active, _ = role_limits(user.role, settings)
    active_count = db.scalar(
        select(func.count(Loan.id)).where(
            Loan.user_id == user.id,
            Loan.status.in_(("RESERVED", "BORROWED")),
        )
    ) or 0
    if active_count >= max_active:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Active borrow limit ({max_active}) reached.",
        )

    duplicate = db.scalar(
        select(Loan.id).where(
            Loan.user_id == user.id,
            Loan.book_id == book_id,
            Loan.status.in_(("RESERVED", "BORROWED")),
        )
    )
    if duplicate is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You already hold or borrowed a copy of this title.",
        )

    copy = db.scalar(
        select(BookCopy)
        .where(BookCopy.book_id == book_id, BookCopy.status == "AVAILABLE")
        .order_by(BookCopy.id.asc())
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if copy is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No copies currently available. Join the waitlist instead.",
        )

    now = utcnow()
    copy.status = "RESERVED"
    loan = Loan(
        user_id=user.id,
        copy_id=copy.id,
        book_id=book_id,
        status="RESERVED",
        reserved_at=now,
        hold_expires_at=now + timedelta(hours=settings.hold_hours),
    )
    db.add(loan)
    db.flush()
    record_audit(
        db,
        actor_id=user.id,
        action="LOAN_RESERVED",
        entity_type="loan",
        entity_id=loan.id,
        payload={"book_id": book_id, "copy_id": copy.id},
    )
    db.commit()
    db.refresh(loan)
    return loan


def renew_loan(db: Session, user: User, loan_id: int) -> Loan:
    settings = get_settings()
    loan = db.scalar(select(Loan).where(Loan.id == loan_id).with_for_update())
    if loan is None or loan.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Loan not found.")

    if loan.status != "BORROWED" or loan.due_date is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only actively borrowed loans can be renewed.",
        )
    if loan.renew_count >= settings.max_renewals:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Maximum renewal limit ({settings.max_renewals}) reached.",
        )

    waiting = db.scalar(
        select(func.count(Waitlist.id)).where(
            Waitlist.book_id == loan.book_id,
            Waitlist.status == "WAITING",
        )
    ) or 0
    if waiting > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Renewal blocked because another borrower is on the waitlist.",
        )

    _, loan_days = role_limits(user.role, settings)
    loan.due_date = loan.due_date + timedelta(days=loan_days)
    loan.renew_count += 1
    record_audit(
        db,
        actor_id=user.id,
        action="LOAN_RENEWED",
        entity_type="loan",
        entity_id=loan.id,
        payload={"renew_count": loan.renew_count, "due_date": loan.due_date.isoformat()},
    )
    db.commit()
    db.refresh(loan)
    return loan


def join_waitlist(db: Session, user: User, book_id: int) -> Waitlist:
    book = db.scalar(select(Book).where(Book.id == book_id))
    if book is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Book not found.")

    available = db.scalar(
        select(func.count(BookCopy.id)).where(
            BookCopy.book_id == book_id,
            BookCopy.status == "AVAILABLE",
        )
    ) or 0
    if available > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Copies are currently available. Reserve a copy directly.",
        )

    existing = db.scalar(
        select(Waitlist).where(
            Waitlist.book_id == book_id,
            Waitlist.user_id == user.id,
            Waitlist.status == "WAITING",
        )
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You are already on the waitlist for this title.",
        )

    entry = Waitlist(book_id=book_id, user_id=user.id, status="WAITING")
    db.add(entry)
    db.flush()
    record_audit(
        db,
        actor_id=user.id,
        action="WAITLIST_JOINED",
        entity_type="waitlist",
        entity_id=entry.id,
        payload={"book_id": book_id},
    )
    db.commit()
    db.refresh(entry)
    return entry


def checkout_loan(db: Session, staff_user: User, loan_id: int) -> Loan:
    settings = get_settings()
    loan = db.scalar(select(Loan).where(Loan.id == loan_id).with_for_update())
    if loan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Loan not found.")
    if loan.status != "RESERVED":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot check out loan in status {loan.status}.",
        )

    now = utcnow()
    if loan.hold_expires_at < now:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Reservation hold has expired.",
        )

    borrower = db.scalar(select(User).where(User.id == loan.user_id))
    copy = db.scalar(select(BookCopy).where(BookCopy.id == loan.copy_id).with_for_update())
    if borrower is None or copy is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Loan target missing.")

    _, loan_days = role_limits(borrower.role, settings)
    loan.status = "BORROWED"
    loan.borrowed_at = now
    loan.due_date = now + timedelta(days=loan_days)
    copy.status = "BORROWED"

    record_audit(
        db,
        actor_id=staff_user.id,
        action="LOAN_CHECKED_OUT",
        entity_type="loan",
        entity_id=loan.id,
        payload={"copy_id": copy.id, "due_date": loan.due_date.isoformat()},
    )
    db.commit()
    db.refresh(loan)
    return loan


def return_loan(db: Session, staff_user: User, loan_id: int) -> tuple[Loan, Fine | None]:
    settings = get_settings()
    loan = db.scalar(select(Loan).where(Loan.id == loan_id).with_for_update())
    if loan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Loan not found.")
    if loan.status != "BORROWED" or loan.due_date is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot return loan in status {loan.status}.",
        )

    copy = db.scalar(select(BookCopy).where(BookCopy.id == loan.copy_id).with_for_update())
    if copy is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Book copy missing.")

    now = utcnow()
    loan.status = "RETURNED"
    loan.returned_at = now

    fine: Fine | None = None
    amount = calculate_overdue_fine_inr(loan.due_date, now, settings.daily_fine_inr)
    if amount > 0:
        fine = Fine(loan_id=loan.id, amount_inr=amount, status="UNPAID", assessed_at=now)
        db.add(fine)
        db.flush()

    _promote_waitlist_or_release(db, copy, now, settings)
    record_audit(
        db,
        actor_id=staff_user.id,
        action="LOAN_RETURNED",
        entity_type="loan",
        entity_id=loan.id,
        payload={"copy_id": copy.id, "fine_inr": amount},
    )
    db.commit()
    db.refresh(loan)
    if fine is not None:
        db.refresh(fine)
    return loan, fine


def expire_stale_holds(db: Session, now: datetime | None = None) -> int:
    settings = get_settings()
    cutoff = now or utcnow()
    expired_loans = db.scalars(
        select(Loan)
        .where(Loan.status == "RESERVED", Loan.hold_expires_at < cutoff)
        .with_for_update(skip_locked=True)
    ).all()

    count = 0
    for loan in expired_loans:
        copy = db.scalar(select(BookCopy).where(BookCopy.id == loan.copy_id).with_for_update())
        loan.status = "EXPIRED"
        if copy is not None and copy.status == "RESERVED":
            _promote_waitlist_or_release(db, copy, cutoff, settings)
        record_audit(
            db,
            actor_id=None,
            action="LOAN_HOLD_EXPIRED",
            entity_type="loan",
            entity_id=loan.id,
            payload={"copy_id": loan.copy_id},
        )
        count += 1

    if count > 0:
        db.commit()
    return count
