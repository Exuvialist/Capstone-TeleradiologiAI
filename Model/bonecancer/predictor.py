import io
import json
import time
from pathlib import Path
from typing import Any, Dict, Union

import numpy as np
import onnxruntime as ort
from PIL import Image

DEFAULT_CLASSES = ["Cancer", "Normal"]
IMAGENET_MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
IMAGENET_STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)


def _create_ort_session(model_path: Path) -> ort.InferenceSession:
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 1
    opts.inter_op_num_threads = 1
    opts.enable_cpu_mem_arena = False
    opts.enable_mem_pattern = False
    return ort.InferenceSession(str(model_path), sess_options=opts, providers=["CPUExecutionProvider"])


class BoneCancerPredictor:
    """Inference engine ONNX Runtime untuk screening X-Ray Kanker Tulang."""

    def __init__(self, model_path: Path, metadata_path: Path):
        if metadata_path.exists():
            with open(metadata_path, "r", encoding="utf-8") as f:
                metadata = json.load(f)
        else:
            metadata = {}

        self.model_name = metadata.get("model_name", "efficientnet_b0")
        self.classes = metadata.get("classes", DEFAULT_CLASSES)
        self.threshold = float(metadata.get("screening_threshold", 0.50))
        self.version = metadata.get("version", "1.0.0")
        input_size = metadata.get("input_size", [224, 224])
        self.height = int(input_size[0])
        self.width = int(input_size[1])
        norm = metadata.get("normalization", {})
        self.mean = np.array(norm.get("mean", IMAGENET_MEAN), dtype=np.float32)
        self.std = np.array(norm.get("std", IMAGENET_STD), dtype=np.float32)

        self.session = _create_ort_session(model_path)
        self.input_name = self.session.get_inputs()[0].name

    def _preprocess(self, image_input: Union[str, Path, bytes]) -> np.ndarray:
        if isinstance(image_input, (str, Path)):
            with Image.open(image_input) as img:
                rgb = img.convert("RGB").resize((self.width, self.height), Image.BILINEAR)
        else:
            with Image.open(io.BytesIO(image_input)) as img:
                rgb = img.convert("RGB").resize((self.width, self.height), Image.BILINEAR)

        arr = np.asarray(rgb, dtype=np.float32) / 255.0
        arr = (arr - self.mean) / self.std
        return np.transpose(arr, (2, 0, 1))[None, ...].astype(np.float32)

    def predict(self, image_input: Union[str, Path, bytes]) -> Dict[str, Any]:
        t0 = time.perf_counter()
        x = self._preprocess(image_input)
        logits = self.session.run(None, {self.input_name: x})[0][0]
        exp = np.exp(logits - np.max(logits))
        probs = (exp / np.sum(exp)).tolist()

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
