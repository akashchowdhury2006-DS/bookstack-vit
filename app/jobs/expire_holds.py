from app.db import SessionLocal
from app.services.loans import expire_stale_holds


def main() -> None:
    with SessionLocal() as db:
        released = expire_stale_holds(db)
    print(f"Expired holds processed: {released}")


if __name__ == "__main__":
    main()
