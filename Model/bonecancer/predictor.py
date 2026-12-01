import io
import json
import time
from pathlib import Path
from typing import Any, Dict, Union

from PIL import Image
import torch
import torch.nn as nn
from torchvision import models, transforms

DEFAULT_CLASSES = ["Cancer", "Normal"]
IMAGENET_MEAN = [0.485, 0.456, 0.406]
IMAGENET_STD = [0.229, 0.224, 0.225]


class BoneCancerModel(nn.Module):
    """EfficientNet-B0 classifier untuk deteksi Kanker Tulang."""

    def __init__(self, num_classes: int = 2, dropout_rate: float = 0.4):
        super().__init__()
        self.backbone = models.efficientnet_b0(weights=None)
        in_features = self.backbone.classifier[1].in_features
        self.backbone.classifier = nn.Sequential(
            nn.Dropout(p=dropout_rate),
            nn.Linear(in_features, 256),
            nn.BatchNorm1d(256),
            nn.ReLU(),
            nn.Dropout(p=dropout_rate),
            nn.Linear(256, num_classes),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.backbone(x)


class BoneCancerPredictor:
    """Inference engine PyTorch untuk screening X-Ray Kanker Tulang."""

    def __init__(self, model_path: Path, metadata_path: Path):
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

        if metadata_path.exists():
            with open(metadata_path, "r", encoding="utf-8") as f:
                metadata = json.load(f)
        else:
            metadata = {}

        self.model_name = metadata.get("model_name", "efficientnet_b0")
        self.classes = metadata.get("classes", DEFAULT_CLASSES)
        self.threshold = float(metadata.get("screening_threshold", 0.50))
        self.version = metadata.get("version", "1.0.0")
        input_size = tuple(metadata.get("input_size", [224, 224]))
        norm = metadata.get("normalization", {})
        mean = norm.get("mean", IMAGENET_MEAN)
        std = norm.get("std", IMAGENET_STD)

        self.model = BoneCancerModel(num_classes=len(self.classes)).to(self.device)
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
        p_cancer = class_probs.get("Cancer", float(probs[0]))
        p_normal = class_probs.get("Normal", float(probs[1]) if len(probs) > 1 else 1.0 - p_cancer)
        is_positive = p_cancer >= self.threshold

        confidence = p_cancer if is_positive else p_normal
        duration_ms = max(1, int((time.perf_counter() - t0) * 1000))

        return {
            "model_version": f"{self.model_name}-v{self.version}",
            "is_positive": is_positive,
            "probability": round(float(confidence), 4),
            "inference_ms": duration_ms,
            "probabilities": class_probs,
        }
