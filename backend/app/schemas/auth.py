from pydantic import BaseModel
from app.models.enums import UserRole


class LoginRequest(BaseModel):
    email: str
    password: str


class RegisterRequest(BaseModel):
    name: str
    email: str
    role: str  # "faskes" | "radiologist" | "radiologi"
    password: str
    experience_years: int = 1


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: int
    name: str
    email: str
    role: UserRole
    experience_years: int = 1


class UserOut(BaseModel):
    id: int
    name: str
    email: str
    role: UserRole
    experience_years: int = 1

    class Config:
        from_attributes = True


class RadiologistOut(UserOut):
    pending_queue_count: int = 0
