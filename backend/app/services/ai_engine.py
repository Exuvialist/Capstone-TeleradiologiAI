import gc
import importlib.util
import os
import random
import time
from collections import OrderedDict
from pathlib import Path
from typing import Dict, Any, Optional

from app.core.config import settings
from app.models.enums import DiseaseType, PredictionResult
from app.models.examination import Examination

REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent

BRAIN_TUMOR_DIR = REPO_ROOT / "Model" / "braintumor"
BRAIN_TUMOR_MODEL_PATH = BRAIN_TUMOR_DIR / "brain_tumor_model.onnx"
BRAIN_TUMOR_META_PATH = BRAIN_TUMOR_DIR / "brain_tumor_model_metadata.json"

BONE_CANCER_DIR = REPO_ROOT / "Model" / "bonecancer"
BONE_CANCER_MODEL_PATH = BONE_CANCER_DIR / "bone_cancer_model.onnx"
BONE_CANCER_META_PATH = BONE_CANCER_DIR / "bone_cancer_model_metadata.json"

PNEUMONIA_DIR = REPO_ROOT / "Model" / "lungpneumonia"
PNEUMONIA_MODEL_PATH = PNEUMONIA_DIR / "pneumonia_model.onnx"
PNEUMONIA_META_PATH = PNEUMONIA_DIR / "pneumonia_model_metadata.json"

# Batas jumlah model yang disimpan di RAM secara bersamaan (default 1 agar aman di server 512MB RAM).
# Bisa dinaikkan menjadi 3 melalui env MAX_CACHED_AI_MODELS=3 jika RAM server besar (mis. HF Spaces 16GB).
MAX_CACHED_AI_MODELS = max(1, int(os.getenv("MAX_CACHED_AI_MODELS", "1")))
_predictors: "OrderedDict[str, Any]" = OrderedDict()


def _load_predictor(cache_key: str, module_file: Path, class_name: str, model_path: Path, meta_path: Path) -> Optional[Any]:
    if cache_key in _predictors:
        _predictors.move_to_end(cache_key)
        return _predictors[cache_key]
    if not model_path.exists() or not module_file.exists():
        return None

    while len(_predictors) >= MAX_CACHED_AI_MODELS:
        _, evicted = _predictors.popitem(last=False)
        del evicted
        gc.collect()

    spec = importlib.util.spec_from_file_location(f"{cache_key}_predictor", module_file)
    if spec is None or spec.loader is None:
        return None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    cls = getattr(module, class_name)
    instance = cls(model_path, meta_path)
    _predictors[cache_key] = instance
    return instance


def _resolve_exam_image(examination: Examination) -> Optional[Path]:
    candidate = Path(settings.UPLOAD_DIR) / examination.image_path
    if candidate.is_file():
        return candidate
    return None


def run_ai_prediction(examination: Examination) -> Dict[str, Any]:
    """
    Menjalankan proses prediksi AI nyata untuk seluruh 3 penyakit:
    - brain_tumor : PyTorch ResNet18 (Model/braintumor/brain_tumor_model.pt)
    - bone_cancer : PyTorch EfficientNet-B0 (Model/bonecancer/bone_cancer_model.pt)
    - pneumonia   : PyTorch ResNet50 (Model/lungpneumonia/pneumonia_model.pt)
    Menyertakan fallback simulasi jika file weight tidak ditemukan.
    """
    disease = examination.disease_type
    image_file = _resolve_exam_image(examination)

    predictor = None
    if disease == DiseaseType.brain_tumor:
        predictor = _load_predictor(
            "brain_tumor",
            BRAIN_TUMOR_DIR / "predictor.py",
            "BrainTumorPredictor",
            BRAIN_TUMOR_MODEL_PATH,
            BRAIN_TUMOR_META_PATH,
        )
    elif disease == DiseaseType.bone_cancer:
        predictor = _load_predictor(
            "bone_cancer",
            BONE_CANCER_DIR / "predictor.py",
            "BoneCancerPredictor",
            BONE_CANCER_MODEL_PATH,
            BONE_CANCER_META_PATH,
        )
    elif disease == DiseaseType.pneumonia:
        predictor = _load_predictor(
            "pneumonia",
            PNEUMONIA_DIR / "predictor.py",
            "PneumoniaPredictor",
            PNEUMONIA_MODEL_PATH,
            PNEUMONIA_META_PATH,
        )

    if predictor is not None and image_file is not None:
        pred = predictor.predict(image_file)
        return {
            "model_version": pred["model_version"],
            "predicted_result": PredictionResult.positive if pred["is_positive"] else PredictionResult.negative,
            "probability": pred["probability"],
            "inference_ms": pred["inference_ms"],
        }

    # Fallback simulasi hanya jika file weight/gambar tidak tersedia
    start_time = time.time()
    time.sleep(random.uniform(0.3, 0.7))

    if disease == DiseaseType.bone_cancer:
        version = "efficientnet-b0-mock-v1.0"
        is_pos = random.random() > 0.4
        prob = round(random.uniform(0.85, 0.97) if is_pos else random.uniform(0.88, 0.99), 4)
    elif disease == DiseaseType.pneumonia:
        version = "resnet50-mock-v1.0"
        is_pos = random.random() > 0.35
        prob = round(random.uniform(0.83, 0.96) if is_pos else random.uniform(0.86, 0.98), 4)
    else:
        version = "resnet18-mock-v1.0"
        is_pos = random.random() > 0.45
        prob = round(random.uniform(0.84, 0.95) if is_pos else random.uniform(0.87, 0.98), 4)

    result = PredictionResult.positive if is_pos else PredictionResult.negative
    duration_ms = int((time.time() - start_time) * 1000)

    return {
        "model_version": version,
        "predicted_result": result,
        "probability": prob,
        "inference_ms": duration_ms,
    }
