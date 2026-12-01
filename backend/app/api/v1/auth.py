from typing import List
from fastapi import APIRouter, Depends, HTTPException, status, Request
from sqlalchemy import func, and_
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import verify_password, hash_password, create_access_token
from app.models.user import User
from app.models.examination import Examination
from app.models.enums import UserRole, ExaminationStatus
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse, UserOut, RadiologistOut
from app.api.v1.deps import get_current_user

router = APIRouter(prefix="/auth", tags=["Autentikasi"])


@router.post(
    "/login",
    response_model=TokenResponse,
    openapi_extra={
        "requestBody": {
            "content": {
                "application/json": {
                    "schema": LoginRequest.model_json_schema()
                },
                "application/x-www-form-urlencoded": {
                    "schema": {
                        "type": "object",
                        "properties": {
                            "username": {"type": "string", "description": "Email/username akun"},
                            "password": {"type": "string", "description": "Password akun"}
                        },
                        "required": ["username", "password"]
                    }
                }
            }
        }
    }
)
async def login(
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Login pengguna (Faskes atau Dokter Radiologi).
    Mendukung:
    - Popup Authorize Swagger UI (form-urlencoded: username & password)
    - Request Frontend / Postman (JSON: email/username & password)
    """
    content_type = request.headers.get("content-type", "")
    email = None
    password = None

    if "application/x-www-form-urlencoded" in content_type or "multipart/form-data" in content_type:
        form = await request.form()
        email = form.get("username") or form.get("email")
        password = form.get("password")
    else:
        try:
            body = await request.json()
            email = body.get("email") or body.get("username")
            password = body.get("password")
        except Exception:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Format request login tidak valid"
            )

    if not email or not password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email/username dan password wajib diisi"
        )

    identifier = str(email).strip().lower()
    user = db.query(User).filter(func.lower(User.email) == identifier).first()
    if not user or not verify_password(str(password), user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Username/email atau kata sandi salah"
        )

    token = create_access_token(subject=user.id, role=user.role.value)
    return TokenResponse(
        access_token=token,
        token_type="bearer",
        user_id=user.id,
        name=user.name,
        email=user.email,
        role=user.role,
        experience_years=user.experience_years,
    )


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    db: Session = Depends(get_db)
):
    """
    Registrasi akun baru (Faskes atau Dokter Radiologi).
    Menerima role 'faskes', 'radiologist', atau alias frontend 'radiologi'.
    """
    name = payload.name.strip()
    identifier = payload.email.strip().lower()
    raw_role = payload.role.strip().lower()

    if not name or not identifier or not payload.password:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Lengkapi semua isian")
    if " " in identifier:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Username/email tidak boleh pakai spasi")

    if raw_role == "faskes":
        role = UserRole.faskes
    elif raw_role in ("radiologist", "radiologi"):
        role = UserRole.radiologist
    else:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Pilih role yang valid (faskes atau radiologist)")

    existing = db.query(User).filter(func.lower(User.email) == identifier).first()
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Username/email sudah dipakai")

    new_user = User(
        name=name,
        email=identifier,
        password_hash=hash_password(payload.password),
        role=role,
        experience_years=max(0, payload.experience_years) if role == UserRole.radiologist else 0,
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    return new_user


@router.get("/me", response_model=UserOut)
def get_my_profile(current_user: User = Depends(get_current_user)):
    """Mengambil profil akun yang sedang login."""
    return current_user


@router.get("/radiologists", response_model=List[RadiologistOut])
def list_available_radiologists(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Mengambil daftar seluruh dokter radiologi beserta pengalaman & jumlah kasus menunggu verifikasi.
    Digunakan oleh pihak Faskes pada saat memilih dokter di Manual Assignment.
    """
    pending_count = func.count(Examination.id).label("pending_count")
    rows = (
        db.query(User, pending_count)
        .outerjoin(
            Examination,
            and_(
                Examination.assigned_radiologist_id == User.id,
                Examination.status == ExaminationStatus.analyzed
            )
        )
        .filter(User.role == UserRole.radiologist)
        .group_by(User.id)
        .order_by(pending_count.asc(), User.name.asc())
        .all()
    )

    return [
        RadiologistOut(
            id=user.id,
            name=user.name,
            email=user.email,
            role=user.role,
            experience_years=user.experience_years,
            pending_queue_count=int(count or 0),
        )
        for user, count in rows
    ]
