from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel
from app.models.enums import DiseaseType


class DraftFileMeta(BaseModel):
    name: str
    size: int
    path: str
    url: Optional[str] = None


class DraftOut(BaseModel):
    id: int
    created_by: int
    disease_type: DiseaseType
    medical_record_no: str = ""
    patient_name: str = ""
    birth_day: str = ""
    birth_month: str = ""
    birth_year: str = ""
    gender: Optional[str] = None
    symptoms: str = ""
    files: List[DraftFileMeta] = []
    saved_at: datetime

    class Config:
        from_attributes = True
