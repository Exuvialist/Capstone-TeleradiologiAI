import os
import torch
import torch.nn.functional as F
import numpy as np
from PIL import Image
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from pathlib import Path
from typing import Optional
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.dataset import CLASS_NAMES
from src.augmentation import get_eval_transforms
from src.models import build_model
from src.train import get_device

class GradCAM:
    """
    Grad-CAM: Visual Explanations from Deep Networks for Medical Brain MRI.
    Labels all outputs clearly as 'AI Attention / Screening Saliency'
    rather than definitive medical anatomical localization.
    """
    def __init__(self, model: torch.nn.Module, target_layer: torch.nn.Module):
        self.model = model
        self.target_layer = target_layer
        self.gradients = None
        self.activations = None
        self._register_hooks()

    def _register_hooks(self):
        def forward_hook(module, input, output):
            self.activations = output.detach()

        def backward_hook(module, grad_in, grad_out):
            self.gradients = grad_out[0].detach()

        self.target_layer.register_forward_hook(forward_hook)
        self.target_layer.register_full_backward_hook(backward_hook)

    def generate_heatmap(self, input_tensor: torch.Tensor, target_class: Optional[int] = None) -> np.ndarray:
        self.model.eval()
        self.model.zero_grad()

        output = self.model(input_tensor)
        if target_class is None:
            target_class = torch.argmax(output, dim=1).item()

        score = output[0, target_class]
        score.backward()

        # Global average pooling of gradients
        weights = torch.mean(self.gradients, dim=(2, 3), keepdim=True) # [1, C, 1, 1]
        cam = torch.sum(weights * self.activations, dim=1, keepdim=True) # [1, 1, H, W]
        cam = F.relu(cam)

        cam = F.interpolate(cam, size=input_tensor.shape[2:], mode='bilinear', align_corners=False)
        cam = cam.squeeze().cpu().numpy()

        # Normalize to 0-1
        cam_min, cam_max = np.min(cam), np.max(cam)
        if cam_max > cam_min:
            cam = (cam - cam_min) / (cam_max - cam_min)
        else:
            cam = np.zeros_like(cam)

        return cam, target_class

def generate_gradcam_visualization(
    image_path: str,
    model_name: str,
    checkpoint_path: Path,
    output_path: Path,
    target_class: Optional[int] = None
):
    device = get_device()
    model = build_model(model_name, num_classes=4, pretrained=False).to(device)
    ckpt = torch.load(checkpoint_path, map_location=device)
    model.load_state_dict(ckpt["model_state_dict"])
    model.eval()

    # Identify target layer based on architecture
    if "resnet" in model_name:
        target_layer = model.layer4[-1].conv2
    elif "mobilenet" in model_name:
        target_layer = model.features[-1]
    elif "efficientnet" in model_name:
        target_layer = model.features[-1]
    else:
        target_layer = model.features[-2] # baseline CNN

    grad_cam = GradCAM(model, target_layer)

    # Prepare image
    orig_img = Image.open(image_path).convert("RGB")
    eval_transform = get_eval_transforms()
    input_tensor = eval_transform(orig_img).unsqueeze(0).to(device)

    # Generate CAM
    cam, pred_class_idx = grad_cam.generate_heatmap(input_tensor, target_class=target_class)
    pred_class_name = CLASS_NAMES[pred_class_idx]

    # Model probability
    with torch.no_grad():
        logits = model(input_tensor)
        probs = torch.softmax(logits, dim=1).squeeze().cpu().numpy()

    # Visualization
    fig, axes = plt.subplots(1, 3, figsize=(15, 5))

    # 1. Original
    axes[0].imshow(orig_img)
    axes[0].set_title(f"Original Brain MRI\n({orig_img.size[0]}x{orig_img.size[1]})", fontsize=11, fontweight='bold')
    axes[0].axis('off')

    # 2. Heatmap
    axes[1].imshow(cam, cmap='jet')
    axes[1].set_title(f"AI Attention Map (Grad-CAM)\nClass: {pred_class_name} ({probs[pred_class_idx]*100:.1f}%)", fontsize=11, fontweight='bold')
    axes[1].axis('off')

    # 3. Overlay
    resized_orig = orig_img.resize((224, 224))
    axes[2].imshow(resized_orig)
    axes[2].imshow(cam, cmap='jet', alpha=0.45)
    axes[2].set_title("AI Screening Saliency Overlay\n*Non-diagnostic Screening Guide*", fontsize=11, fontweight='bold')
    axes[2].axis('off')

    plt.suptitle("Explainability: Brain Tumor Feature Attribution", fontsize=13, fontweight='bold', y=0.98)
    plt.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(output_path, dpi=200)
    plt.close()
    print(f"Grad-CAM explanation saved to: {output_path}")

    return {
        "predicted_class": pred_class_name,
        "probability": float(probs[pred_class_idx]),
        "visualization_path": str(output_path)
    }
