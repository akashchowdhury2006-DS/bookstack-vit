# BookStack - VIT Vellore Central Library Backend

BookStack digitizes catalogue discovery, live copy availability, remote CAT-exam reservations, desk checkout/returns, FIFO waitlists, and INR overdue fines for VIT Vellore Central Library.

## Tech Stack

- **API Framework:** FastAPI (Python 3.12+) with Pydantic v2 and OpenAPI docs at `/docs` and `/redoc`
- **Database:** PostgreSQL 16 (Docker Compose or hosted PostgreSQL such as Neon/Render)
- **ORM & Migrations:** SQLAlchemy 2.0 + Alembic (`psycopg` v3 driver)
- **Auth & Security:** Argon2id password hashing (`pwdlib[argon2]`), HS256 JWT access/refresh tokens (`pyjwt`), and role guards (`student`, `faculty`, `staff`)
- **Testing:** Pytest + `httpx` / `TestClient` covering unit validation, RBAC, loan lifecycle, waitlists, fines, hold expiry, and multi-thread contention

## Local Setup

1. Create and activate a virtual environment: `python -m venv .venv` and `.\.venv\Scripts\Activate.ps1`
2. Install dependencies: `pip install -r requirements.txt`
3. Copy environment config: `Copy-Item .env.example .env`
4. Start PostgreSQL 16 (`docker compose up -d --wait`) or set `DATABASE_URL` and `TEST_DATABASE_URL` in `.env` to a direct PostgreSQL 16 URL.
5. Apply migrations and seed sample VIT data: `alembic upgrade head` and `python -m alembic.seed`
6. Run the API server: `uvicorn app.main:app --reload` (Swagger UI at `http://localhost:8000/docs`)
7. Sweep expired reservation holds: `python -m app.jobs.expire_holds`

## Environment Variables

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `DATABASE_URL` | `postgresql+psycopg://bookstack:bookstack_dev_pass@localhost:5432/bookstack` | Primary PostgreSQL connection URL |
| `TEST_DATABASE_URL` | `postgresql+psycopg://bookstack:bookstack_dev_pass@localhost:5432/bookstack_test` | Isolated PostgreSQL database for Pytest |
| `JWT_SECRET_KEY` | `dev-only-change-in-production` | Secret key used to sign JWT tokens |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `60` | Access token lifetime in minutes |
| `REFRESH_TOKEN_EXPIRE_DAYS` | `7` | Refresh token lifetime in days |
| `HOLD_HOURS` | `4` | Remote reservation pickup window in hours |
| `STUDENT_MAX_ACTIVE` | `4` | Max active (`RESERVED` + `BORROWED`) items per student |
| `STUDENT_LOAN_DAYS` | `14` | Loan duration in days for students |
| `FACULTY_MAX_ACTIVE` | `10` | Max active items per faculty member |
| `FACULTY_LOAN_DAYS` | `30` | Loan duration in days for faculty |
| `MAX_RENEWALS` | `2` | Maximum renewals allowed per borrowed loan |
| `DAILY_FINE_INR` | `5` | Overdue fine rate in INR per started overdue day |

## Running Tests

Run `pytest -v`. Unit tests run without a database; PostgreSQL integration and concurrency tests run against `TEST_DATABASE_URL` and skip cleanly if unreachable.
