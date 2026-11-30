#!/usr/bin/env python3
"""Generate Engineer 1 quality and grouping review packet with pending decisions."""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

try:
    from plant_health.common import Components, relative, resolve, sha256, write_csv, write_json, read_csv
    from plant_health.templates import MAPPING_FIELDS, DECISION_FIELDS, GROUP_FIELDS
except ImportError as e:
    raise ImportError(f"Requires plant_health package: {e}")


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        prog="python scripts/build_review_packet.py",
        description="Generate review packet for Engineer 1 quality and grouping decisions.",
    )
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="Project root")
    parser.add_argument(
        "--inventory", type=Path, default=Path("data/manifests/image_inventory.csv"),
        help="Generated image inventory",
    )
    parser.add_argument(
        "--mappings", type=Path, default=Path("data/manifests/label_mapping_proposed.csv"),
        help="Proposed label mappings",
    )
    parser.add_argument(
        "--quality", type=Path, default=Path("data/manifests/quality_report.csv"),
        help="Quality report with flags",
    )
    parser.add_argument(
        "--duplicates", type=Path, default=Path("data/manifests/duplicate_groups.csv"),
        help="Exact/near-duplicate groups",
    )
    parser.add_argument(
        "--output-dir", type=Path, default=Path("data/manifests/review"),
        help="Output directory for review packet",
    )
    return parser.parse_args(argv)


def load_leaf_mapping(root: Path) -> dict[str, str]:
    """Load PlantVillage leaf_grouping/leaf-map.json; map source_key to label."""
    path = root / "data/raw/plantvillage/provenance/leaf_grouping/leaf-map.json"
    if not path.exists():
        return {}
    try:
        mapping = json.loads(path.read_text(encoding="utf-8"))
        result = {}
        for key, labels in mapping.items():
            if labels and isinstance(labels, list):
                result[key] = labels[0].split(":::")[0]  # e.g., "Peach___healthy"
        return result
    except (json.JSONDecodeError, KeyError, IndexError):
        return {}


def load_acquisition_metadata(root: Path, source: str) -> dict[str, Any]:
    """Load source acquisition.json and extract license info."""
    path = root / f"data/raw/{source}/acquisition.json"
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}


def build_mapping_review(root: Path, mappings_path: Path, output_path: Path) -> None:
    """Copy proposed mappings, preserve blank reviewed_by and notes."""
    if output_path.exists():
        print(f"Preserving existing {output_path.name}")
        return
    rows = read_csv(resolve(root, mappings_path), required=("source", "original_label", "standard_label"))
    for row in rows:
        row.setdefault("reviewed_by", "")
        row.setdefault("notes", row.get("notes", ""))
    write_csv(root, output_path, MAPPING_FIELDS, rows)
    print(f"Generated {output_path.name}: {len(rows)} mappings pending review")


def build_quality_decisions(root: Path, quality_path: Path, duplicates_path: Path, output_path: Path, leaf_map: dict[str, str]) -> None:
    """Generate quality_decisions.csv with every image and decision=review."""
    if output_path.exists():
        print(f"Preserving existing {output_path.name}")
        return
    
    inventory = read_csv(resolve(root, resolve(root, Path("data/manifests/image_inventory.csv"))), 
                        required=("image_id",))
    quality = read_csv(resolve(root, quality_path), required=("image_id", "quality_flags"))
    duplicates = read_csv(resolve(root, duplicates_path), required=("image_id",)) if resolve(root, duplicates_path).exists() else []
    
    dup_groups = {}
    for dup in duplicates:
        dup_groups[dup["image_id"]] = dup.get("duplicate_group_id", "")
    
    quality_lookup = {q["image_id"]: q["quality_flags"] for q in quality}
    rows = []
    
    for inv_row in inventory:
        image_id = inv_row["image_id"]
        flags = quality_lookup.get(image_id, "")
        reason = "Quality flags present" if flags else ""
        rows.append({
            "image_id": image_id,
            "decision": "review",
            "reviewed_by": "",
            "reason": reason,
        })
    
    write_csv(root, output_path, DECISION_FIELDS, rows)
    print(f"Generated {output_path.name}: {len(rows)} decisions pending review")


def build_groups(root: Path, inventory_path: Path, output_path: Path, leaf_map: dict[str, str]) -> None:
    """Generate groups.csv from PlantVillage leaf grouping; missing grouping=review."""
    if output_path.exists():
        print(f"Preserving existing {output_path.name}")
        return
    
    inventory = read_csv(resolve(root, inventory_path), required=("image_id", "source", "original_path"))
    rows = []
    
    for inv_row in inventory:
        if inv_row["source"] != "plantvillage":
            # Non-PlantVillage: leaf grouping not available
            rows.append({
                "image_id": inv_row["image_id"],
                "source": inv_row["source"],
                "plant_group_id": "",
                "group_status": "review",
                "reviewed_by": "",
                "evidence": "Leaf grouping unavailable; metadata review required",
            })
            continue
        
        # Try to match PlantVillage image to leaf-map; if found, group_status=grouped
        # If not found and no invented ID, group_status=review
        path = inv_row["original_path"]
        matched = False
        for leaf_key, label in leaf_map.items():
            if leaf_key in path:
                rows.append({
                    "image_id": inv_row["image_id"],
                    "source": "plantvillage",
                    "plant_group_id": leaf_key,
                    "group_status": "grouped",
                    "reviewed_by": "",
                    "evidence": "PlantVillage leaf grouping key found in image path",
                })
                matched = True
                break
        
        if not matched:
            rows.append({
                "image_id": inv_row["image_id"],
                "source": "plantvillage",
                "plant_group_id": "",
                "group_status": "review",
                "reviewed_by": "",
                "evidence": "Leaf grouping key not found in path; metadata check required",
            })
    
    write_csv(root, output_path, GROUP_FIELDS, rows)
    print(f"Generated {output_path.name}: {len(rows)} groupings pending review")


def build_license_review(root: Path, output_path: Path) -> None:
    """Generate source_license_review.csv with observed terms and ambiguity."""
    if output_path.exists():
        print(f"Preserving existing {output_path.name}")
        return
    
    rows = []
    for source in ("plantvillage", "plantdoc", "smartphone"):
        meta = load_acquisition_metadata(root, source)
        observed_license = meta.get("observed_license", "unknown")
        uncertainty = meta.get("license_uncertainty", "")
        
        rows.append({
            "source": source,
            "observed_license": observed_license,
            "uncertainty": uncertainty,
            "approval_status": "pending",
            "reviewed_by": "",
        })
    
    write_csv(root, output_path, ["source", "observed_license", "uncertainty", "approval_status", "reviewed_by"], rows)
    print(f"Generated {output_path.name}: {len(rows)} license reviews pending")


def build_approvals_proposed(root: Path, output_path: Path, hashes: dict[str, str]) -> None:
    """Generate approvals_proposed.json with G1/G2/G3 structure, no approval."""
    if output_path.exists():
        print(f"Preserving existing {output_path.name}")
        return
    
    content = {
        "G1": {
            "status": "pending",
            "reviewed_by": "",
            "reviewed_at": "",
            "evidence": "Source registry and license approval pending",
            "input_sha256": {"registry": hashes.get("registry", "")},
        },
        "G2": {
            "status": "pending",
            "reviewed_by": "",
            "reviewed_at": "",
            "evidence": "Label mapping approval pending",
            "input_sha256": {"mappings": hashes.get("mappings", "")},
        },
        "G3": {
            "status": "pending",
            "reviewed_by": "",
            "reviewed_at": "",
            "evidence": "Quality decisions and duplicate group resolution pending",
            "input_sha256": {
                "quality": hashes.get("quality", ""),
                "decisions": hashes.get("decisions", ""),
            },
        },
    }
    write_json(root, output_path, content)
    print(f"Generated {output_path.name}: approval structure with pending status")


def build_review_summary(root: Path, inventory_path: Path, quality_path: Path, 
                        duplicates_path: Path, output_path: Path) -> None:
    """Generate review_summary.json with counts by source/label/quality."""
    inventory = read_csv(resolve(root, inventory_path), required=("source", "original_label"))
    quality = read_csv(resolve(root, quality_path), required=("quality_flags",))
    duplicates = read_csv(resolve(root, duplicates_path), required=("duplicate_group_id",)) if resolve(root, duplicates_path).exists() else []
    
    summary = {
        "total_images": len(inventory),
        "by_source": Counter(row["source"] for row in inventory),
        "by_label": Counter(row["original_label"] for row in inventory),
        "quality_flagged": sum(1 for q in quality if q.get("quality_flags", "")),
        "duplicate_groups": len(set(d.get("duplicate_group_id", "") for d in duplicates if d.get("duplicate_group_id", ""))),
        "review_status": "All decisions pending Engineer 1 review",
    }
    
    # Convert Counter objects to dicts for JSON serialization
    summary["by_source"] = dict(summary["by_source"])
    summary["by_label"] = dict(summary["by_label"])
    
    write_json(root, output_path, summary)
    print(f"Generated {output_path.name}: {summary['total_images']} images, {summary['quality_flagged']} flagged")


def build_handoff(root: Path, output_path: Path) -> None:
    """Generate HANDOFF.md with next steps for Engineer 1."""
    content = """# Engineer 1 Review Packet Handoff

Generated review packet ready for human decisions. All decisions are pending approval.

## Files for Human Review

- **mapping_review.csv**: Label mapping proposals; fill `reviewed_by` and `notes` for each row.
- **quality_decisions.csv**: Every image with proposed decision=review; fill `reviewed_by` and `reason`.
- **groups.csv**: Plant/leaf grouping status; mark `group_status` and `reviewed_by` where available.
- **source_license_review.csv**: Observed license terms; mark `approval_status` and `reviewed_by`.

## After Human Review

1. Update reviewed files in `data/templates/` and `data/manifests/review/`
2. Update `configs/approvals.json` with actual hashes after edits
3. Run split command:

```bash
python -m plant_health split \\
  --mappings data/templates/approved_mappings.csv \\
  --groups data/templates/groups.csv \\
  --decisions data/templates/quality_decisions.csv \\
  --approvals configs/approvals.json
```

## Review Status

- Exact/near-duplicate groups: Check `duplicate_groups.csv` and add `reviewed_by` decisions
- PlantVillage leaf grouping: Verify group_status and evidence from metadata
- Quality flags: Review `quality_report.csv` for each flagged image
- Source boundaries: Confirm original source splits (train/test/validation) are preserved
- Smartphone images: Keep separate in test_smartphone; no training contamination

Do not overwrite existing review files; they preserve prior decisions.
"""
    output_path.write_text(content, encoding="utf-8")
    print(f"Generated {output_path.name}")


def compute_hashes(root: Path, paths: dict[str, Path]) -> dict[str, str]:
    """Compute SHA256 hashes of input files."""
    hashes = {}
    for name, path in paths.items():
        resolved = resolve(root, path)
        if resolved.exists():
            hashes[name] = sha256(resolved)
    return hashes


def main(argv=None):
    args = parse_args(argv)
    root = resolve(args.root, Path.cwd() if args.root == Path.cwd() else args.root)
    output_dir = resolve(root, args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    
    print(f"Building review packet under {output_dir}")
    
    # Load shared data
    leaf_map = load_leaf_mapping(root)
    
    # Compute input hashes for approvals
    input_paths = {
        "registry": Path("data/manifests/dataset_registry.csv"),
        "mappings": args.mappings,
        "quality": args.quality,
        "decisions": output_dir / "quality_decisions.csv",
    }
    input_hashes = compute_hashes(root, input_paths)
    
    # Generate outputs (non-overwriting)
    build_mapping_review(root, args.mappings, output_dir / "mapping_review.csv")
    build_quality_decisions(root, args.quality, args.duplicates, output_dir / "quality_decisions.csv", leaf_map)
    build_groups(root, args.inventory, output_dir / "groups.csv", leaf_map)
    build_license_review(root, output_dir / "source_license_review.csv")
    build_approvals_proposed(root, output_dir / "approvals_proposed.json", input_hashes)
    build_review_summary(root, args.inventory, args.quality, args.duplicates, output_dir / "review_summary.json")
    build_handoff(root, output_dir / "HANDOFF.md")
    
    print(f"Review packet complete: {output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
