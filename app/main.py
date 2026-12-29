from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from app.routers.auth import router as auth_router
from app.routers.books import router as books_router
from app.routers.loans import router as loans_router
from app.routers.staff import router as staff_router

app = FastAPI(
    title="BookStack — VIT Vellore Central Library API",
    version="1.0.0",
    description=(
        "Digital catalogue, live copy availability, concurrency-safe CAT-exam "
        "reservations, desk checkout/returns, waitlists, and INR overdue fines."
    ),
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
)


@app.exception_handler(HTTPException)
async def http_exception_handler(_: Request, exc: HTTPException) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": {"code": exc.status_code, "message": exc.detail}},
    )


@app.get("/health", tags=["Health"])
def health_check() -> dict[str, str]:
    return {"status": "ok", "service": "bookstack-vit"}


app.include_router(auth_router)
app.include_router(books_router)
app.include_router(loans_router)
app.include_router(staff_router)
