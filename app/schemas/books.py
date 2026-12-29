from pydantic import BaseModel, ConfigDict


class CopySummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    barcode: str
    status: str
    condition: str


class BookAvailabilityOut(BaseModel):
    id: int
    isbn_13: str
    title: str
    authors: str
    edition: str
    publisher: str
    department: str
    course_codes: str
    shelf_code: str
    total_copies: int
    available_count: int
    reserved_count: int
    borrowed_count: int


class BookDetailOut(BookAvailabilityOut):
    copies: list[CopySummary]


class BookListResponse(BaseModel):
    items: list[BookAvailabilityOut]
    total: int
    page: int
    page_size: int
