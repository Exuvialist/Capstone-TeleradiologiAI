import os
import uuid
import shutil
from pathlib import Path
from typing import Dict, Any
from fastapi import UploadFile, HTTPException, status
from app.core.config import settings

# Mengikuti aturan upload UI frontend (BuatForm.tsx): txt, docx, pdf, jpeg, jpg, png, bmp, xlsx - Max. 50MB
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp"}
ALLOWED_EXTENSIONS = IMAGE_EXTENSIONS | {".txt", ".docx", ".pdf", ".xlsx"}
MAX_FILE_SIZE_BYTES = 50 * 1024 * 1024  # 50 MB


def is_image_path(path: str) -> bool:
    return Path(path).suffix.lower() in IMAGE_EXTENSIONS


def save_uploaded_file(upload_file: UploadFile, relative_dir: str) -> Dict[str, Any]:
    """
    Menyimpan berkas upload ke direktori lokal di bawah UPLOAD_DIR/{relative_dir}/{uuid}.{ext}.
    Mengembalikan metadata {name, size, path}.
    """
    filename = upload_file.filename or "upload.jpg"
    file_ext = Path(filename).suffix.lower()
    if file_ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Format berkas '{file_ext}' tidak didukung. Format yang diizinkan: {', '.join(sorted(ALLOWED_EXTENSIONS))}"
        )

    # Validasi ukuran file (max 50MB)
    upload_file.file.seek(0, os.SEEK_END)
    file_size = upload_file.file.tell()
    upload_file.file.seek(0)
    if file_size > MAX_FILE_SIZE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Ukuran berkas '{filename}' melebihi batas maksimal 50 MB."
        )

    target_folder = os.path.join(settings.UPLOAD_DIR, relative_dir)
    os.makedirs(target_folder, exist_ok=True)

    unique_filename = f"{uuid.uuid4()}{file_ext}"
    dest_path = os.path.join(target_folder, unique_filename)

    try:
        with open(dest_path, "wb") as buffer:
            shutil.copyfileobj(upload_file.file, buffer)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Gagal menyimpan file ke penyimpanan lokal: {str(e)}"
        )

    rel_path = os.path.relpath(dest_path, settings.UPLOAD_DIR).replace("\\", "/")
    return {"name": filename, "size": file_size, "path": rel_path}


def save_medical_image(upload_file: UploadFile, disease_type: str) -> str:
    """
    Menyimpan berkas citra medis ke uploads/images/{disease_type}/{uuid}.{ext}.
    Mengembalikan relative file path untuk disimpan di database.
    """
    saved = save_uploaded_file(upload_file, os.path.join("images", disease_type.lower()))
    return saved["path"]
