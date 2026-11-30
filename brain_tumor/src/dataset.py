import torch
from torch.utils.data import Dataset, DataLoader
from PIL import Image
import pandas as pd
import numpy as np
from pathlib import Path
from typing import Optional, Callable

CLASS_NAMES = ["glioma", "meningioma", "notumor", "pituitary"]

class BrainTumorDataset(Dataset):
    """
    Robust PyTorch Dataset for Brain MRI Tumor Detection.
    Handles RGB/Grayscale/RGBA conversions and standardizes to 3-channel tensors.
    """
    def __init__(self, csv_file: Path, transform: Optional[Callable] = None, in_memory: bool = False):
        self.df = pd.read_csv(csv_file)
        self.transform = transform
        self.classes = CLASS_NAMES
        self.class_to_idx = {c: i for i, c in enumerate(CLASS_NAMES)}
        self.in_memory = in_memory
        self.cached_images = []
        if self.in_memory:
            for p in self.df["file_path"]:
                with Image.open(p) as img:
                    self.cached_images.append(img.convert("RGB").copy())

    def __len__(self):
        return len(self.df)

    def __getitem__(self, idx):
        row = self.df.iloc[idx]
        image_path = row["file_path"]
        label = int(row["label"])

        if self.in_memory:
            image = self.cached_images[idx]
        else:
            try:
                with Image.open(image_path) as img:
                    image = img.convert("RGB")
            except Exception as e:
                raise RuntimeError(f"Error opening image at {image_path}: {e}")

        if self.transform is not None:
            image = self.transform(image)

        return image, label, image_path

def get_class_weights(train_csv: Path) -> torch.Tensor:
    """
    Calculate inverse frequency class weights to counteract class imbalance.
    Weight_c = Total / (N_classes * Count_c)
    """
    df = pd.read_csv(train_csv)
    counts = df["label"].value_counts().sort_index()
    total_samples = len(df)
    n_classes = len(counts)
    
    weights = total_samples / (n_classes * counts.values)
    # Normalize weights so they sum to n_classes
    weights = weights / np.sum(weights) * n_classes
    return torch.tensor(weights, dtype=torch.float32)

def create_dataloaders(splits_dir: Path, batch_size: int = 32, num_workers: int = 0):
    """Creates Train, Validation, and Test dataloaders."""
    from src.augmentation import get_train_transforms, get_eval_transforms

    train_ds = BrainTumorDataset(splits_dir / "train.csv", transform=get_train_transforms())
    val_ds = BrainTumorDataset(splits_dir / "val.csv", transform=get_eval_transforms())
    test_ds = BrainTumorDataset(splits_dir / "test.csv", transform=get_eval_transforms())

    train_loader = DataLoader(train_ds, batch_size=batch_size, shuffle=True, num_workers=num_workers, pin_memory=False)
    val_loader = DataLoader(val_ds, batch_size=batch_size, shuffle=False, num_workers=num_workers, pin_memory=False)
    test_loader = DataLoader(test_ds, batch_size=batch_size, shuffle=False, num_workers=num_workers, pin_memory=False)

    return train_loader, val_loader, test_loader
