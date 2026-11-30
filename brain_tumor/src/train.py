import os
import sys
import json
import time
import random
from pathlib import Path
import numpy as np
import torch
import torch.nn as nn
from torch.optim import AdamW
from torch.optim.lr_scheduler import CosineAnnealingLR
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.dataset import create_dataloaders, get_class_weights, CLASS_NAMES
from src.models import build_model

def set_seed(seed: int = 42):
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)
    if torch.backends.mps.is_available():
        torch.mps.manual_seed(seed)

def get_device() -> torch.device:
    if torch.backends.mps.is_available():
        return torch.device("mps")
    elif torch.cuda.is_available():
        return torch.device("cuda")
    return torch.device("cpu")

def train_epoch(model, dataloader, criterion, optimizer, device):
    model.train()
    running_loss = 0.0
    correct = 0
    total = 0

    for batch_idx, (images, labels, _) in enumerate(dataloader):
        images = images.to(device)
        labels = labels.to(device)

        optimizer.zero_grad()
        outputs = model(images)
        loss = criterion(outputs, labels)
        loss.backward()
        optimizer.step()

        running_loss += loss.item() * images.size(0)
        _, preds = torch.max(outputs, 1)
        correct += (preds == labels).sum().item()
        total += labels.size(0)

        if (batch_idx + 1) % 25 == 0 or (batch_idx + 1) == len(dataloader):
            cur_loss = running_loss / total
            cur_acc = correct / total
            print(f"    Batch [{batch_idx+1:03d}/{len(dataloader):03d}] - Loss: {cur_loss:.4f} | Acc: {cur_acc*100:.2f}%", flush=True)

    epoch_loss = running_loss / total
    epoch_acc = correct / total
    return epoch_loss, epoch_acc

@torch.no_grad()
def evaluate_epoch(model, dataloader, criterion, device):
    model.eval()
    running_loss = 0.0
    correct = 0
    total = 0

    for images, labels, _ in dataloader:
        images = images.to(device)
        labels = labels.to(device)

        outputs = model(images)
        loss = criterion(outputs, labels)

        running_loss += loss.item() * images.size(0)
        _, preds = torch.max(outputs, 1)
        correct += (preds == labels).sum().item()
        total += labels.size(0)

    epoch_loss = running_loss / total
    epoch_acc = correct / total
    return epoch_loss, epoch_acc

def train_model(
    model_name: str = "resnet18",
    splits_dir: Path = Path("data/splits"),
    output_dir: Path = Path("models"),
    eval_dir: Path = Path("evaluation"),
    epochs: int = 15,
    batch_size: int = 64,
    lr: float = 3e-4,
    weight_decay: float = 1e-4,
    patience: int = 5,
    seed: int = 42
):
    set_seed(seed)
    device = get_device()
    print(f"--- Training {model_name} on device: {device} ---")

    output_dir.mkdir(parents=True, exist_ok=True)
    eval_dir.mkdir(parents=True, exist_ok=True)

    # Dataloaders
    train_loader, val_loader, test_loader = create_dataloaders(splits_dir, batch_size=batch_size, num_workers=0)

    # Class Weights for Imbalanced Loss
    class_weights = get_class_weights(splits_dir / "train.csv").to(device)
    print(f"Class weights (inverse freq): {class_weights.cpu().numpy().round(3)}", flush=True)
    criterion = nn.CrossEntropyLoss(weight=class_weights)

    # Model
    model = build_model(model_name, num_classes=4, pretrained=True).to(device)

    # Optimizer & Scheduler
    optimizer = AdamW(model.parameters(), lr=lr, weight_decay=weight_decay)
    scheduler = CosineAnnealingLR(optimizer, T_max=epochs, eta_min=1e-6)

    best_val_acc = 0.0
    best_val_loss = float("inf")
    patience_counter = 0
    history = {
        "model_name": model_name,
        "epochs": epochs,
        "batch_size": batch_size,
        "lr": lr,
        "device": str(device),
        "train_loss": [],
        "train_acc": [],
        "val_loss": [],
        "val_acc": [],
        "epoch_times": []
    }

    best_model_path = output_dir / f"{model_name}_best.pth"

    for epoch in range(1, epochs + 1):
        t0 = time.time()
        train_loss, train_acc = train_epoch(model, train_loader, criterion, optimizer, device)
        val_loss, val_acc = evaluate_epoch(model, val_loader, criterion, device)
        scheduler.step()
        if device.type == "mps":
            torch.mps.empty_cache()
        elapsed = time.time() - t0

        history["train_loss"].append(train_loss)
        history["train_acc"].append(train_acc)
        history["val_loss"].append(val_loss)
        history["val_acc"].append(val_acc)
        history["epoch_times"].append(elapsed)

        print(f"Epoch [{epoch:02d}/{epochs:02d}] ({elapsed:.1f}s) - "
              f"Train Loss: {train_loss:.4f} | Train Acc: {train_acc*100:.2f}% | "
              f"Val Loss: {val_loss:.4f} | Val Acc: {val_acc*100:.2f}%", flush=True)

        # Checkpointing
        if val_acc > best_val_acc:
            best_val_acc = val_acc
            best_val_loss = val_loss
            patience_counter = 0
            torch.save({
                "epoch": epoch,
                "model_name": model_name,
                "model_state_dict": model.state_dict(),
                "optimizer_state_dict": optimizer.state_dict(),
                "val_acc": val_acc,
                "val_loss": val_loss,
                "class_names": CLASS_NAMES,
                "seed": seed
            }, best_model_path)
            print(f"  --> Saved new best checkpoint to {best_model_path} (Val Acc: {val_acc*100:.2f}%)", flush=True)
        else:
            patience_counter += 1
            if patience_counter >= patience:
                print(f"Early stopping triggered at epoch {epoch} (no val acc improvement for {patience} epochs).", flush=True)
                break

    # Save History JSON
    history_path = eval_dir / f"{model_name}_training_history.json"
    with open(history_path, "w") as f:
        json.dump(history, f, indent=2)

    # Plot Curves
    fig, axes = plt.subplots(1, 2, figsize=(14, 5))
    ep_range = range(1, len(history["train_loss"]) + 1)

    axes[0].plot(ep_range, history["train_loss"], label="Train Loss", color="#1f77b4", lw=2)
    axes[0].plot(ep_range, history["val_loss"], label="Val Loss", color="#ff7f0e", lw=2)
    axes[0].set_title(f"{model_name.upper()} - Loss Curves", fontsize=12, fontweight="bold")
    axes[0].set_xlabel("Epoch")
    axes[0].set_ylabel("Loss")
    axes[0].legend()
    axes[0].grid(True, alpha=0.3)

    axes[1].plot(ep_range, [a * 100 for a in history["train_acc"]], label="Train Acc", color="#2ca02c", lw=2)
    axes[1].plot(ep_range, [a * 100 for a in history["val_acc"]], label="Val Acc", color="#d62728", lw=2)
    axes[1].axhline(y=80, color="gray", linestyle="--", label="Target (80%)")
    axes[1].set_title(f"{model_name.upper()} - Accuracy Curves", fontsize=12, fontweight="bold")
    axes[1].set_xlabel("Epoch")
    axes[1].set_ylabel("Accuracy (%)")
    axes[1].legend()
    axes[1].grid(True, alpha=0.3)

    plt.tight_layout()
    curve_path = eval_dir / f"{model_name}_training_curves.png"
    plt.savefig(curve_path, dpi=200)
    plt.close()
    print(f"Training curves saved to {curve_path}")

    return history, best_val_acc

if __name__ == "__main__":
    m_name = sys.argv[1] if len(sys.argv) > 1 else "resnet18"
    train_model(model_name=m_name)
