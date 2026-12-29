from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class RegisterRequest(BaseModel):
    reg_no: str = Field(min_length=4, max_length=32, examples=["23BCE0999"])
    full_name: str = Field(min_length=2, max_length=120, examples=["Rohan Verma"])
    email: EmailStr = Field(examples=["rohan.verma2023@vitstudent.ac.in"])
    password: str = Field(min_length=8, max_length=128, examples=["StrongPass@2026"])
    department: str = Field(min_length=2, max_length=64, examples=["SCOPE"])

    @field_validator("reg_no", "department")
    @classmethod
    def normalize_upper(cls, value: str) -> str:
        return value.strip().upper()

    @field_validator("email")
    @classmethod
    def validate_vit_domain(cls, value: EmailStr) -> str:
        normalized = str(value).strip().lower()
        if not normalized.endswith(("@vitstudent.ac.in", "@vit.ac.in")):
            raise ValueError("Email must belong to @vitstudent.ac.in or @vit.ac.in.")
        return normalized


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=10)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    reg_no: str
    full_name: str
    email: str
    role: str
    department: str
    is_active: bool


class TokenPairResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut
