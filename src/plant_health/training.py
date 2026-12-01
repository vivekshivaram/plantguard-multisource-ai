"""Engineer Two data-loader and model setup; no training loop or evaluation."""

import json
import os
import random
from collections import Counter
from pathlib import Path

import numpy as np
import torch
from PIL import Image, ImageOps
from torch import nn
from torch.utils.data import DataLoader, Dataset
from torchvision import models
from torchvision.transforms import InterpolationMode, v2

from .common import read_csv, resolve, sha256
from .preprocessing import _read_image
from .splitting import require_approvals

MODEL_WEIGHTS = {
    "efficientnet_b0": models.EfficientNet_B0_Weights.IMAGENET1K_V1,
    "mobilenet_v3_small": models.MobileNet_V3_Small_Weights.IMAGENET1K_V1,
}
MEAN = [0.485, 0.456, 0.406]
STD = [0.229, 0.224, 0.225]


def transform(training: bool = False):
    operations = []
    if training:
        operations.extend([
            v2.RandomHorizontalFlip(p=0.5),
            v2.RandomRotation(10, interpolation=InterpolationMode.BILINEAR, fill=0),
            v2.ColorJitter(brightness=0.15, contrast=0.15, saturation=0.1, hue=0.02),
            v2.RandomApply([v2.GaussianBlur(kernel_size=3, sigma=(0.1, 1.0))], p=0.1),
        ])
    return v2.Compose([*operations, v2.ToImage(), v2.ToDtype(torch.float32, scale=True), v2.Normalize(mean=MEAN, std=STD)])


class ManifestDataset(Dataset):
    def __init__(self, root: Path, rows: list[dict[str, str]], class_names: list[str], training: bool = False):
        self.root = root.resolve()
        if not rows or len(set(class_names)) != len(class_names) or not class_names:
            raise ValueError("A nonempty dataset and unique class order are required")
        self.classes = list(class_names)
        self.class_to_index = {name: index for index, name in enumerate(class_names)}
        self.rows = rows
        self.transform = transform(training)
        identifiers = set()
        for row in rows:
            if row["image_id"] in identifiers:
                raise ValueError("Duplicate image identity in data-loader manifest")
            identifiers.add(row["image_id"])
            if row.get("label_status") != "approved" or row.get("eligibility", "approved") != "approved":
                raise ValueError("Unapproved candidate cannot enter a training data loader")
            if row["source"] not in {"plantvillage", "plantdoc"} or row["project_split"] not in {"train", "validation"}:
                raise ValueError("Only public train/validation records may enter development loaders")
            if training and row["project_split"] != "train":
                raise ValueError("Stochastic augmentation is training-only")
            if row["standard_label"] not in self.class_to_index:
                raise ValueError("Manifest class is outside the frozen class order")
            path = resolve(self.root, row["original_path"])
            if not path.is_relative_to(self.root / "data/raw" / row["source"]):
                raise ValueError("Training source must resolve inside its registered public raw source")

    def __len__(self):
        return len(self.rows)

    def __getitem__(self, index):
        row = self.rows[index]
        with _read_image(resolve(self.root, row["original_path"]), row["sha256"]) as image:
            with ImageOps.pad(image, (224, 224), method=Image.Resampling.LANCZOS, color=(0, 0, 0), centering=(0.5, 0.5)) as padded:
                tensor = self.transform(padded)
        return tensor, self.class_to_index[row["standard_label"]]


def seed_worker(worker_id: int) -> None:
    worker_seed = torch.initial_seed() % (2 ** 32)
    random.seed(worker_seed)
    np.random.seed(worker_seed)


def verify_release(root: Path, release: Path) -> dict:
    acceptance = json.loads((release / "g4_acceptance.json").read_text(encoding="utf-8"))
    report_path = release / "splits/split_report.json"
    if acceptance.get("status") != "approved" or any(not acceptance.get(field) for field in
            ("engineer1_reviewed_by", "engineer2_accepted_by", "reviewed_at", "evidence")):
        raise ValueError("Actual G4 integrity review and Engineer Two acceptance are required")
    if acceptance.get("split_report_sha256") != sha256(report_path):
        raise ValueError("G4 acceptance refers to a different split report")
    inputs = {name: release / f"{name}.csv" for name in ("registry", "mappings", "decisions", "groups")}
    inputs["quality"] = root / "data/manifests/quality_report.csv"
    require_approvals(release / "approvals.json", inputs)
    report = json.loads(report_path.read_text(encoding="utf-8"))
    for name in ("registry", "mappings", "decisions", "groups", "quality"):
        if report["inputs"][name] != sha256(inputs[name]):
            raise ValueError(f"Approved split input changed: {name}")
    for name, checksum in report["outputs"].items():
        path = (release / "splits" / name).resolve()
        if path.parent != (release / "splits").resolve() or sha256(path) != checksum:
            raise ValueError("Approved split output changed")
    return report


def class_weights(rows: list[dict[str, str]], class_names: list[str]):
    if any(row["project_split"] != "train" for row in rows):
        raise ValueError("Loss weights must be computed from training records only")
    counts = Counter(row["standard_label"] for row in rows)
    if any(counts[name] == 0 for name in class_names):
        raise ValueError("Every output class needs training support")
    return torch.tensor([len(rows) / (len(class_names) * counts[name]) for name in class_names], dtype=torch.float32)


def build_loaders(root: Path, release: Path, sources=("plantvillage", "plantdoc"), batch_size: int = 32,
                  workers: int = 18, augment: bool = False, seed: int = 42):
    if batch_size < 1 or workers < 0 or not sources or not set(sources) <= {"plantvillage", "plantdoc"}:
        raise ValueError("Invalid batch size, workers, or public source selection")
    verify_release(root, release)
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    training = read_csv(release / "splits/train.csv")
    validation = read_csv(release / "splits/validation.csv")
    classes = sorted({row["standard_label"] for row in training})
    training = [row for row in training if row["source"] in sources]
    weights = class_weights(training, classes)
    workers = min(workers, os.cpu_count() or 1, 61)
    generator = torch.Generator().manual_seed(seed)
    options = dict(batch_size=batch_size, num_workers=workers, worker_init_fn=seed_worker,
                   pin_memory=torch.cuda.is_available(), persistent_workers=workers > 0)
    train_loader = DataLoader(ManifestDataset(root, training, classes, training=augment), shuffle=True, generator=generator, **options)
    validation_loader = DataLoader(ManifestDataset(root, validation, classes), shuffle=False, **options)
    return train_loader, validation_loader, classes, weights


def build_model(name: str, classes: int, pretrained: bool = False):
    if name not in MODEL_WEIGHTS or classes < 2:
        raise ValueError("A supported model and at least two output classes are required")
    model = getattr(models, name)(weights=MODEL_WEIGHTS[name] if pretrained else None)
    model.classifier[-1] = nn.Linear(model.classifier[-1].in_features, classes)
    return model