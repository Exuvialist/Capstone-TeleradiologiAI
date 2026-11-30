import os
from pathlib import Path
from typing import Union, Dict, Any
from PIL import Image
import io

from src.inference import BrainTumorInferenceEngine

DEFAULT_MODEL_PATH = Path(__file__).resolve().parent.parent / "models" / "brain_tumor_model.pt"
DEFAULT_META_PATH = Path(__file__).resolve().parent.parent / "models" / "brain_tumor_model_metadata.json"

_engine_instance = None

def get_inference_engine(
    model_path: Path = DEFAULT_MODEL_PATH,
    meta_path: Path = DEFAULT_META_PATH
) -> BrainTumorInferenceEngine:
    global _engine_instance
    if _engine_instance is None:
        if not model_path.exists():
            # Check for candidate fallback
            candidate = model_path.parent / "resnet18_best.pth"
            if candidate.exists():
                model_path = candidate
        _engine_instance = BrainTumorInferenceEngine(model_path, meta_path)
    return _engine_instance

def predict_brain_tumor(image_input: Union[str, Path, bytes]) -> Dict[str, Any]:
    """
    Standard service entrypoint for AI Screening from FastAPI or backend services.
    Validates input and returns structured medical screening payload.
    """
    # 1. Validation
    if isinstance(image_input, bytes):
        if len(image_input) == 0:
            raise ValueError("Empty image byte payload received.")
        try:
            with Image.open(io.BytesIO(image_input)) as img:
                img.verify()
        except Exception as e:
            raise ValueError(f"Corrupted or invalid image byte stream: {e}")
    elif isinstance(image_input, (str, Path)):
        p = Path(image_input)
        if not p.exists():
            raise FileNotFoundError(f"Image file does not exist: {p}")
        try:
            with Image.open(p) as img:
                img.verify()
        except Exception as e:
            raise ValueError(f"Corrupted or unreadable image file at {p}: {e}")
    else:
        raise ValueError(f"Unsupported image input type: {type(image_input)}")

    # 2. Inference
    engine = get_inference_engine()
    result = engine.predict(image_input)
    return result
