import os
import time
import io
import json
from pathlib import Path
from typing import Union, Dict, Any
from PIL import Image
import numpy as np
import torch
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.dataset import CLASS_NAMES
from src.augmentation import get_eval_transforms
from src.models import build_model
from src.train import get_device

class BrainTumorInferenceEngine:
    """
    Production-grade inference engine for Brain Tumor MRI Screening.
    Completely decoupled from training routines.
    """
    def __init__(self, model_path: Path, metadata_path: Path, device: str = "auto"):
        if device == "auto":
            self.device = get_device()
        else:
            self.device = torch.device(device)

        # Load metadata
        if metadata_path.exists():
            with open(metadata_path, "r") as f:
                self.metadata = json.load(f)
        else:
            self.metadata = {
                "model_name": "resnet18",
                "version": "1.0.0",
                "screening_threshold": 0.50,
                "classes": CLASS_NAMES
            }

        self.model_name = self.metadata.get("model_name", "resnet18")
        self.classes = self.metadata.get("classes", CLASS_NAMES)
        self.threshold = self.metadata.get("screening_threshold", 0.50)
        self.version = self.metadata.get("version", "1.0.0")

        # Load model architecture and weights
        self.model = build_model(self.model_name, num_classes=len(self.classes), pretrained=False).to(self.device)
        checkpoint = torch.load(model_path, map_location=self.device)
        if "model_state_dict" in checkpoint:
            self.model.load_state_dict(checkpoint["model_state_dict"])
        else:
            self.model.load_state_dict(checkpoint)
        self.model.eval()

        self.transform = get_eval_transforms()

        # Warmup
        dummy_input = torch.zeros((1, 3, 224, 224), device=self.device)
        with torch.no_grad():
            _ = self.model(dummy_input)

    def preprocess(self, image_input: Union[str, Path, bytes, Image.Image]) -> torch.Tensor:
        """Standardize input to 3-channel RGB tensor."""
        if isinstance(image_input, (str, Path)):
            img = Image.open(image_input).convert("RGB")
        elif isinstance(image_input, bytes):
            img = Image.open(io.BytesIO(image_input)).convert("RGB")
        elif isinstance(image_input, Image.Image):
            img = image_input.convert("RGB")
        else:
            raise ValueError(f"Unsupported image input type: {type(image_input)}")

        tensor = self.transform(img).unsqueeze(0).to(self.device)
        return tensor

    def predict(self, image_input: Union[str, Path, bytes, Image.Image]) -> Dict[str, Any]:
        """
        Executes end-to-end inference and returns structured screening output.
        """
        t0 = time.perf_counter()

        # 1. Preprocessing
        t_pre_start = time.perf_counter()
        try:
            input_tensor = self.preprocess(image_input)
        except Exception as e:
            raise ValueError(f"Failed to preprocess image: {e}")
        t_pre = (time.perf_counter() - t_pre_start) * 1000

        # 2. Model Inference
        t_inf_start = time.perf_counter()
        with torch.no_grad():
            logits = self.model(input_tensor)
            probs = torch.softmax(logits, dim=1).squeeze().cpu().numpy()
        t_inf = (time.perf_counter() - t_inf_start) * 1000

        # 3. Postprocessing
        t_post_start = time.perf_counter()
        class_probs = {c: float(round(probs[i], 4)) for i, c in enumerate(self.classes)}
        predicted_idx = int(np.argmax(probs))
        predicted_class = self.classes[predicted_idx]
        confidence = float(round(probs[predicted_idx], 4))

        # Screening logic: P(tumor) = 1.0 - P(notumor)
        notumor_idx = self.classes.index("notumor") if "notumor" in self.classes else -1
        if notumor_idx != -1:
            screening_prob = float(round(1.0 - probs[notumor_idx], 4))
        else:
            screening_prob = confidence

        tumor_detected = bool(screening_prob >= self.threshold)
        screening_result = "TUMOR_DETECTED" if tumor_detected else "NO_TUMOR_DETECTED"
        t_post = (time.perf_counter() - t_post_start) * 1000

        total_time = (time.perf_counter() - t0) * 1000

        return {
            "model": "brain_tumor_mri_screening",
            "model_architecture": self.model_name,
            "model_version": self.version,
            "status": "AI_SCREENING_COMPLETED",
            "result": screening_result,
            "screening_probability": screening_prob,
            "predicted_class": predicted_class,
            "confidence": confidence,
            "probabilities": class_probs,
            "screening_threshold_used": self.threshold,
            "inference_time_ms": float(round(total_time, 2)),
            "latency_breakdown_ms": {
                "preprocessing": float(round(t_pre, 2)),
                "inference": float(round(t_inf, 2)),
                "postprocessing": float(round(t_post, 2))
            },
            "requires_radiologist_verification": True,
            "medical_disclaimer": "AI Screening Suggestion Only. Requires radiologist verification. Not a final clinical diagnosis."
        }
