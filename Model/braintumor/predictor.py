import json
import time
from pathlib import Path
from typing import Any, Dict, Union
import io

from PIL import Image
import torch
import torch.nn as nn
from torchvision import models, transforms

DEFAULT_CLASSES = ["glioma", "meningioma", "notumor", "pituitary"]
IMAGENET_MEAN = [0.485, 0.456, 0.406]
IMAGENET_STD = [0.229, 0.224, 0.225]


class CustomBaselineCNN(nn.Module):
    """Arsitektur baseline 4-block CNN dari Narschool/BrainTumor-Detection."""
    def __init__(self, num_classes: int = 4):
        super().__init__()
        self.features = nn.Sequential(
            nn.Conv2d(3, 32, kernel_size=3, padding=1),
            nn.BatchNorm2d(32),
            nn.ReLU(inplace=True),
            nn.MaxPool2d(2, 2),
            nn.Conv2d(32, 64, kernel_size=3, padding=1),
            nn.BatchNorm2d(64),
            nn.ReLU(inplace=True),
            nn.MaxPool2d(2, 2),
            nn.Conv2d(64, 128, kernel_size=3, padding=1),
            nn.BatchNorm2d(128),
            nn.ReLU(inplace=True),
            nn.MaxPool2d(2, 2),
            nn.Conv2d(128, 256, kernel_size=3, padding=1),
            nn.BatchNorm2d(256),
            nn.ReLU(inplace=True),
            nn.AdaptiveAvgPool2d((1, 1)),
        )
        self.classifier = nn.Sequential(
            nn.Flatten(),
            nn.Dropout(0.3),
            nn.Linear(256, 128),
            nn.ReLU(inplace=True),
            nn.Dropout(0.2),
            nn.Linear(128, num_classes),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.classifier(self.features(x))


def build_brain_tumor_model(model_name: str, num_classes: int = 4) -> nn.Module:
    name = model_name.lower().replace("-", "_")
    if name == "baseline":
        return CustomBaselineCNN(num_classes=num_classes)
    if name == "resnet18":
        model = models.resnet18(weights=None)
        model.fc = nn.Sequential(nn.Dropout(0.3), nn.Linear(model.fc.in_features, num_classes))
        return model
    if name in ("mobilenet", "mobilenet_v3", "mobilenet_v3_small"):
        model = models.mobilenet_v3_small(weights=None)
        model.classifier[3] = nn.Linear(model.classifier[3].in_features, num_classes)
        return model
    if name in ("efficientnet", "efficientnet_b0"):
        model = models.efficientnet_b0(weights=None)
        model.classifier[1] = nn.Sequential(nn.Dropout(0.3), nn.Linear(model.classifier[1].in_features, num_classes))
        return model
    raise ValueError(f"Unsupported brain tumor model architecture: {model_name}")


class BrainTumorPredictor:
    """Inference engine PyTorch untuk screening MRI Brain Tumor."""

    def __init__(self, model_path: Path, metadata_path: Path):
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

        if metadata_path.exists():
            with open(metadata_path, "r", encoding="utf-8") as f:
                metadata = json.load(f)
        else:
            metadata = {}

        self.model_name = metadata.get("model_name", "resnet18")
        self.classes = metadata.get("classes", DEFAULT_CLASSES)
        self.threshold = float(metadata.get("screening_threshold", 0.50))
        self.version = metadata.get("version", "1.0.0")
        input_size = tuple(metadata.get("input_size", [224, 224]))
        norm = metadata.get("normalization", {})
        mean = norm.get("mean", IMAGENET_MEAN)
        std = norm.get("std", IMAGENET_STD)

        self.model = build_brain_tumor_model(self.model_name, num_classes=len(self.classes)).to(self.device)
        checkpoint = torch.load(model_path, map_location=self.device, weights_only=False)
        state_dict = checkpoint["model_state_dict"] if isinstance(checkpoint, dict) and "model_state_dict" in checkpoint else checkpoint
        self.model.load_state_dict(state_dict)
        self.model.eval()

        self.transform = transforms.Compose([
            transforms.Resize((int(input_size[0]), int(input_size[1]))),
            transforms.ToTensor(),
            transforms.Normalize(mean=mean, std=std),
        ])

    def predict(self, image_input: Union[str, Path, bytes]) -> Dict[str, Any]:
        t0 = time.perf_counter()

        if isinstance(image_input, (str, Path)):
            with Image.open(image_input) as img:
                rgb = img.convert("RGB")
        else:
            with Image.open(io.BytesIO(image_input)) as img:
                rgb = img.convert("RGB")

        tensor = self.transform(rgb).unsqueeze(0).to(self.device)
        with torch.no_grad():
            logits = self.model(tensor)
            probs = torch.softmax(logits, dim=1).squeeze(0).cpu().tolist()

        class_probs = {c: float(probs[i]) for i, c in enumerate(self.classes)}
        p_notumor = class_probs.get("notumor", 0.0)
        p_tumor = max(0.0, min(1.0, 1.0 - p_notumor))
        is_positive = p_tumor >= self.threshold

        # Simpan confidence kelas terpilih (P(tumor) jika positif, P(notumor) jika negatif)
        confidence = p_tumor if is_positive else p_notumor
        duration_ms = max(1, int((time.perf_counter() - t0) * 1000))

        return {
            "model_version": f"{self.model_name}-v{self.version}",
            "is_positive": is_positive,
            "probability": round(float(confidence), 4),
            "inference_ms": duration_ms,
            "probabilities": class_probs,
        }
