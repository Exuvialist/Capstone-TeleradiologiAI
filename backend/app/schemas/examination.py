from typing import Optional, List
from datetime import datetime
from pydantic import BaseModel
from app.models.enums import DiseaseType, ExaminationStatus, PredictionResult, VerificationDecision
from app.schemas.ai import AIPredictionOut
from app.schemas.verification import VerificationOut


class ExaminationAssignRequest(BaseModel):
    mode: str = "automatic"  # "automatic" | "manual"
    radiologist_id: Optional[int] = None


class ExaminationListItem(BaseModel):
    id: int
    disease_type: DiseaseType
    medical_record_no: str = "-"
    patient_name: str = "-"
    birth_date: str = "2000-01-01"
    gender: str = "Laki-Laki"
    symptoms: str = "-"
    assignment_mode: Optional[str] = None
    image_path: str
    images: List[str] = []
    status: ExaminationStatus
    uploaded_by: int
    uploader_name: Optional[str] = None
    assigned_radiologist_id: Optional[int] = None
    assigned_radiologist_name: Optional[str] = None
    predicted_result: Optional[PredictionResult] = None
    ai_probability: Optional[float] = None
    ai_inference_ms: Optional[int] = None
    final_result: Optional[PredictionResult] = None
    decision: Optional[VerificationDecision] = None
    notes: Optional[str] = None
    verified_at: Optional[datetime] = None
    created_at: datetime
    assigned_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class ExaminationDetailOut(BaseModel):
    id: int
    uploaded_by: int
    uploader_name: Optional[str] = None
    assigned_radiologist_id: Optional[int] = None
    assigned_radiologist_name: Optional[str] = None
    disease_type: DiseaseType
    medical_record_no: str = "-"
    patient_name: str = "-"
    birth_date: str = "2000-01-01"
    gender: str = "Laki-Laki"
    symptoms: str = "-"
    assignment_mode: Optional[str] = None
    image_path: str
    images: List[str] = []
    status: ExaminationStatus
    created_at: datetime
    assigned_at: Optional[datetime] = None
    ai_prediction: Optional[AIPredictionOut] = None
    verification: Optional[VerificationOut] = None

    class Config:
        from_attributes = True
