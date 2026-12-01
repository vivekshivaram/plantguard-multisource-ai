"""Read-only quality flags and indexed exact/near-duplicate components."""

import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps
from scipy.fft import dctn
from scipy.ndimage import laplace

from .common import Components, MANIFEST_FIELDS, read_csv, relative, resolve, sha256, unique_rows, write_csv, write_json

METRIC_FIELDS = ["blur_score", "mean_brightness", "overexposed_fraction", "error"]
DUPLICATE_FIELDS = ["duplicate_group_id", "image_id", "sha256", "phash"]


class HashIndex:
    """BK-tree for exact Hamming-radius queries over unique 64-bit hashes."""

    def __init__(self) -> None:
        self.nodes: dict[int, dict[int, int]] = {}
        self.root: int | None = None

    def add(self, value: int) -> None:
        if value in self.nodes:
            return
        self.nodes[value] = {}
        if self.root is None:
            self.root = value
            return
        current = self.root
        while True:
            distance = (current ^ value).bit_count()
            children = self.nodes[current]
            if distance not in children:
                children[distance] = value
                return
            current = children[distance]

    def neighbors(self, value: int, radius: int):
        pending = [] if self.root is None else [self.root]
        while pending:
            current = pending.pop()
            distance = (current ^ value).bit_count()
            if distance <= radius:
                yield current
            pending.extend(child for edge, child in self.nodes[current].items()
                           if distance - radius <= edge <= distance + radius)


def duplicate_components(rows: list[dict[str, str]], radius: int) -> Components:
    if not 0 <= radius <= 16:
        raise ValueError("pHash distance must be between 0 and 16 (default 6).")
    components = Components([row["image_id"] for row in rows])
    exact: dict[str, str] = {}
    hashes: dict[int, str] = {}
    index = HashIndex()
    for row in sorted(rows, key=lambda item: item["image_id"]):
        identifier = row["image_id"]
        checksum = row["sha256"]
        if checksum:
            if checksum in exact:
                components.union(identifier, exact[checksum])
            else:
                exact[checksum] = identifier
        if not row["phash"]:
            continue
        value = int(row["phash"], 16)
        if value in hashes:
            components.union(identifier, hashes[value])
            continue
        for neighbor in index.neighbors(value, radius):
            components.union(identifier, hashes[neighbor])
        hashes[value] = identifier
        index.add(value)
    return components


def inspect_image(path: Path) -> dict[str, str]:
    result = dict(readable="false", phash="", quality_flags="unreadable", **dict.fromkeys(METRIC_FIELDS, ""))
    try:
        with Image.open(path) as original:
            original.verify()
        with Image.open(path) as original:
            original.load()
            image = ImageOps.exif_transpose(original).convert("RGB")
            grayscale = image.convert("L")
            pixels = np.asarray(grayscale.resize((32, 32), Image.Resampling.LANCZOS), dtype=np.float64)
            coefficients = dctn(pixels, type=2, norm="ortho")[:8, :8].flatten()
            bits = coefficients > np.median(coefficients[1:])
            bits[0] = False
            fingerprint = int.from_bytes(np.packbits(bits).tobytes(), "big")
            grayscale.thumbnail((256, 256), Image.Resampling.LANCZOS)
            values = np.asarray(grayscale, dtype=np.float64)
            rgb = np.asarray(image.resize((64, 64)), dtype=np.int16)
            blur = float(laplace(values).var())
            brightness = float(values.mean())
            exposure = float(np.mean(values >= 250))
            flags = []
            if np.max(rgb.max(axis=2) - rgb.min(axis=2)) <= 2:
                flags.append("grayscale")
            if blur < 80:
                flags.append("blur")
            if brightness < 35:
                flags.append("dark")
            if exposure > 0.35:
                flags.append("overexposed")
            if min(image.size) < 128:
                flags.append("small")
            if max(image.size) / min(image.size) > 3:
                flags.append("possible_crop")
            result.update(readable="true", phash=f"{fingerprint:016x}", quality_flags=";".join(flags),
                          blur_score=f"{blur:.6f}", mean_brightness=f"{brightness:.6f}",
                          overexposed_fraction=f"{exposure:.6f}")
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as error:
        result["error"] = str(error)
    return result


def inspect_record(task: tuple[Path, dict[str, str]]) -> dict[str, str]:
    root, row = task
    path = resolve(root, row["original_path"])
    relative(root, path)
    if not path.is_relative_to((root / "data/raw").resolve()):
        raise ValueError(f"Image must be under data/raw: {path}")
    if sha256(path) != row["sha256"]:
        raise ValueError(f"Raw image changed since inventory: {row['image_id']}; rebuild inventory.")
    return inspect_image(path)


def quality(root: Path, inventory_path: Path, output: Path, duplicates_path: Path, radius: int,
            workers: int = 18) -> None:
    rows = read_csv(inventory_path, MANIFEST_FIELDS)
    unique_rows(rows, ("image_id",), "inventory")
    if not rows:
        raise ValueError("Inventory is empty.")
    if not 0 <= radius <= 16:
        raise ValueError("pHash distance must be between 0 and 16.")
    if workers < 1:
        raise ValueError("Workers must be a positive integer.")
    workers = min(workers, os.cpu_count() or 1, len(rows), 61)
    print(f"Inspecting {len(rows):,} images with {workers} worker processes...", flush=True)
    tasks = ((root, row) for row in rows)
    if workers == 1:
        for row, result in zip(rows, map(inspect_record, tasks)):
            row.update(result)
    else:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            for completed, (row, result) in enumerate(zip(rows, pool.map(inspect_record, tasks, chunksize=32)), 1):
                row.update(result)
                if completed % 2000 == 0 or completed == len(rows):
                    print(f"Inspected {completed:,}/{len(rows):,} images", flush=True)
    print("Building deterministic duplicate groups...", flush=True)
    components = duplicate_components(rows, radius)
    lookup = {row["image_id"]: row for row in rows}
    memberships = []
    for members in components.groups():
        if len(members) > 1:
            for identifier in members:
                memberships.append(dict(duplicate_group_id=f"dup_{members[0]}", image_id=identifier,
                                        sha256=lookup[identifier]["sha256"], phash=lookup[identifier]["phash"]))
    write_csv(root, output, MANIFEST_FIELDS + METRIC_FIELDS, rows)
    write_csv(root, duplicates_path, DUPLICATE_FIELDS, memberships)
    write_json(root, output.with_suffix(".meta.json"), {
        "inventory_sha256": sha256(inventory_path), "quality_sha256": sha256(output),
        "duplicates_sha256": sha256(duplicates_path), "phash_distance": radius,
        "phash_algorithm": "exif-transpose, RGB-to-L, 32x32 Lanczos, orthonormal DCT-II 8x8, median excluding DC, DC bit zero",
        "thresholds": {"blur_laplacian_variance_below": 80, "dark_mean_below": 35,
                       "overexposed_fraction_above": 0.35, "small_min_dimension_below": 128,
                       "possible_crop_aspect_above": 3},
        "notes": "Flags are heuristics, not removal decisions. possible_crop is only an aspect-ratio warning.",
    })
    print(f"Reviewed {len(rows)} images; {len(memberships)} duplicate-group memberships; no images modified.")