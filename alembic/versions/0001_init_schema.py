"""init schema

Revision ID: 0001_init_schema
Revises:
Create Date: 2026-12-29 12:00:00
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0001_init_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("reg_no", sa.String(32), nullable=False, unique=True),
        sa.Column("full_name", sa.String(120), nullable=False),
        sa.Column("email", sa.String(255), nullable=False, unique=True),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("role", sa.String(16), nullable=False, server_default="student"),
        sa.Column("department", sa.String(64), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("role IN ('student', 'faculty', 'staff')", name="ck_users_role"),
    )
    op.create_index("ix_users_reg_no", "users", ["reg_no"], unique=True)
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "books",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("isbn_13", sa.String(13), nullable=False, unique=True),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("authors", sa.String(255), nullable=False),
        sa.Column("edition", sa.String(32), nullable=False, server_default="1st"),
        sa.Column("publisher", sa.String(120), nullable=False, server_default=""),
        sa.Column("department", sa.String(64), nullable=False),
        sa.Column("course_codes", sa.String(255), nullable=False, server_default=""),
        sa.Column("shelf_code", sa.String(32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_books_isbn_13", "books", ["isbn_13"], unique=True)
    op.create_index("ix_books_title", "books", ["title"])
    op.create_index("ix_books_department", "books", ["department"])
    op.create_index("ix_books_course_codes", "books", ["course_codes"])

    op.create_table(
        "book_copies",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("book_id", sa.Integer(), sa.ForeignKey("books.id", ondelete="CASCADE"), nullable=False),
        sa.Column("barcode", sa.String(64), nullable=False, unique=True),
        sa.Column("status", sa.String(16), nullable=False, server_default="AVAILABLE"),
        sa.Column("condition", sa.String(32), nullable=False, server_default="GOOD"),
        sa.Column("acquired_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "status IN ('AVAILABLE', 'RESERVED', 'BORROWED', 'LOST', 'MAINTENANCE')",
            name="ck_book_copies_status",
        ),
    )
    op.create_index("ix_book_copies_book_status", "book_copies", ["book_id", "status"])

    op.create_table(
        "loans",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("copy_id", sa.Integer(), sa.ForeignKey("book_copies.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("book_id", sa.Integer(), sa.ForeignKey("books.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="RESERVED"),
        sa.Column("reserved_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("hold_expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("borrowed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("due_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("returned_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("renew_count", sa.Integer(), nullable=False, server_default="0"),
        sa.CheckConstraint(
            "status IN ('RESERVED', 'BORROWED', 'RETURNED', 'EXPIRED', 'CANCELLED')",
            name="ck_loans_status",
        ),
    )
    op.create_index(
        "uq_loans_active_copy",
        "loans",
        ["copy_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('RESERVED', 'BORROWED')"),
    )
    op.create_index("ix_loans_user_status", "loans", ["user_id", "status"])

    op.create_table(
        "waitlist",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("book_id", sa.Integer(), sa.ForeignKey("books.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="WAITING"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("notified_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('WAITING', 'PROMOTED', 'CANCELLED', 'FULFILLED')",
            name="ck_waitlist_status",
        ),
    )
    op.create_index(
        "uq_waitlist_active_user_book",
        "waitlist",
        ["book_id", "user_id"],
        unique=True,
        postgresql_where=sa.text("status = 'WAITING'"),
    )

    op.create_table(
        "fines",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("loan_id", sa.Integer(), sa.ForeignKey("loans.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("amount_inr", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="UNPAID"),
        sa.Column("assessed_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status IN ('UNPAID', 'PAID', 'WAIVED')", name="ck_fines_status"),
        sa.CheckConstraint("amount_inr >= 0", name="ck_fines_amount_non_negative"),
    )

    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("actor_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("action", sa.String(64), nullable=False),
        sa.Column("entity_type", sa.String(32), nullable=False),
        sa.Column("entity_id", sa.Integer(), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_audit_logs_entity", "audit_logs", ["entity_type", "entity_id"])


def downgrade() -> None:
    op.drop_index("ix_audit_logs_entity", table_name="audit_logs")
    op.drop_table("audit_logs")
    op.drop_table("fines")
    op.drop_index("uq_waitlist_active_user_book", table_name="waitlist")
    op.drop_table("waitlist")
    op.drop_index("ix_loans_user_status", table_name="loans")
    op.drop_index("uq_loans_active_copy", table_name="loans")
    op.drop_table("loans")
    op.drop_index("ix_book_copies_book_status", table_name="book_copies")
    op.drop_table("book_copies")
    op.drop_index("ix_books_course_codes", table_name="books")
    op.drop_index("ix_books_department", table_name="books")
    op.drop_index("ix_books_title", table_name="books")
    op.drop_index("ix_books_isbn_13", table_name="books")
    op.drop_table("books")
    op.drop_index("ix_users_email", table_name="users")
    op.drop_index("ix_users_reg_no", table_name="users")
    op.drop_table("users")
