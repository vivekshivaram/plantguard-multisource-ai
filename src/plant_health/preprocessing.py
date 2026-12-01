"""Deterministic public-dataset derivatives; raw images remain untouched."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from pathlib import Path, PureWindowsPath

from PIL import Image, ImageOps


def _read_image(path: Path, expected_sha256: str) -> Image.Image:
    try:
        contents = path.read_bytes()
    except OSError as exc:
        raise OSError(f"Cannot read source image {path}: {exc}") from exc
    if hashlib.sha256(contents).hexdigest() != expected_sha256.lower():
        raise ValueError(f"SHA256 mismatch for source image: {path}")
    try:
        with Image.open(io.BytesIO(contents)) as image:
            image.verify()
        with Image.open(io.BytesIO(contents)) as image:
            image.load()
            return ImageOps.exif_transpose(image).convert("RGB")
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValueError(f"Corrupt or unsupported source image {path}: {exc}") from exc


def run(
    manifest: Path,
    output_dir: Path,
    output_manifest: Path,
    size: int = 224,
) -> None:
    """Validate an approved public split CSV, then create padded RGB PNGs.

    Run from the project root. Preserve input columns and add processed_path
    and size. Processed paths are root-relative within the project, otherwise
    absolute. Existing destinations (including config and CSV) are rejected.
    All sources are checked before writing and rechecked when transformed.
    A write failure can leave partial outputs, which must be moved or removed
    before retrying. This helper does not approve labels or validate splits.
    """
    if isinstance(size, bool) or not isinstance(size, int) or size <= 0:
        raise ValueError("size must be a positive integer")

    root = Path.cwd().resolve()
    raw = (root / "data" / "raw").resolve()
    manifest = manifest.resolve(strict=True)
    output_dir = output_dir.resolve()
    if output_dir == raw or output_dir.is_relative_to(raw):
        raise ValueError("output_dir must not be data/raw or a directory beneath it")
    if output_dir.exists() and not output_dir.is_dir():
        raise ValueError(f"output_dir is not a directory: {output_dir}")

    required = {
        "image_id", "source", "original_path", "standard_label",
        "project_split", "sha256", "label_status",
    }
    with manifest.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        fields = list(reader.fieldnames or [])
        if not fields or len(set(fields)) != len(fields) or any(not field for field in fields):
            raise ValueError("Manifest must have nonempty, unique column names")
        missing = required.difference(fields)
        if missing:
            raise ValueError(f"Manifest missing required columns: {', '.join(sorted(missing))}")
        if {"processed_path", "size"}.intersection(fields):
            raise ValueError("Input manifest must not already contain processed_path or size")
        rows = list(reader)
    if not rows:
        raise ValueError("Manifest contains no image rows")

    image_ids: set[str] = set()
    sources: list[Path] = []
    destinations: list[Path] = []
    for row_number, row in enumerate(rows, start=2):
        if None in row or any(value is None for value in row.values()):
            raise ValueError(f"Malformed CSV row {row_number}: column count does not match header")
        if any(not row[field].strip() for field in required):
            raise ValueError(f"Required field is empty in manifest row {row_number}")
        if row["label_status"] != "approved" or row.get("eligibility", "approved") != "approved":
            raise ValueError(f"Manifest row {row_number} is not approved; release candidates cannot enter production preprocessing")
        image_id = row["image_id"]
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}", image_id):
            raise ValueError(f"Unsafe image_id in row {row_number}: {image_id!r}")
        if re.fullmatch(r"CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9]", image_id, re.IGNORECASE):
            raise ValueError(f"Reserved filename in image_id: {image_id!r}")
        if image_id.casefold() in image_ids:
            raise ValueError(f"Duplicate image_id (case-insensitive): {image_id!r}")
        image_ids.add(image_id.casefold())
        if row["source"] == "smartphone":
            raise ValueError("Smartphone holdout is sealed until the frozen evaluation pipeline")
        if row["source"] not in {"plantvillage", "plantdoc"}:
            raise ValueError(f"Unsupported source in row {row_number}: {row['source']!r}")
        if row["project_split"] not in {"train", "validation", "test_public"}:
            raise ValueError(f"Unsupported project_split in row {row_number}: {row['project_split']!r}")
        if not re.fullmatch(r"[0-9a-fA-F]{64}", row["sha256"]):
            raise ValueError(f"Invalid SHA256 in manifest row {row_number}")

        original = Path(row["original_path"])
        windows_path = PureWindowsPath(row["original_path"])
        if original.anchor or windows_path.anchor or ".." in windows_path.parts:
            raise ValueError(f"original_path must be project-root-relative without traversal: {original}")
        source = (root / original).resolve()
        if not source.is_relative_to(root):
            raise ValueError(f"Source image resolves outside the project root: {source}")
        if not source.is_file():
            raise FileNotFoundError(f"Missing source image or not a regular file: {source}")
        sources.append(source)
        destinations.append(output_dir / f"{image_id}.png")

    config_path = output_dir / "preprocessing_config.json"
    targets = [*destinations, config_path, output_manifest]
    protected = {manifest, *sources}
    resolved_targets: set[Path] = set()
    for target in targets:
        resolved = target.resolve()
        if resolved == raw or resolved.is_relative_to(raw):
            raise ValueError(f"Output must not resolve within data/raw: {target}")
        if resolved in protected:
            raise ValueError(f"Output aliases an original image or input manifest: {target}")
        if resolved in resolved_targets:
            raise ValueError(f"Output paths conflict: {target}")
        if target.exists() or target.is_symlink():
            raise FileExistsError(f"Refusing to overwrite existing output: {target}")
        if any(parent.exists() and not parent.is_dir() for parent in resolved.parents):
            raise ValueError(f"Output parent is not a directory: {target}")
        resolved_targets.add(resolved)
    if any(target in other.parents for target in resolved_targets for other in resolved_targets):
        raise ValueError("An output file path is also another output's parent directory")
    output_manifest = output_manifest.resolve()

    for row, source in zip(rows, sources):
        with _read_image(source, row["sha256"]):
            pass

    config = {
        "size": size,
        "format": "PNG",
        "color_mode": "RGB",
        "exif_transpose": True,
        "resize": "aspect-preserving contain with centered padding; no cropping",
        "interpolation": "LANCZOS",
        "padding_rgb": [0, 0, 0],
        "normalization": {
            "name": "ImageNet",
            "mean": [0.485, 0.456, 0.406],
            "std": [0.229, 0.224, 0.225],
            "apply_at": "training tensors after scaling pixels to [0, 1]",
            "baked_into_pixels": False,
        },
        "random_augmentations": [],
        "augmentation_policy": "Deferred to future training-only Engineer Two pipeline",
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    output_manifest.parent.mkdir(parents=True, exist_ok=True)
    for row, source, destination in zip(rows, sources, destinations):
        with _read_image(source, row["sha256"]) as image:
            with ImageOps.pad(
                image, (size, size), method=Image.Resampling.LANCZOS,
                color=(0, 0, 0), centering=(0.5, 0.5),
            ) as processed:
                processed.info.clear()
                with destination.open("xb") as stream:
                    processed.save(stream, format="PNG")
        row["processed_path"] = (
            destination.relative_to(root).as_posix()
            if destination.is_relative_to(root) else destination.as_posix()
        )
        row["size"] = str(size)
    with config_path.open("x", encoding="utf-8") as stream:
        json.dump(config, stream, indent=2)
        stream.write("\n")
    with output_manifest.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=[*fields, "processed_path", "size"])
        writer.writeheader()
        writer.writerows(rows)