import json
import os
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Form
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.core.database import get_db
from app.api.v1.deps import get_current_user
from app.models.user import User
from app.models.examination import Examination
from app.models.ai_prediction import AIPrediction
from app.models.draft import Draft
from app.models.enums import UserRole, DiseaseType, ExaminationStatus
from app.schemas.examination import ExaminationListItem, ExaminationDetailOut, ExaminationAssignRequest
from app.schemas.ai import AIPredictionOut
from app.schemas.verification import VerificationOut
from app.services.storage import save_medical_image, is_image_path
from app.services.assignment import assign_examination
from app.services.ai_engine import run_ai_prediction

router = APIRouter(prefix="/examinations", tags=["Pemeriksaan Medis (Examinations)"])


def _image_urls(exam: Examination) -> List[str]:
    paths = exam.image_paths if isinstance(exam.image_paths, list) and exam.image_paths else [exam.image_path]
    # Utamakan berkas gambar untuk viewer; fallback ke semua path bila semuanya non-gambar
    img_only = [f"/uploads/{p}" for p in paths if is_image_path(p)]
    return img_only if img_only else [f"/uploads/{p}" for p in paths]


def serialize_examination_list_item(exam: Examination) -> ExaminationListItem:
    """Helper untuk item tabel/list pemeriksaan lengkap dengan data pasien, AI, dan verifikasi."""
    return ExaminationListItem(
        id=exam.id,
        disease_type=exam.disease_type,
        medical_record_no=exam.medical_record_no,
        patient_name=exam.patient_name,
        birth_date=exam.birth_date,
        gender=exam.gender,
        symptoms=exam.symptoms,
        assignment_mode=exam.assignment_mode,
        image_path=f"/uploads/{exam.image_path}",
        images=_image_urls(exam),
        status=exam.status,
        uploaded_by=exam.uploaded_by,
        uploader_name=exam.uploader.name if exam.uploader else None,
        assigned_radiologist_id=exam.assigned_radiologist_id,
        assigned_radiologist_name=exam.assigned_radiologist.name if exam.assigned_radiologist else None,
        predicted_result=exam.ai_prediction.predicted_result if exam.ai_prediction else None,
        ai_probability=exam.ai_prediction.probability if exam.ai_prediction else None,
        ai_inference_ms=exam.ai_prediction.inference_ms if exam.ai_prediction else None,
        final_result=exam.verification.final_result if exam.verification else None,
        decision=exam.verification.decision if exam.verification else None,
        notes=exam.verification.notes if exam.verification else None,
        verified_at=exam.verification.verified_at if exam.verification else None,
        created_at=exam.created_at,
        assigned_at=exam.assigned_at,
    )


def serialize_examination(exam: Examination) -> ExaminationDetailOut:
    """Helper untuk menyusun detail pemeriksaan lengkap dengan relasi AI dan Verifikasi."""
    ai_out = None
    if exam.ai_prediction:
        ai_out = AIPredictionOut(
            id=exam.ai_prediction.id,
            examination_id=exam.ai_prediction.examination_id,
            model_version=exam.ai_prediction.model_version,
            predicted_result=exam.ai_prediction.predicted_result,
            probability=exam.ai_prediction.probability,
            inference_ms=exam.ai_prediction.inference_ms,
            created_at=exam.ai_prediction.created_at
        )

    verif_out = None
    if exam.verification:
        verif_out = VerificationOut(
            id=exam.verification.id,
            examination_id=exam.verification.examination_id,
            radiologist_id=exam.verification.radiologist_id,
            decision=exam.verification.decision,
            final_result=exam.verification.final_result,
            notes=exam.verification.notes,
            verified_at=exam.verification.verified_at,
            radiologist_name=exam.verification.radiologist.name if exam.verification.radiologist else None
        )

    return ExaminationDetailOut(
        id=exam.id,
        uploaded_by=exam.uploaded_by,
        uploader_name=exam.uploader.name if exam.uploader else None,
        assigned_radiologist_id=exam.assigned_radiologist_id,
        assigned_radiologist_name=exam.assigned_radiologist.name if exam.assigned_radiologist else None,
        disease_type=exam.disease_type,
        medical_record_no=exam.medical_record_no,
        patient_name=exam.patient_name,
        birth_date=exam.birth_date,
        gender=exam.gender,
        symptoms=exam.symptoms,
        assignment_mode=exam.assignment_mode,
        image_path=f"/uploads/{exam.image_path}",
        images=_image_urls(exam),
        status=exam.status,
        created_at=exam.created_at,
        assigned_at=exam.assigned_at,
        ai_prediction=ai_out,
        verification=verif_out
    )


def _is_safe_existing_upload(rel_path: str) -> bool:
    """Memastikan relative path yang direferensikan dari draft berada di dalam UPLOAD_DIR."""
    if not rel_path or ".." in rel_path or os.path.isabs(rel_path):
        return False
    base = os.path.abspath(settings.UPLOAD_DIR)
    candidate = os.path.abspath(os.path.join(base, rel_path))
    return candidate.startswith(base + os.sep) and os.path.isfile(candidate)


@router.post("/upload", response_model=ExaminationDetailOut, status_code=status.HTTP_201_CREATED)
def upload_examination(
    image: Optional[UploadFile] = File(None, description="Berkas citra medis utama"),
    files: Optional[List[UploadFile]] = File(None, description="Daftar berkas citra medis (multi-upload)"),
    disease_type: DiseaseType = Form(..., description="pneumonia | bone_cancer | brain_tumor"),
    medical_record_no: str = Form("-", description="ID Rekam Medis pasien"),
    patient_name: str = Form("-", description="Nama pasien"),
    birth_date: str = Form("2000-01-01", description="Tanggal lahir YYYY-MM-DD"),
    gender: str = Form("Laki-Laki", description="Laki-Laki | Perempuan"),
    symptoms: str = Form("-", description="Gejala klinis pasien"),
    draft_id: Optional[int] = Form(None, description="ID draft yang dilanjutkan (akan dihapus setelah upload)"),
    existing_paths_json: Optional[str] = Form(None, description="JSON array path berkas yang sudah tersimpan di draft"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Mengunggah citra medis dan data pasien oleh pihak Faskes.
    Membuat record pemeriksaan baru berstatus 'uploaded'.
    """
    incoming: List[UploadFile] = []
    if image is not None and image.filename:
        incoming.append(image)
    if files:
        incoming.extend([f for f in files if f is not None and f.filename])

    saved_paths: List[str] = []
    if existing_paths_json:
        try:
            parsed = json.loads(existing_paths_json)
            if isinstance(parsed, list):
                for p in parsed:
                    if isinstance(p, str) and _is_safe_existing_upload(p):
                        saved_paths.append(p)
        except Exception:
            pass

    for upload_item in incoming:
        saved_paths.append(save_medical_image(upload_item, disease_type.value))

    if not saved_paths:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Minimal 1 berkas citra medis wajib diunggah."
        )

    primary_image = next((p for p in saved_paths if is_image_path(p)), saved_paths[0])

    new_exam = Examination(
        uploaded_by=current_user.id,
        disease_type=disease_type,
        medical_record_no=medical_record_no.strip() or "-",
        patient_name=patient_name.strip() or "-",
        birth_date=birth_date.strip() or "2000-01-01",
        gender=gender.strip() or "Laki-Laki",
        symptoms=symptoms.strip() or "-",
        image_path=primary_image,
        image_paths=saved_paths,
        status=ExaminationStatus.uploaded
    )
    db.add(new_exam)

    if draft_id is not None:
        draft = db.query(Draft).filter(Draft.id == draft_id, Draft.created_by == current_user.id).first()
        if draft:
            db.delete(draft)

    db.commit()
    db.refresh(new_exam)

    return serialize_examination(new_exam)


@router.post("/{examination_id}/analyze", response_model=ExaminationDetailOut)
def analyze_examination(
    examination_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Menjalankan inferensi AI pada citra pemeriksaan.
    Menyimpan hasil ke tabel ai_predictions dan mengubah status menjadi 'analyzed'.
    """
    exam = db.query(Examination).filter(Examination.id == examination_id).first()
    if not exam:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pemeriksaan tidak ditemukan")

    pred_data = run_ai_prediction(exam)

    ai_pred = db.query(AIPrediction).filter(AIPrediction.examination_id == exam.id).first()
    if not ai_pred:
        ai_pred = AIPrediction(
            examination_id=exam.id,
            model_version=pred_data["model_version"],
            predicted_result=pred_data["predicted_result"],
            probability=pred_data["probability"],
            inference_ms=pred_data["inference_ms"]
        )
        db.add(ai_pred)
    else:
        ai_pred.model_version = pred_data["model_version"]
        ai_pred.predicted_result = pred_data["predicted_result"]
        ai_pred.probability = pred_data["probability"]
        ai_pred.inference_ms = pred_data["inference_ms"]

    exam.status = ExaminationStatus.analyzed
    db.commit()
    db.refresh(exam)

    return serialize_examination(exam)


@router.post("/{examination_id}/assign", response_model=ExaminationDetailOut)
def assign_examination_endpoint(
    examination_id: int,
    req: ExaminationAssignRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Menugaskan pemeriksaan ke dokter radiologi:
    - mode: 'automatic' (least-queue load balancing)
    - mode: 'manual' (dengan radiologist_id)
    """
    exam = db.query(Examination).filter(Examination.id == examination_id).first()
    if not exam:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pemeriksaan tidak ditemukan")

    updated = assign_examination(
        examination=exam,
        mode=req.mode,
        radiologist_id=req.radiologist_id,
        db=db
    )
    return serialize_examination(updated)


@router.post("/{examination_id}/finalize", response_model=ExaminationDetailOut)
def finalize_examination(
    examination_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Faskes menyetujui hasil verifikasi dokter dan menandai status 'finalized'.
    """
    exam = db.query(Examination).filter(Examination.id == examination_id).first()
    if not exam:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pemeriksaan tidak ditemukan")

    if exam.status != ExaminationStatus.verified:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Pemeriksaan harus berstatus 'verified' sebelum di-finalize (Status saat ini: {exam.status.value})"
        )

    exam.status = ExaminationStatus.finalized
    db.commit()
    db.refresh(exam)

    return serialize_examination(exam)


@router.get("/", response_model=List[ExaminationListItem])
def list_examinations(
    status_filter: Optional[ExaminationStatus] = None,
    disease_filter: Optional[DiseaseType] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Tampilan tabel/list riwayat pemeriksaan medis.
    """
    query = db.query(Examination).options(
        joinedload(Examination.uploader),
        joinedload(Examination.assigned_radiologist),
        joinedload(Examination.ai_prediction),
        joinedload(Examination.verification),
    )

    if current_user.role == UserRole.faskes:
        query = query.filter(Examination.uploaded_by == current_user.id)
    else:
        query = query.filter(Examination.assigned_radiologist_id == current_user.id)

    if status_filter:
        query = query.filter(Examination.status == status_filter)
    if disease_filter:
        query = query.filter(Examination.disease_type == disease_filter)

    exams = query.order_by(Examination.created_at.desc()).all()
    return [serialize_examination_list_item(e) for e in exams]


@router.get("/{examination_id}", response_model=ExaminationDetailOut)
def get_examination_detail(
    examination_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Mengambil detail satu pemeriksaan medis."""
    exam = (
        db.query(Examination)
        .options(
            joinedload(Examination.uploader),
            joinedload(Examination.assigned_radiologist),
            joinedload(Examination.ai_prediction),
            joinedload(Examination.verification),
        )
        .filter(Examination.id == examination_id)
        .first()
    )
    if not exam:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pemeriksaan tidak ditemukan")

    if current_user.role == UserRole.faskes and exam.uploaded_by != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Pemeriksaan ini milik faskes lain.")
    if current_user.role == UserRole.radiologist and exam.assigned_radiologist_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Pemeriksaan ini ditugaskan ke dokter radiologi lain.")

    return serialize_examination(exam)
