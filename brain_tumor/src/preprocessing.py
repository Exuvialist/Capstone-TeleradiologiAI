import os
import hashlib
from pathlib import Path
import pandas as pd
import numpy as np
from PIL import Image
from sklearn.model_selection import train_test_split

RANDOM_SEED = 42
TARGET_SIZE = (224, 224)
CLASS_NAMES = ["glioma", "meningioma", "notumor", "pituitary"]
CLASS_TO_IDX = {cls_name: i for i, cls_name in enumerate(CLASS_NAMES)}

def compute_file_hash(file_path: Path) -> str:
    """Compute MD5 checksum for exact duplicate detection."""
    hasher = hashlib.md5()
    with open(file_path, "rb") as f:
        while chunk := f.read(65536):
            hasher.update(chunk)
    return hasher.hexdigest()

def scan_dataset(root_path: Path, dataset_name: str) -> pd.DataFrame:
    """Scan directory recursively, extract class, size, format, and hash."""
    records = []
    for split_dir in [d for d in root_path.iterdir() if d.is_dir() and not d.name.startswith('.')]:
        for class_dir in [c for c in split_dir.iterdir() if c.is_dir() and not c.name.startswith('.')]:
            class_name = class_dir.name.lower()
            if class_name not in CLASS_TO_IDX:
                continue
            for file_path in class_dir.iterdir():
                if file_path.is_file() and not file_path.name.startswith('.'):
                    try:
                        file_hash = compute_file_hash(file_path)
                        records.append({
                            "dataset": dataset_name,
                            "file_path": str(file_path.resolve()),
                            "rel_path": str(file_path.relative_to(root_path)),
                            "orig_split": split_dir.name,
                            "class_name": class_name,
                            "label": CLASS_TO_IDX[class_name],
                            "hash": file_hash
                        })
                    except Exception as e:
                        print(f"Skipping unreadable file {file_path}: {e}")
    return pd.DataFrame(records)

def create_reproducible_splits(
    epic_dir: Path,
    archive_dir: Path,
    output_dir: Path,
    train_ratio: float = 0.70,
    val_ratio: float = 0.15,
    test_ratio: float = 0.15,
    seed: int = RANDOM_SEED
):
    """
    Deduplicates Dataset A, creates stratified 70/15/15 train/val/test splits,
    and identifies unique images from Dataset B for external hospital validation.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    print("Scanning Primary Dataset (Epic and CSCR)...")
    epic_df = scan_dataset(epic_dir, "Epic_CSCR")
    print(f"Scanned {len(epic_df)} files from Epic and CSCR.")

    # Deduplicate exact hashes in primary dataset
    unique_epic_df = epic_df.drop_duplicates(subset=["hash"]).reset_index(drop=True)
    print(f"Retained {len(unique_epic_df)} unique images after exact hash deduplication.")

    # Stratified Train/Val/Test split
    # First: split train vs (val + test)
    val_test_ratio = val_ratio + test_ratio
    train_df, temp_df = train_test_split(
        unique_epic_df,
        test_size=val_test_ratio,
        random_state=seed,
        stratify=unique_epic_df["label"]
    )

    # Second: split val vs test equally
    relative_test_ratio = test_ratio / val_test_ratio
    val_df, test_df = train_test_split(
        temp_df,
        test_size=relative_test_ratio,
        random_state=seed,
        stratify=temp_df["label"]
    )

    train_df = train_df.copy()
    val_df = val_df.copy()
    test_df = test_df.copy()

    train_df["split"] = "train"
    val_df["split"] = "val"
    test_df["split"] = "test"

    # Verify zero leakage
    train_hashes = set(train_df["hash"])
    val_hashes = set(val_df["hash"])
    test_hashes = set(test_df["hash"])

    assert len(train_hashes.intersection(val_hashes)) == 0, "Train-Val leakage detected!"
    assert len(train_hashes.intersection(test_hashes)) == 0, "Train-Test leakage detected!"
    assert len(val_hashes.intersection(test_hashes)) == 0, "Val-Test leakage detected!"
    print("Verification PASSED: Exactly 0 leakage between Train, Val, and Test splits.")

    # Save splits
    train_df.to_csv(output_dir / "train.csv", index=False)
    val_df.to_csv(output_dir / "val.csv", index=False)
    test_df.to_csv(output_dir / "test.csv", index=False)
    print(f"Saved: train ({len(train_df)}), val ({len(val_df)}), test ({len(test_df)}) to {output_dir}")

    # Process External Dataset (archive (6))
    print("Scanning External Dataset (archive (6))...")
    arch_df = scan_dataset(archive_dir, "archive_6")
    print(f"Scanned {len(arch_df)} files from archive (6).")

    # Exclude any image present in Epic & CSCR
    all_epic_hashes = set(epic_df["hash"])
    external_df = arch_df[~arch_df["hash"].isin(all_epic_hashes)].drop_duplicates(subset=["hash"]).reset_index(drop=True)
    external_df["split"] = "external_val"
    external_df.to_csv(output_dir / "external_validation.csv", index=False)
    print(f"Saved: external_validation ({len(external_df)} unique unseen images) to {output_dir}")

    return {
        "train": train_df,
        "val": val_df,
        "test": test_df,
        "external_val": external_df
    }

if __name__ == "__main__":
    epic_path = Path("/Users/nareswari/Downloads/Epic and CSCR hospital Dataset")
    arch_path = Path("/Users/nareswari/Downloads/archive (6)")
    splits_dir = Path("/Users/nareswari/Downloads/BrainTumor-Detection/data/splits")
    create_reproducible_splits(epic_path, arch_path, splits_dir)
