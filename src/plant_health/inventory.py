"""Read-only image inventory and source/class counts."""

import csv
import hashlib
from collections import Counter
from pathlib import Path

from PIL import Image

from .common import MANIFEST_FIELDS, relative, resolve, sha256, write_csv
from .registry import load_registry

SPLIT_NAMES = {"train": "train", "training": "train", "test": "test", "testing": "test",
               "val": "validation", "valid": "validation", "validation": "validation"}


def image_properties(path: Path) -> dict[str, str]:
    result = dict(width="", height="", channels="", format="", readable="false")
    try:
        with Image.open(path) as image:
            result.update(width=str(image.width), height=str(image.height),
                          channels=str(len(image.getbands())), format=image.format or "")
            image.verify()
        with Image.open(path) as image:
            image.load()
        result["readable"] = "true"
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        pass
    return result


def load_acquisition_inventory(source_dir: Path) -> dict[str, str]:
    """Load source_split mapping from acquisition file_inventory.csv if available."""
    inventory_path = source_dir / "provenance" / "file_inventory.csv"
    if not inventory_path.is_file():
        return {}
    
    # Map local_path -> source_split
    mapping = {}
    try:
        with inventory_path.open(encoding="utf-8", newline="") as stream:
            reader = csv.DictReader(stream)
            if reader.fieldnames and "local_path" in reader.fieldnames and "source_split" in reader.fieldnames:
                for row in reader:
                    local_path = row.get("local_path", "").strip()
                    source_split = row.get("source_split", "").strip()
                    if local_path and source_split:
                        # Normalize path separators for comparison
                        normalized = Path(local_path).as_posix()
                        mapping[normalized] = source_split
    except (OSError, KeyError):
        pass
    
    return mapping


def inventory(root: Path, registry_path: Path, output: Path, counts_path: Path, review_only: bool = False) -> None:
    registry = load_registry(root, registry_path, allow_pending=review_only)
    
    if review_only:
        pending_sources = [row["source"] for row in registry if row["approval_status"] == "pending"]
        if pending_sources:
            print(f"Review mode: inspecting {len(pending_sources)} pending source(s): {', '.join(pending_sources)}")
        else:
            print("No pending sources to review")
    
    extensions = set(Image.registered_extensions())
    rows = []
    
    for source in registry:
        source_name = source["source"]
        directory = resolve(root, source["raw_dir"])
        
        # Load acquisition file inventory for source_split mapping
        source_dir = root / "data/raw" / source_name
        acq_inventory = load_acquisition_inventory(source_dir)
        
        for path in sorted(directory.rglob("*")):
            if not path.is_file():
                continue
            if not path.resolve().is_relative_to(directory):
                raise ValueError(f"Raw image link escapes registered directory: {path}")
            properties = image_properties(path)
            if path.suffix.lower() not in extensions and properties["readable"] == "false":
                continue
            location = relative(root, path)
            parents = path.relative_to(directory).parts[:-1]
            
            # Try to get source_split from acquisition inventory first
            location_posix = location.replace("\\", "/")
            source_split_from_acq = acq_inventory.get(location_posix, "")
            
            # Fall back to discovering from folder names if not in acquisition
            splits = {SPLIT_NAMES[part.lower()] for part in parents if part.lower() in SPLIT_NAMES}
            if len(splits) > 1:
                raise ValueError(f"Conflicting source split folders: {location}")
            source_split = source_split_from_acq or next(iter(splits), "")
            
            label = parents[-1] if parents and parents[-1].lower() not in SPLIT_NAMES else ""
            crop, separator, disease = label.partition("___")
            row = dict.fromkeys(MANIFEST_FIELDS, "")
            row.update(image_id=hashlib.sha256(f"{source_name}:{location}".encode()).hexdigest()[:24],
                       source=source_name, original_path=location, original_label=label,
                       crop_original=crop if separator else "", disease_original=disease if separator else "",
                       source_split=source_split, file_size=str(path.stat().st_size),
                       sha256=sha256(path), label_status="review", license=source["license"],
                       source_url=source["source_url"], quality_flags="" if properties["readable"] == "true" else "unreadable")
            row.update(properties)
            rows.append(row)
    
    if not rows:
        raise ValueError("No images found in registered raw directories.")
    counts = Counter((row["source"], row["original_label"], row["source_split"], row["readable"]) for row in rows)
    write_csv(root, output, MANIFEST_FIELDS, rows)
    write_csv(root, counts_path, ["source", "original_label", "source_split", "readable", "count"],
              [dict(source=key[0], original_label=key[1], source_split=key[2], readable=key[3], count=str(count))
               for key, count in sorted(counts.items())])
    print(f"Inventoried {len(rows)} images; {sum(row['readable'] != 'true' for row in rows)} unreadable.")