import csv
import hashlib
import json
import time
from collections import Counter
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
import torch.optim as optim
from PIL import Image
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import train_test_split
from torch.utils.data import DataLoader, Dataset
from torchvision import models, transforms

DATA_ROOT = Path(__file__).resolve().parent
SEED = 42
IMG_SIZE = 224
BATCH_SIZE = 32
EPOCHS = 12
LR = 3e-4
CLASSES = ["Cancer", "Normal"]  # idx 0 = Cancer (positive), idx 1 = Normal (negative)
IMAGENET_MEAN = [0.485, 0.456, 0.406]
IMAGENET_STD = [0.229, 0.224, 0.225]


class BoneCancerModel(nn.Module):
    """EfficientNet-B0 untuk klasifikasi X-ray Kanker Tulang (Cancer vs Normal)."""

    def __init__(self, num_classes: int = 2, dropout_rate: float = 0.4, pretrained: bool = True):
        super().__init__()
        weights = models.EfficientNet_B0_Weights.IMAGENET1K_V1 if pretrained else None
        self.backbone = models.efficientnet_b0(weights=weights)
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


class CsvImageDataset(Dataset):
    def __init__(self, items, transform=None):
        self.items = items
        self.transform = transform

    def __len__(self):
        return len(self.items)

    def __getitem__(self, idx):
        path, label = self.items[idx]
        with Image.open(path) as img:
            rgb = img.convert("RGB")
        if self.transform:
            rgb = self.transform(rgb)
        return rgb, label


def load_deduplicated_dataset():
    """
    Menggabungkan seluruh citra berlabel dari _classes.csv, menghapus duplikat berdasarkan MD5
    agar tidak ada kebocoran data antara Train dan Test, lalu memisahkan menjadi Train, Val, dan Test.
    """
    by_hash = {}
    conflicts = 0
    total_raw = 0

    for split in ["train", "valid", "test"]:
        csv_path = DATA_ROOT / split / "_classes.csv"
        with open(csv_path, encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                row = {k.strip(): v.strip() for k, v in row.items()}
                img_path = DATA_ROOT / split / row["filename"]
                if not img_path.is_file():
                    continue
                if row["cancer"] == "1" and row["normal"] == "0":
                    label = 0
                elif row["cancer"] == "0" and row["normal"] == "1":
                    label = 1
                else:
                    continue
                total_raw += 1
                h = hashlib.md5(img_path.read_bytes()).hexdigest()
                if h not in by_hash:
                    by_hash[h] = (img_path, label)
                elif by_hash[h][1] != label:
                    conflicts += 1

    unique_items = list(by_hash.values())
    labels = [y for _, y in unique_items]
    print(f"Total raw CSV rows: {total_raw} | Unique MD5 images: {len(unique_items)} | Label conflicts ignored: {conflicts}")

    # Split 80% Train-Pool / 20% Hold-out Test (zero leakage)
    train_pool, test_items = train_test_split(
        unique_items, test_size=0.20, random_state=SEED, stratify=labels
    )
    pool_labels = [y for _, y in train_pool]
    # Split Train-Pool -> 85% Train / 15% Val (~68% Train, ~12% Val, 20% Test)
    train_items, val_items = train_test_split(
        train_pool, test_size=0.15, random_state=SEED, stratify=pool_labels
    )

    for name, items in [("train", train_items), ("val", val_items), ("test", test_items)]:
        dist = Counter(y for _, y in items)
        print(f"  {name:5s}: {len(items):4d} images (Cancer={dist[0]}, Normal={dist[1]})")

    return train_items, val_items, test_items, total_raw, len(unique_items)


def evaluate(model, loader, device):
    model.eval()
    all_preds, all_labels, all_probs = [], [], []
    with torch.no_grad():
        for imgs, lbls in loader:
            imgs = imgs.to(device, non_blocking=True)
            with torch.amp.autocast("cuda", enabled=(device.type == "cuda")):
                logits = model(imgs)
                probs = torch.softmax(logits.float(), dim=1)
            all_preds.extend(probs.argmax(dim=1).cpu().tolist())
            all_labels.extend(lbls.tolist())
            all_probs.extend(probs[:, 0].cpu().tolist())  # P(Cancer)
    return np.array(all_labels), np.array(all_preds), np.array(all_probs)


def main():
    torch.manual_seed(SEED)
    np.random.seed(SEED)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"Training device: {device}" + (f" ({torch.cuda.get_device_name(0)})" if device.type == "cuda" else ""))

    train_items, val_items, test_items, total_raw, total_unique = load_deduplicated_dataset()

    train_tf = transforms.Compose([
        transforms.Resize((IMG_SIZE, IMG_SIZE)),
        transforms.RandomHorizontalFlip(p=0.5),
        transforms.RandomRotation(degrees=10),
        transforms.ColorJitter(brightness=0.15, contrast=0.15),
        transforms.ToTensor(),
        transforms.Normalize(mean=IMAGENET_MEAN, std=IMAGENET_STD),
    ])
    eval_tf = transforms.Compose([
        transforms.Resize((IMG_SIZE, IMG_SIZE)),
        transforms.ToTensor(),
        transforms.Normalize(mean=IMAGENET_MEAN, std=IMAGENET_STD),
    ])

    train_loader = DataLoader(CsvImageDataset(train_items, train_tf), batch_size=BATCH_SIZE, shuffle=True, num_workers=2, pin_memory=True, persistent_workers=True)
    val_loader = DataLoader(CsvImageDataset(val_items, eval_tf), batch_size=BATCH_SIZE, shuffle=False, num_workers=2, pin_memory=True, persistent_workers=True)
    test_loader = DataLoader(CsvImageDataset(test_items, eval_tf), batch_size=BATCH_SIZE, shuffle=False, num_workers=2, pin_memory=True)

    model = BoneCancerModel(num_classes=2, dropout_rate=0.4, pretrained=True).to(device)

    # Class weight untuk menyeimbangkan proporsi Normal (~56%) vs Cancer (~44%)
    train_counts = Counter(y for _, y in train_items)
    total_tr = len(train_items)
    class_weights = torch.tensor(
        [total_tr / (2.0 * train_counts[0]), total_tr / (2.0 * train_counts[1])],
        dtype=torch.float32,
        device=device,
    )
    criterion = nn.CrossEntropyLoss(weight=class_weights)
    optimizer = optim.AdamW(model.parameters(), lr=LR, weight_decay=1e-4)
    scheduler = optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=EPOCHS)
    scaler = torch.amp.GradScaler("cuda", enabled=(device.type == "cuda"))

    best_val_f1 = -1.0
    best_state = None
    t_start = time.time()

    for epoch in range(1, EPOCHS + 1):
        model.train()
        running_loss = 0.0
        for imgs, lbls in train_loader:
            imgs = imgs.to(device, non_blocking=True)
            lbls = lbls.to(device, non_blocking=True)
            optimizer.zero_grad(set_to_none=True)
            with torch.amp.autocast("cuda", enabled=(device.type == "cuda")):
                logits = model(imgs)
                loss = criterion(logits, lbls)
            scaler.scale(loss).backward()
            scaler.step(optimizer)
            scaler.update()
            running_loss += loss.item()
        scheduler.step()

        y_val, p_val, _ = evaluate(model, val_loader, device)
        val_acc = accuracy_score(y_val, p_val)
        val_f1_macro = f1_score(y_val, p_val, average="macro")
        val_f1_cancer = f1_score(y_val, p_val, pos_label=0)

        marker = ""
        if val_f1_macro > best_val_f1:
            best_val_f1 = val_f1_macro
            best_state = {k: v.cpu().clone() for k, v in model.state_dict().items()}
            marker = " *BEST*"
        print(
            f"Epoch {epoch:2d}/{EPOCHS} | loss={running_loss/len(train_loader):.4f} "
            f"| val_acc={val_acc:.4f} | val_f1_macro={val_f1_macro:.4f} | val_f1_cancer={val_f1_cancer:.4f}{marker}"
        )

    elapsed = time.time() - t_start
    print(f"\nTraining selesai dalam {elapsed:.1f}s (Best Val Macro F1: {best_val_f1:.4f})")

    model.load_state_dict(best_state)
    y_test, p_test, prob_cancer = evaluate(model, test_loader, device)

    test_acc = float(accuracy_score(y_test, p_test))
    test_f1_macro = float(f1_score(y_test, p_test, average="macro"))
    test_f1_weighted = float(f1_score(y_test, p_test, average="weighted"))
    test_f1_cancer = float(f1_score(y_test, p_test, pos_label=0))
    test_f1_normal = float(f1_score(y_test, p_test, pos_label=1))
    test_prec_cancer = float(precision_score(y_test, p_test, pos_label=0))
    test_rec_cancer = float(recall_score(y_test, p_test, pos_label=0))
    # ROC-AUC dengan label Cancer = 1
    y_test_cancer_pos = (y_test == 0).astype(int)
    test_auc = float(roc_auc_score(y_test_cancer_pos, prob_cancer))
    cm = confusion_matrix(y_test, p_test).tolist()

    print("\n=== HASIL EVALUASI FINAL PADA UNSEEN TEST SET ===")
    print(f"Test Samples     : {len(y_test)}")
    print(f"Test Accuracy    : {test_acc:.4f}")
    print(f"Macro F1-Score   : {test_f1_macro:.4f}")
    print(f"Weighted F1-Score: {test_f1_weighted:.4f}")
    print(f"Cancer F1-Score  : {test_f1_cancer:.4f} (Precision={test_prec_cancer:.4f}, Recall={test_rec_cancer:.4f})")
    print(f"Normal F1-Score  : {test_f1_normal:.4f}")
    print(f"ROC-AUC (Cancer) : {test_auc:.4f}")
    print(f"Confusion Matrix : {cm}")
    print("\nClassification Report:")
    print(classification_report(y_test, p_test, target_names=CLASSES, digits=4))

    model_out = DATA_ROOT / "bone_cancer_model.pt"
    meta_out = DATA_ROOT / "bone_cancer_model_metadata.json"

    torch.save({
        "model_state_dict": best_state,
        "classes": CLASSES,
        "model_name": "efficientnet_b0",
        "version": "1.0.0",
        "test_f1_macro": test_f1_macro,
        "test_accuracy": test_acc,
    }, model_out)

    metadata = {
        "model_name": "efficientnet_b0",
        "version": "1.0.0",
        "framework": "PyTorch",
        "input_size": [IMG_SIZE, IMG_SIZE],
        "channels": 3,
        "classes": CLASSES,
        "positive_class": "Cancer",
        "screening_threshold": 0.5,
        "normalization": {
            "mean": IMAGENET_MEAN,
            "std": IMAGENET_STD,
        },
        "dataset": {
            "source": "Roboflow bone-cancer-detection-xa7ru (deduplicated by MD5)",
            "raw_rows": total_raw,
            "unique_images": total_unique,
            "train_count": len(train_items),
            "val_count": len(val_items),
            "test_count": len(test_items),
            "zero_leakage_md5": True,
        },
        "test_metrics": {
            "accuracy": round(test_acc, 4),
            "macro_f1": round(test_f1_macro, 4),
            "weighted_f1": round(test_f1_weighted, 4),
            "cancer_f1": round(test_f1_cancer, 4),
            "normal_f1": round(test_f1_normal, 4),
            "cancer_precision": round(test_prec_cancer, 4),
            "cancer_recall": round(test_rec_cancer, 4),
            "roc_auc": round(test_auc, 4),
            "confusion_matrix": cm,
        },
    }
    meta_out.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    print(f"\nModel saved to: {model_out} ({model_out.stat().st_size} bytes)")
    print(f"Metadata saved to: {meta_out}")


if __name__ == "__main__":
    main()
