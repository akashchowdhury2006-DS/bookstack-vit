# AI Use Disclosure

## Tools Used

- Conversational AI coding assistant used during architecture planning and implementation scaffolding.

## Where and How AI Was Used

- **Architecture & schema design:** Drafting the split between `books` and `book_copies`, partial unique indexes, and the `RESERVED` -> `BORROWED` hold workflow.
- **Implementation scaffolding:** Generating initial code for `app/config.py`, `app/db.py`, `app/models/entities.py`, `alembic/versions/0001_init_schema.py`, `alembic/seed.py`, `app/schemas/`, `app/services/`, `app/routers/`, and `app/jobs/expire_holds.py`.
- **Tests & documentation:** Drafting `tests/`, `README.md`, `DESIGN.md`, `Dockerfile`, and `render.yaml`.

## Verification & Ownership

- Environment setup, dependency pinning (`requirements.txt`), database configuration, migration checks, Git repository setup, and test runs were executed locally in PowerShell.
