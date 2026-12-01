import hashlib
import json
import re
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
from sklearn.model_selection import StratifiedGroupKFold
from torch.utils.data import DataLoader, Dataset
from torchvision import models, transforms

DATA_ROOT = Path(__file__).resolve().parent
DATASET_DIR = DATA_ROOT / "chest_xray"
SEED = 42
IMG_SIZE = 224
BATCH_SIZE = 32
EPOCHS_STAGE_A = 4
EPOCHS_STAGE_B = 8
LR_A = 3e-4
LR_B = 1e-4
CLASSES = ["NORMAL", "PNEUMONIA"]  # idx 0 = NORMAL (negative), idx 1 = PNEUMONIA (positive)
IMAGENET_MEAN = [0.485, 0.456, 0.406]
IMAGENET_STD = [0.229, 0.224, 0.225]


class PneumoniaModel(nn.Module):
    """ResNet50 classifier untuk deteksi Pneumonia dari Chest X-Ray."""

    def __init__(self, num_classes: int = 2, dropout_rate: float = 0.3, pretrained: bool = True):
        super().__init__()
        weights = models.ResNet50_Weights.IMAGENET1K_V2 if pretrained else None
        self.backbone = models.resnet50(weights=weights)
        in_features = self.backbone.fc.in_features
        self.backbone.fc = nn.Sequential(
            nn.Dropout(p=dropout_rate),
            nn.Linear(in_features, 256),
            nn.BatchNorm1d(256),
            nn.ReLU(),
            nn.Dropout(p=dropout_rate),
            nn.Linear(256, num_classes),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.backbone(x)


class PneumoniaImageDataset(Dataset):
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


def extract_patient_group(filename: str, label: int) -> str:
    pattern = r"person([0-9]+)_" if label == 1 else r"IM-([0-9]+)-"
    m = re.search(pattern, filename)
    if m:
        return f"{label}_{m.group(1)}"
    return f"{label}_{filename}"


def load_anti_leakage_splits():
    """
    Mengikuti aturan anti-leakage final-pneumonia.ipynb:
    1. Parse patient ID (group) tiap citra.
    2. Hapus gambar train/val bawaan yang patient ID-nya (atau MD5 hash-nya) muncul di test set (test set tidak diubah).
    3. Split sisa train/val dengan StratifiedGroupKFold (val ~1/7), sehingga pasien yang sama tidak berada di train & val.
    """
    raw_records = []
    for origin in ["train", "val", "test"]:
        for cls_idx, cls_name in enumerate(CLASSES):
            folder = DATASET_DIR / origin / cls_name
            for p in sorted(folder.iterdir()):
                if p.suffix.lower() in (".jpg", ".jpeg", ".png"):
                    grp = extract_patient_group(p.name, cls_idx)
                    h = hashlib.md5(p.read_bytes()).hexdigest()
                    raw_records.append((p, cls_idx, origin, grp, h))

    test_records = [r for r in raw_records if r[2] == "test"]
    test_groups = {r[3] for r in test_records}
    test_hashes = {r[4] for r in test_records}

    # Deduplikasi hash & buang patient ID yang beririsan dengan test
    seen_hashes = set()
    trval_records = []
    dropped_overlap = 0
    for r in raw_records:
        if r[2] == "test":
            continue
        if r[3] in test_groups or r[4] in test_hashes:
            dropped_overlap += 1
            continue
        if r[4] in seen_hashes:
            continue
        seen_hashes.add(r[4])
        trval_records.append(r)

    print(
        f"Raw files: {len(raw_records)} | Dropped train/val overlapping test: {dropped_overlap} "
        f"| Clean trval unique: {len(trval_records)} | Untouched test: {len(test_records)}"
    )

    sgkf = StratifiedGroupKFold(n_splits=7, shuffle=True, random_state=SEED)
    X_dummy = np.zeros(len(trval_records))
    y_trval = np.array([r[1] for r in trval_records])
    groups_trval = np.array([r[3] for r in trval_records])
    train_idx, val_idx = next(sgkf.split(X_dummy, y_trval, groups_trval))

    train_items = [(trval_records[i][0], trval_records[i][1]) for i in train_idx]
    val_items = [(trval_records[i][0], trval_records[i][1]) for i in val_idx]
    test_items = [(r[0], r[1]) for r in test_records]

    for name, items in [("train", train_items), ("val", val_items), ("test", test_items)]:
        c = Counter(y for _, y in items)
        print(f"  {name:5s}: {len(items):4d} images (NORMAL={c[0]}, PNEUMONIA={c[1]})")

    return train_items, val_items, test_items, dropped_overlap


def evaluate(model, loader, device):
    model.eval()
    all_labels, all_probs = [], []
    with torch.no_grad():
        for imgs, lbls in loader:
            imgs = imgs.to(device, non_blocking=True)
            with torch.amp.autocast("cuda", enabled=(device.type == "cuda")):
                logits = model(imgs)
                probs = torch.softmax(logits.float(), dim=1)
            all_labels.extend(lbls.tolist())
            all_probs.extend(probs[:, 1].cpu().tolist())  # P(PNEUMONIA)
    return np.array(all_labels), np.array(all_probs)


def pick_best_f1_threshold(y_true: np.ndarray, y_prob: np.ndarray) -> float:
    best_thr, best_f1 = 0.5, -1.0
    for thr in np.linspace(0.30, 0.75, 46):
        preds = (y_prob >= thr).astype(int)
        score = f1_score(y_true, preds, average="macro")
        if score > best_f1:
            best_f1 = score
            best_thr = float(round(thr, 3))
    return best_thr


def main():
    torch.manual_seed(SEED)
    np.random.seed(SEED)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"Training device: {device}" + (f" ({torch.cuda.get_device_name(0)})" if device.type == "cuda" else ""))

    train_items, val_items, test_items, dropped_overlap = load_anti_leakage_splits()

    train_tf = transforms.Compose([
        transforms.Resize((IMG_SIZE, IMG_SIZE)),
        transforms.RandomHorizontalFlip(p=0.5),
        transforms.RandomRotation(degrees=8),
        transforms.RandomAffine(degrees=0, translate=(0.05, 0.05), scale=(0.95, 1.05)),
        transforms.ColorJitter(brightness=0.12, contrast=0.12),
        transforms.ToTensor(),
        transforms.Normalize(mean=IMAGENET_MEAN, std=IMAGENET_STD),
    ])
    eval_tf = transforms.Compose([
        transforms.Resize((IMG_SIZE, IMG_SIZE)),
        transforms.ToTensor(),
        transforms.Normalize(mean=IMAGENET_MEAN, std=IMAGENET_STD),
    ])

    train_loader = DataLoader(PneumoniaImageDataset(train_items, train_tf), batch_size=BATCH_SIZE, shuffle=True, num_workers=2, pin_memory=True, persistent_workers=True)
    val_loader = DataLoader(PneumoniaImageDataset(val_items, eval_tf), batch_size=BATCH_SIZE, shuffle=False, num_workers=2, pin_memory=True, persistent_workers=True)
    test_loader = DataLoader(PneumoniaImageDataset(test_items, eval_tf), batch_size=BATCH_SIZE, shuffle=False, num_workers=2, pin_memory=True)

    model = PneumoniaModel(num_classes=2, dropout_rate=0.3, pretrained=True).to(device)

    train_counts = Counter(y for _, y in train_items)
    total_tr = len(train_items)
    class_weights = torch.tensor(
        [total_tr / (2.0 * train_counts[0]), total_tr / (2.0 * train_counts[1])],
        dtype=torch.float32,
        device=device,
    )
    criterion = nn.CrossEntropyLoss(weight=class_weights)
    scaler = torch.amp.GradScaler("cuda", enabled=(device.type == "cuda"))

    best_val_f1 = -1.0
    best_state = None
    t_start = time.time()

    def run_epochs(epochs: int, lr: float, stage_name: str):
        nonlocal best_val_f1, best_state
        optimizer = optim.AdamW(filter(lambda p: p.requires_grad, model.parameters()), lr=lr, weight_decay=1e-4)
        scheduler = optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=epochs)
        print(f"\n--- {stage_name} ({epochs} epochs, lr={lr}) ---")
        for epoch in range(1, epochs + 1):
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

            y_val, p_val = evaluate(model, val_loader, device)
            preds_val = (p_val >= 0.5).astype(int)
            val_acc = accuracy_score(y_val, preds_val)
            val_f1_macro = f1_score(y_val, preds_val, average="macro")
            val_auc = roc_auc_score(y_val, p_val)

            marker = ""
            if val_f1_macro > best_val_f1:
                best_val_f1 = val_f1_macro
                best_state = {k: v.cpu().clone() for k, v in model.state_dict().items()}
                marker = " *BEST*"
            print(
                f"Epoch {epoch:2d}/{epochs} | loss={running_loss/len(train_loader):.4f} "
                f"| val_acc={val_acc:.4f} | val_f1_macro={val_f1_macro:.4f} | val_auc={val_auc:.4f}{marker}"
            )

    # Tahap A: Bekukan backbone, latih classification head
    for p in model.backbone.parameters():
        p.requires_grad = False
    for p in model.backbone.fc.parameters():
        p.requires_grad = True
    run_epochs(EPOCHS_STAGE_A, LR_A, "Tahap A (Head Warmup)")

    # Tahap B: Buka layer3 & layer4 + fc untuk fine-tuning
    for name, p in model.backbone.named_parameters():
        if name.startswith(("layer3", "layer4", "fc")):
            p.requires_grad = True
    run_epochs(EPOCHS_STAGE_B, LR_B, "Tahap B (Fine-Tuning Layer3+Layer4)")

    elapsed = time.time() - t_start
    print(f"\nTraining selesai dalam {elapsed:.1f}s (Best Val Macro F1 @0.50: {best_val_f1:.4f})")

    model.load_state_dict(best_state)
    y_val, p_val = evaluate(model, val_loader, device)
    calibrated_thr = pick_best_f1_threshold(y_val, p_val)

    y_test, p_test = evaluate(model, test_loader, device)
    preds_050 = (p_test >= 0.50).astype(int)
    preds_cal = (p_test >= calibrated_thr).astype(int)

    f1_050 = float(f1_score(y_test, preds_050, average="macro"))
    f1_cal = float(f1_score(y_test, preds_cal, average="macro"))
    # Gunakan threshold terkalibrasi bila mengungguli 0.50 pada val, atau laporkan 0.50 vs calibrated
    chosen_thr = calibrated_thr if f1_score(y_val, (p_val >= calibrated_thr).astype(int), average="macro") >= f1_score(y_val, (p_val >= 0.50).astype(int), average="macro") else 0.50
    preds_final = (p_test >= chosen_thr).astype(int)

    test_acc = float(accuracy_score(y_test, preds_final))
    test_f1_macro = float(f1_score(y_test, preds_final, average="macro"))
    test_f1_weighted = float(f1_score(y_test, preds_final, average="weighted"))
    test_f1_pneu = float(f1_score(y_test, preds_final, pos_label=1))
    test_f1_norm = float(f1_score(y_test, preds_final, pos_label=0))
    test_prec_pneu = float(precision_score(y_test, preds_final, pos_label=1))
    test_rec_pneu = float(recall_score(y_test, preds_final, pos_label=1))
    test_auc = float(roc_auc_score(y_test, p_test))
    cm = confusion_matrix(y_test, preds_final).tolist()

    print("\n=== HASIL EVALUASI FINAL PADA UNSEEN TEST SET (624 CITRA) ===")
    print(f"Chosen Threshold (from Val): {chosen_thr:.3f} (Test Macro F1 @0.50={f1_050:.4f}, @{calibrated_thr:.3f}={f1_cal:.4f})")
    print(f"Test Accuracy    : {test_acc:.4f}")
    print(f"Macro F1-Score   : {test_f1_macro:.4f}")
    print(f"Weighted F1-Score: {test_f1_weighted:.4f}")
    print(f"PNEUMONIA F1     : {test_f1_pneu:.4f} (Precision={test_prec_pneu:.4f}, Recall={test_rec_pneu:.4f})")
    print(f"NORMAL F1        : {test_f1_norm:.4f}")
    print(f"ROC-AUC          : {test_auc:.4f}")
    print(f"Confusion Matrix : {cm}")
    print("\nClassification Report:")
    print(classification_report(y_test, preds_final, target_names=CLASSES, digits=4))

    model_out = DATA_ROOT / "pneumonia_model.pt"
    meta_out = DATA_ROOT / "pneumonia_model_metadata.json"

    torch.save({
        "model_state_dict": best_state,
        "classes": CLASSES,
        "model_name": "resnet50",
        "version": "1.0.0",
        "screening_threshold": chosen_thr,
        "test_f1_macro": test_f1_macro,
        "test_accuracy": test_acc,
    }, model_out)

    metadata = {
        "model_name": "resnet50",
        "version": "1.0.0",
        "framework": "PyTorch",
        "input_size": [IMG_SIZE, IMG_SIZE],
        "channels": 3,
        "classes": CLASSES,
        "positive_class": "PNEUMONIA",
        "screening_threshold": chosen_thr,
        "normalization": {
            "mean": IMAGENET_MEAN,
            "std": IMAGENET_STD,
        },
        "dataset": {
            "source": "Chest X-Ray Pneumonia (patient-ID & MD5 anti-leakage)",
            "dropped_overlap_count": dropped_overlap,
            "train_count": len(train_items),
            "val_count": len(val_items),
            "test_count": len(test_items),
        },
        "test_metrics": {
            "accuracy": round(test_acc, 4),
            "macro_f1": round(test_f1_macro, 4),
            "weighted_f1": round(test_f1_weighted, 4),
            "pneumonia_f1": round(test_f1_pneu, 4),
            "normal_f1": round(test_f1_norm, 4),
            "pneumonia_precision": round(test_prec_pneu, 4),
            "pneumonia_recall": round(test_rec_pneu, 4),
            "roc_auc": round(test_auc, 4),
            "confusion_matrix": cm,
        },
    }
    meta_out.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    print(f"\nModel saved to: {model_out} ({model_out.stat().st_size} bytes)")
    print(f"Metadata saved to: {meta_out}")


if __name__ == "__main__":
    main()
