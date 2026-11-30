import os
import sys
import json
import time
from pathlib import Path
import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from torch.utils.data import DataLoader
from sklearn.metrics import (
    accuracy_score, precision_recall_fscore_support, roc_auc_score,
    confusion_matrix, roc_curve
)
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import seaborn as sns
from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.dataset import BrainTumorDataset, CLASS_NAMES
from src.augmentation import get_eval_transforms
from src.models import build_model
from src.train import get_device

def evaluate_model(
    model_name: str,
    checkpoint_path: Path,
    test_csv: Path,
    eval_dir: Path = Path("evaluation"),
    split_name: str = "test",
    batch_size: int = 64
):
    device = get_device()
    eval_dir.mkdir(parents=True, exist_ok=True)
    misclassified_dir = eval_dir / f"misclassified_samples_{split_name}"
    misclassified_dir.mkdir(parents=True, exist_ok=True)

    print(f"\n==========================================")
    print(f"EVALUATING {model_name} on {split_name} set ({test_csv})")
    print(f"==========================================")

    # Load model
    model = build_model(model_name, num_classes=4, pretrained=False).to(device)
    checkpoint = torch.load(checkpoint_path, map_location=device)
    model.load_state_dict(checkpoint["model_state_dict"])
    model.eval()

    # Dataloader
    dataset = BrainTumorDataset(test_csv, transform=get_eval_transforms())
    dataloader = DataLoader(dataset, batch_size=batch_size, shuffle=False, num_workers=0)

    all_preds = []
    all_targets = []
    all_probs = []
    all_paths = []

    t0 = time.time()
    with torch.no_grad():
        for images, labels, paths in dataloader:
            images = images.to(device)
            outputs = model(images)
            probs = torch.softmax(outputs, dim=1)
            _, preds = torch.max(probs, dim=1)

            all_preds.extend(preds.cpu().numpy())
            all_targets.extend(labels.numpy())
            all_probs.extend(probs.cpu().numpy())
            all_paths.extend(paths)

    total_eval_time = time.time() - t0
    avg_inference_ms = (total_eval_time / len(dataset)) * 1000

    all_preds = np.array(all_preds)
    all_targets = np.array(all_targets)
    all_probs = np.array(all_probs)

    # 1. Multiclass Metrics
    acc = accuracy_score(all_targets, all_preds)
    p_macro, r_macro, f1_macro, _ = precision_recall_fscore_support(all_targets, all_preds, average='macro', zero_division=0)
    p_per, r_per, f1_per, _ = precision_recall_fscore_support(all_targets, all_preds, average=None, zero_division=0)

    # Specificity per class (One-vs-Rest)
    cm = confusion_matrix(all_targets, all_preds)
    spec_per = []
    for i in range(len(CLASS_NAMES)):
        tn = np.sum(np.delete(np.delete(cm, i, axis=0), i, axis=1))
        fp = np.sum(cm[:, i]) - cm[i, i]
        spec = tn / (tn + fp) if (tn + fp) > 0 else 0.0
        spec_per.append(spec)
    spec_macro = np.mean(spec_per)

    # Multiclass ROC-AUC (OvR)
    try:
        auc_macro = roc_auc_score(all_targets, all_probs, multi_class='ovr', average='macro')
    except Exception as e:
        print(f"ROC-AUC calculation error: {e}")
        auc_macro = None

    # 2. Binary Screening Evaluation: Tumor Present vs No Tumor
    # Tumor classes: glioma (0), meningioma (1), pituitary (3). No Tumor is index 2.
    notumor_idx = CLASS_NAMES.index("notumor")
    binary_targets = (all_targets != notumor_idx).astype(int) # 1 if tumor, 0 if notumor
    binary_probs = 1.0 - all_probs[:, notumor_idx] # P(tumor)
    binary_preds = (binary_probs >= 0.5).astype(int)

    bin_acc = accuracy_score(binary_targets, binary_preds)
    bin_cm = confusion_matrix(binary_targets, binary_preds)
    # [ [TN, FP], [FN, TP] ]
    tn, fp, fn, tp = bin_cm.ravel()
    bin_sens = tp / (tp + fn) if (tp + fn) > 0 else 0.0 # Sensitivity / Recall
    bin_spec = tn / (tn + fp) if (tn + fp) > 0 else 0.0 # Specificity
    bin_prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    bin_f1 = 2 * (bin_prec * bin_sens) / (bin_prec + bin_sens) if (bin_prec + bin_sens) > 0 else 0.0
    bin_auc = roc_auc_score(binary_targets, binary_probs)

    print(f"\n--- Multiclass Results ({split_name}) ---")
    print(f"Accuracy: {acc*100:.2f}% (Target: >= 80%)")
    print(f"Macro Precision: {p_macro:.4f} | Recall: {r_macro:.4f} | Specificity: {spec_macro:.4f} | F1: {f1_macro:.4f}")
    if auc_macro:
        print(f"Macro ROC-AUC (OvR): {auc_macro:.4f}")

    print(f"\n--- Binary Screening Results (Tumor vs No Tumor) ---")
    print(f"Screening Sensitivity: {bin_sens*100:.2f}% | Specificity: {bin_spec*100:.2f}%")
    print(f"Screening Precision: {bin_prec*100:.2f}% | F1: {bin_f1:.4f} | ROC-AUC: {bin_auc:.4f}")
    print(f"Average Batch Inference Latency: {avg_inference_ms:.2f} ms/image")

    # 3. Threshold Analysis for Screening
    thresholds = np.linspace(0.05, 0.95, 19)
    thresh_records = []
    for th in thresholds:
        th_preds = (binary_probs >= th).astype(int)
        th_cm = confusion_matrix(binary_targets, th_preds)
        th_tn, th_fp, th_fn, th_tp = th_cm.ravel()
        th_sens = th_tp / (th_tp + th_fn) if (th_tp + th_fn) > 0 else 0.0
        th_spec = th_tn / (th_tn + th_fp) if (th_tn + th_fp) > 0 else 0.0
        th_prec = th_tp / (th_tp + th_fp) if (th_tp + th_fp) > 0 else 0.0
        th_f1 = 2 * (th_prec * th_sens) / (th_prec + th_sens) if (th_prec + th_sens) > 0 else 0.0
        thresh_records.append({
            "threshold": float(round(th, 2)),
            "sensitivity": float(round(th_sens, 4)),
            "specificity": float(round(th_spec, 4)),
            "precision": float(round(th_prec, 4)),
            "f1": float(round(th_f1, 4))
        })

    # Plot Confusion Matrix
    fig, ax = plt.subplots(figsize=(7, 6))
    cm_norm = cm.astype('float') / cm.sum(axis=1)[:, np.newaxis]
    sns.heatmap(cm_norm, annot=True, fmt='.2%', cmap='Blues',
                xticklabels=CLASS_NAMES, yticklabels=CLASS_NAMES, ax=ax)
    ax.set_title(f"{model_name.upper()} - Normalized Confusion Matrix ({split_name.title()})", fontsize=12, fontweight='bold')
    ax.set_xlabel("Predicted Class", fontsize=11)
    ax.set_ylabel("True Class", fontsize=11)
    plt.tight_layout()
    cm_path = eval_dir / f"{model_name}_{split_name}_confusion_matrix.png"
    plt.savefig(cm_path, dpi=200)
    plt.close()

    # Plot ROC Curves
    fig, axes = plt.subplots(1, 2, figsize=(14, 5))
    # Multiclass ROC curves
    for i, c_name in enumerate(CLASS_NAMES):
        c_binary = (all_targets == i).astype(int)
        fpr, tpr, _ = roc_curve(c_binary, all_probs[:, i])
        c_auc = roc_auc_score(c_binary, all_probs[:, i])
        axes[0].plot(fpr, tpr, lw=2, label=f"{c_name} (AUC = {c_auc:.3f})")
    axes[0].plot([0, 1], [0, 1], 'k--', lw=1)
    axes[0].set_title(f"Per-Class ROC Curves ({split_name.title()})", fontsize=12, fontweight='bold')
    axes[0].set_xlabel("False Positive Rate")
    axes[0].set_ylabel("True Positive Rate (Sensitivity)")
    axes[0].legend(loc="lower right")
    axes[0].grid(True, alpha=0.3)

    # Binary Screening ROC Curve
    fpr_b, tpr_b, _ = roc_curve(binary_targets, binary_probs)
    axes[1].plot(fpr_b, tpr_b, color='#d95f02', lw=2.5, label=f"Tumor Screening (AUC = {bin_auc:.4f})")
    axes[1].plot([0, 1], [0, 1], 'k--', lw=1)
    axes[1].set_title(f"Binary Tumor Screening ROC ({split_name.title()})", fontsize=12, fontweight='bold')
    axes[1].set_xlabel("False Positive Rate")
    axes[1].set_ylabel("True Positive Rate (Sensitivity)")
    axes[1].legend(loc="lower right")
    axes[1].grid(True, alpha=0.3)
    plt.tight_layout()
    roc_path = eval_dir / f"{model_name}_{split_name}_roc_curve.png"
    plt.savefig(roc_path, dpi=200)
    plt.close()

    # Plot Threshold Curve
    fig, ax = plt.subplots(figsize=(8, 5))
    th_vals = [r["threshold"] for r in thresh_records]
    ax.plot(th_vals, [r["sensitivity"] for r in thresh_records], label="Sensitivity (Recall)", color="#1b9e77", lw=2)
    ax.plot(th_vals, [r["specificity"] for r in thresh_records], label="Specificity", color="#7570b3", lw=2)
    ax.plot(th_vals, [r["precision"] for r in thresh_records], label="Precision", color="#d95f02", lw=2)
    ax.plot(th_vals, [r["f1"] for r in thresh_records], label="F1-Score", color="#e7298a", lw=2)
    ax.axvline(x=0.5, color='gray', linestyle=':', label='Default Threshold (0.50)')
    ax.set_title(f"{model_name.upper()} - Screening Threshold Trade-Off Analysis", fontsize=12, fontweight='bold')
    ax.set_xlabel("Decision Threshold (Probability of Tumor)")
    ax.set_ylabel("Metric Score")
    ax.legend(loc="lower center")
    ax.grid(True, alpha=0.3)
    plt.tight_layout()
    th_path = eval_dir / f"{model_name}_{split_name}_threshold_analysis.png"
    plt.savefig(th_path, dpi=200)
    plt.close()

    # Extract Misclassified Samples
    misclassified_indices = np.where(all_preds != all_targets)[0]
    misclassified_samples = []
    for idx in misclassified_indices[:12]:
        true_cls = CLASS_NAMES[all_targets[idx]]
        pred_cls = CLASS_NAMES[all_preds[idx]]
        prob_pred = float(all_probs[idx, all_preds[idx]])
        img_path = all_paths[idx]
        dest_filename = f"err_{idx}_true_{true_cls}_pred_{pred_cls}.jpg"
        dest_path = misclassified_dir / dest_filename
        try:
            with Image.open(img_path) as im:
                im.save(dest_path)
            misclassified_samples.append({
                "index": int(idx),
                "true_class": true_cls,
                "predicted_class": pred_cls,
                "confidence": round(prob_pred, 4),
                "image_saved": str(dest_path)
            })
        except Exception as e:
            pass

    # Save Metrics JSON
    metrics_data = {
        "model_name": model_name,
        "split": split_name,
        "total_samples": len(dataset),
        "accuracy": float(round(acc, 4)),
        "macro_precision": float(round(p_macro, 4)),
        "macro_recall": float(round(r_macro, 4)),
        "macro_specificity": float(round(spec_macro, 4)),
        "macro_f1": float(round(f1_macro, 4)),
        "macro_roc_auc": float(round(auc_macro, 4)) if auc_macro else None,
        "per_class": {
            c: {
                "precision": float(round(p_per[i], 4)),
                "recall": float(round(r_per[i], 4)),
                "specificity": float(round(spec_per[i], 4)),
                "f1": float(round(f1_per[i], 4))
            } for i, c in enumerate(CLASS_NAMES)
        },
        "binary_screening": {
            "accuracy": float(round(bin_acc, 4)),
            "sensitivity": float(round(bin_sens, 4)),
            "specificity": float(round(bin_spec, 4)),
            "precision": float(round(bin_prec, 4)),
            "f1": float(round(bin_f1, 4)),
            "roc_auc": float(round(bin_auc, 4))
        },
        "threshold_analysis": thresh_records,
        "average_inference_latency_ms": float(round(avg_inference_ms, 2)),
        "misclassified_samples": misclassified_samples
    }

    metrics_json_path = eval_dir / f"{model_name}_{split_name}_metrics.json"
    with open(metrics_json_path, "w") as f:
        json.dump(metrics_data, f, indent=2)

    return metrics_data

if __name__ == "__main__":
    import sys
    m_name = sys.argv[1] if len(sys.argv) > 1 else "resnet18"
    ckpt = Path(f"models/{m_name}_best.pth")
    test_file = Path("data/splits/test.csv")
    evaluate_model(m_name, ckpt, test_file)
