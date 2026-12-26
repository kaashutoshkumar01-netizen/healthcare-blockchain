from pydantic import BaseModel, Field


class PatientCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    age: int = Field(ge=0, le=130)
    gender: str = Field(min_length=1, max_length=20)
    phone: str = Field(min_length=1, max_length=20)


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=50, pattern=r"^[A-Za-z0-9_.@-]+$")
    password: str = Field(min_length=12, max_length=128)
    role: str
    email: str | None = Field(default=None, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    website: str | None = Field(default=None, max_length=200)   # honeypot: real people never fill it


class UserLogin(BaseModel):
    username: str
    password: str


class ConsentCreate(BaseModel):
    patient_id: int = Field(ge=1)
    doctor_id: int = Field(ge=1)
    status: str | None = Field(default=None, max_length=20)
    valid_hours: int | None = Field(default=None, ge=1, le=8760)
    scopes: list[str] | None = Field(default=None, max_length=12)
    purpose: str | None = Field(default=None, max_length=40)
