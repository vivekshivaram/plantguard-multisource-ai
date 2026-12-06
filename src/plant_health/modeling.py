"""Transfer-learning training and inference for the six-class subset (E1-E4).

Pipeline
--------
1. ``build_cache`` converts every split image once into a 224 x 224 RGB array
   using the project's deterministic recipe (EXIF orientation, RGB, aspect-
   preserving LANCZOS resize with centred black padding) and stores the
   arrays in one ``.npy`` file, so training epochs do not re-decode JPEGs.
2. ``CachedImages`` serves those arrays; stochastic augmentation is applied
   only to training batches, validation/test transforms are fixed.
3. ``fit`` fine-tunes an ImageNet-pretrained EfficientNet-B0 or
   MobileNetV3-Small in two stages: the new classifier head alone (backbone
   frozen), then the whole network with a lower learning rate and cosine
   decay. Class-weighted cross-entropy counters class imbalance. The epoch
   with the best validation macro F1 is kept (early stopping).
"""

from __future__ import annotations

import copy
import json
import math
import random
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np
import torch
from PIL import Image, ImageOps
from torch import nn
from torch.utils.data import DataLoader, Dataset
from torchvision.transforms import InterpolationMode, v2

from . import metrics
from .preprocessing import _read_image
from .training import MEAN, STD, build_model

IMAGE_SIZE = 224


# --------------------------------------------------------------------------- cache
def load_and_pad(path: Path, expected_sha256: str | None = None) -> np.ndarray:
    """Decode one image and return the padded 224 x 224 x 3 uint8 array."""
    if expected_sha256:
        image = _read_image(path, expected_sha256)  # verifies the checksum
    else:
        with Image.open(path) as original:
            image = ImageOps.exif_transpose(original).convert("RGB")
    with image:
        padded = ImageOps.pad(image, (IMAGE_SIZE, IMAGE_SIZE), method=Image.Resampling.LANCZOS,
                              color=(0, 0, 0), centering=(0.5, 0.5))
        return np.asarray(padded, dtype=np.uint8).copy()


def _cache_one(task: tuple[str, str]) -> np.ndarray:
    return load_and_pad(Path(task[0]), task[1])


def build_cache(root: Path, rows: list[dict], name: str, workers: int = 8) -> Path:
    """Write ``data/processed/<name>/images.npy`` and its ``index.json``."""
    directory = root / "data/processed" / name
    directory.mkdir(parents=True, exist_ok=True)
    tasks = [(str(root / row["original_path"]), row["sha256"]) for row in rows]
    array = np.lib.format.open_memmap(directory / "images.npy", mode="w+", dtype=np.uint8,
                                      shape=(len(rows), IMAGE_SIZE, IMAGE_SIZE, 3))
    with ProcessPoolExecutor(workers) as pool:
        for index, image in enumerate(pool.map(_cache_one, tasks, chunksize=32)):
            array[index] = image
    array.flush()
    index = {row["image_id"]: position for position, row in enumerate(rows)}
    (directory / "index.json").write_text(json.dumps(index), encoding="utf-8")
    return directory


class ImageCache:
    """Read-only view of a cache; the memmap is opened lazily per process."""

    def __init__(self, directory: Path) -> None:
        self.directory = Path(directory)
        self.index = json.loads((self.directory / "index.json").read_text(encoding="utf-8"))
        self._array = None

    def __getitem__(self, image_id: str) -> np.ndarray:
        if self._array is None:
            self._array = np.load(self.directory / "images.npy", mmap_mode="r")
        return self._array[self.index[image_id]]

    def __getstate__(self):  # do not pickle an open memmap into DataLoader workers
        state = dict(self.__dict__)
        state["_array"] = None
        return state


# ------------------------------------------------------------------- transforms
def make_transform(augment: bool) -> v2.Compose:
    """Tensor transform; augmentation ranges follow configs/pretraining.json.

    Training-only augmentation simulates field conditions: framing/cropping
    (random resized crop, 75-100% area), orientation (flip, +/-10 degrees),
    lighting/colour (jitter) and focus (occasional Gaussian blur).
    """
    operations = [v2.ToImage()]
    if augment:
        operations += [
            v2.RandomResizedCrop(IMAGE_SIZE, scale=(0.75, 1.0), ratio=(0.9, 1.1), antialias=True),
            v2.RandomHorizontalFlip(p=0.5),
            v2.RandomRotation(10, interpolation=InterpolationMode.BILINEAR, fill=0),
            v2.ColorJitter(brightness=0.15, contrast=0.15, saturation=0.1, hue=0.02),
            v2.RandomApply([v2.GaussianBlur(kernel_size=3, sigma=(0.1, 1.0))], p=0.1),
        ]
    operations += [v2.ToDtype(torch.float32, scale=True), v2.Normalize(mean=MEAN, std=STD)]
    return v2.Compose(operations)


class CachedImages(Dataset):
    def __init__(self, cache: ImageCache, rows: list[dict], classes: list[str], augment: bool = False):
        self.cache, self.rows, self.augment = cache, rows, augment
        self.labels = [classes.index(row["standard_label"]) for row in rows]
        self.transform = make_transform(augment)

    def __len__(self) -> int:
        return len(self.rows)

    def __getitem__(self, index: int):
        image = torch.from_numpy(np.array(self.cache[self.rows[index]["image_id"]])).permute(2, 0, 1)
        return self.transform(image), self.labels[index]


# ------------------------------------------------------------------- training
@dataclass
class TrainConfig:
    """Hyper-parameters; defaults follow configs/pretraining.json (shortened schedule)."""

    model: str = "efficientnet_b0"
    augment: bool = False
    seed: int = 42
    batch_size: int = 32
    head_epochs: int = 2
    finetune_epochs: int = 8
    head_lr: float = 1e-3
    finetune_lr: float = 1e-4
    weight_decay: float = 1e-4
    patience: int = 3
    workers: int = 4
    early_stopping: bool = True
    extra: dict = field(default_factory=dict)


def device() -> torch.device:
    if torch.cuda.is_available():
        return torch.device("cuda")
    if torch.backends.mps.is_available():
        return torch.device("mps")
    return torch.device("cpu")


def seed_everything(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)


def _seed_worker(worker_id: int) -> None:
    seed = torch.initial_seed() % 2 ** 32
    random.seed(seed)
    np.random.seed(seed)


def class_weights(labels: list[int], num_classes: int) -> torch.Tensor:
    """Inverse-frequency weights n / (K * n_k) computed from training labels only."""
    counts = np.bincount(labels, minlength=num_classes)
    if (counts == 0).any():
        raise ValueError("Every class needs at least one training image")
    return torch.tensor(len(labels) / (num_classes * counts), dtype=torch.float32)


def loader(dataset: Dataset, config: TrainConfig, shuffle: bool) -> DataLoader:
    generator = torch.Generator().manual_seed(config.seed)
    return DataLoader(dataset, batch_size=config.batch_size, shuffle=shuffle, generator=generator,
                      num_workers=config.workers, worker_init_fn=_seed_worker,
                      persistent_workers=config.workers > 0)


@torch.no_grad()
def predict_probabilities(model: nn.Module, data: DataLoader, target: torch.device) -> np.ndarray:
    model.eval()
    outputs = [torch.softmax(model(images.to(target)), dim=1).cpu() for images, _ in data]
    return torch.cat(outputs).numpy()


def _set_backbone_trainable(model: nn.Module, trainable: bool) -> None:
    for parameter in model.features.parameters():
        parameter.requires_grad = trainable


def fit(cache: ImageCache, train_rows: list[dict], validation_rows: list[dict], classes: list[str],
        config: TrainConfig, log=print) -> tuple[nn.Module, list[dict]]:
    """Train one model; returns the best-validation model and the epoch history."""
    seed_everything(config.seed)
    target = device()
    train_data = CachedImages(cache, train_rows, classes, augment=config.augment)
    validation_data = CachedImages(cache, validation_rows, classes)
    train_loader = loader(train_data, config, shuffle=True)
    validation_loader = loader(validation_data, config, shuffle=False)
    model = build_model(config.model, len(classes), pretrained=True).to(target)
    criterion = nn.CrossEntropyLoss(weight=class_weights(train_data.labels, len(classes)).to(target))
    total_epochs = config.head_epochs + config.finetune_epochs
    best_score, best_state, history, stale = -math.inf, None, [], 0
    optimizer = scheduler = None
    for epoch in range(1, total_epochs + 1):
        if epoch == 1:  # stage 1: train only the new classifier head
            _set_backbone_trainable(model, False)
            optimizer = torch.optim.AdamW(model.classifier.parameters(), lr=config.head_lr,
                                          weight_decay=config.weight_decay)
        if epoch == config.head_epochs + 1:  # stage 2: fine-tune everything
            _set_backbone_trainable(model, True)
            optimizer = torch.optim.AdamW(model.parameters(), lr=config.finetune_lr,
                                          weight_decay=config.weight_decay)
            scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=config.finetune_epochs)
            stale = 0  # patience counts fine-tune epochs only
        started = time.time()
        model.train()
        running, seen = 0.0, 0
        for images, labels in train_loader:
            images, labels = images.to(target), labels.to(target)
            optimizer.zero_grad(set_to_none=True)
            loss = criterion(model(images), labels)
            loss.backward()
            optimizer.step()
            running += loss.item() * len(labels)
            seen += len(labels)
        if scheduler is not None and epoch > config.head_epochs:
            scheduler.step()
        probabilities = predict_probabilities(model, validation_loader, target)
        predicted = probabilities.argmax(axis=1)
        summary = metrics.summarize(validation_data.labels, predicted, len(classes))
        record = {"epoch": epoch, "stage": "head" if epoch <= config.head_epochs else "finetune",
                  "train_loss": running / seen, "val_accuracy": summary["accuracy"],
                  "val_macro_f1": summary["macro_f1"], "seconds": time.time() - started}
        history.append(record)
        log(json.dumps(record))
        if summary["macro_f1"] > best_score:
            best_score, best_state, stale = summary["macro_f1"], copy.deepcopy(model.state_dict()), 0
        else:
            stale += 1
        if (config.early_stopping and epoch > config.head_epochs and stale >= config.patience):
            log(f"Early stopping after epoch {epoch}")
            break
    if config.early_stopping and best_state is not None:
        model.load_state_dict(best_state)
    return model, history


def save_checkpoint(path: Path, model: nn.Module, classes: list[str], config: TrainConfig, extra: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    torch.save({"state_dict": model.state_dict(), "classes": classes, "config": asdict(config),
                "image_size": IMAGE_SIZE, "mean": MEAN, "std": STD, **extra}, path)


def load_checkpoint(path: Path, map_location="cpu") -> tuple[nn.Module, dict]:
    checkpoint = torch.load(path, map_location=map_location, weights_only=False)
    model = build_model(checkpoint["config"]["model"], len(checkpoint["classes"]), pretrained=False)
    model.load_state_dict(checkpoint["state_dict"])
    return model.eval(), checkpoint
