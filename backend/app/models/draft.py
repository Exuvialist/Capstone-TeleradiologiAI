from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, JSON, Enum as SQLEnum
from sqlalchemy.orm import relationship

from app.core.database import Base
from app.models.enums import DiseaseType


class Draft(Base):
    """Draft pemeriksaan yang disimpan oleh pengguna Faskes sebelum dikirim ke analisis AI."""
    __tablename__ = "drafts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    created_by = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    disease_type = Column(SQLEnum(DiseaseType), nullable=False)
    medical_record_no = Column(String(50), nullable=False, default="")
    patient_name = Column(String(120), nullable=False, default="")
    birth_day = Column(String(2), nullable=False, default="")
    birth_month = Column(String(2), nullable=False, default="")
    birth_year = Column(String(4), nullable=False, default="")
    gender = Column(String(20), nullable=True)
    symptoms = Column(Text, nullable=False, default="")
    files_meta = Column(JSON, nullable=True)  # [{"name": str, "size": int, "path": str}]
    saved_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    creator = relationship("User", back_populates="drafts")
