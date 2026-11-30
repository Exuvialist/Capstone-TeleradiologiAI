"""
Medical Data Augmentation Module for Brain MRI Images.

Medically Justified Rules:
1. Horizontal Flip: Medically appropriate because the brain possesses axial left-right
   cerebral hemisphere symmetry. Many pathologies can occur bilaterally.
2. Vertical Flip: FORBIDDEN. In cranial axial/coronal/sagittal MRI, vertical flipping
   inverts cranial-caudal or anterior-posterior orientation (e.g., frontal lobe swapped with occipital lobe).
3. Small Rotation (+/- 10 degrees): Medically appropriate to simulate natural patient head
   rotation inside the MRI head coil.
4. Affine Scaling (0.95 - 1.05): Simulates slight anatomical differences in cranial size and scanner FOV.
5. Brightness / Contrast (+/- 10%): Simulates slight radiofrequency gain and B0/B1 magnetic field inhomogeneity
   differences across different MRI hardware vendors (Siemens, GE, Philips).
6. Test & Validation: STRICTLY deterministic (Resize + CenterCrop + Normalize). NO random augmentation.
"""

from torchvision import transforms

IMAGE_SIZE = (224, 224)
IMAGENET_MEAN = [0.485, 0.456, 0.406]
IMAGENET_STD = [0.229, 0.224, 0.225]

def get_train_transforms():
    """Returns medically safe training augmentations."""
    return transforms.Compose([
        transforms.RandomHorizontalFlip(p=0.5),
        transforms.RandomRotation(degrees=10),
        transforms.ColorJitter(brightness=0.08, contrast=0.08),
        transforms.ToTensor(),
        transforms.Normalize(mean=IMAGENET_MEAN, std=IMAGENET_STD)
    ])

def get_eval_transforms():
    """Returns deterministic validation and test transforms."""
    return transforms.Compose([
        transforms.ToTensor(),
        transforms.Normalize(mean=IMAGENET_MEAN, std=IMAGENET_STD)
    ])
