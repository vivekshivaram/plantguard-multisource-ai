#!/usr/bin/env python3
"""Generate Engineer 1 quality and grouping review packet with pending decisions."""

import argparse
import json
from collections import Counter
from pathlib import Path

try:
    from plant_health.common import resolve, sha256, write_csv, write_json, read_csv
    from plant_health.templates import MAPPING_FIELDS, DECISION_FIELDS, GROUP_FIELDS
except ImportError as e:
    raise ImportError(f"Requires plant_health package: {e}")


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        prog="python scripts/build_review_packet.py",
        description="Generate review packet for Engineer 1 quality and grouping decisions.",
    )
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="Project root")
    parser.add_argument("--inventory", type=Path, default=Path("data/manifests/image_inventory.csv"))
    parser.add_argument("--mappings", type=Path, default=Path("data/manifests/label_mapping_proposed.csv"))
    parser.add_argument("--quality", type=Path, default=Path("data/manifests/quality_report.csv"))
    parser.add_argument("--duplicates", type=Path, default=Path("data/manifests/duplicate_groups.csv"))
    parser.add_argument("--output-dir", type=Path, default=Path("data/manifests/review"))
    return parser.parse_args(argv)


def load_leaf_mapping(root: Path) -> dict[str, str]:
    """Load PlantVillage leaf_grouping/leaf-map.json."""
    path = root / "data/raw/plantvillage/provenance/leaf_grouping/leaf-map.json"
    if not path.exists():
        return {}
    try:
        mapping = json.loads(path.read_text(encoding="utf-8"))
        return {key: labels[0].split(":::")[0] for key, labels in mapping.items() if labels}
    except (json.JSONDecodeError, KeyError, IndexError):
        return {}


def load_acquisition_metadata(root: Path, source: str) -> dict:
    """Load source acquisition.json."""
    path = root / f"data/raw/{source}/acquisition.json"
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}


def skip_if_exists(path: Path, name: str):
    """Return True if file exists; print preservation message."""
    if path.exists():
        print(f"Preserving existing {name}")
        return True
    return False


def build_mapping_review(root: Path, mappings_path: Path, output_path: Path):
    """Copy proposed mappings, preserve blank reviewed_by."""
    if skip_if_exists(output_path, output_path.name):
        return
    rows = read_csv(resolve(root, mappings_path), required=("source", "original_label", "standard_label"))
    write_csv(root, output_path, MAPPING_FIELDS, rows)
    print(f"Generated {output_path.name}: {len(rows)} mappings pending review")


def build_quality_decisions(root: Path, inventory_path: Path, quality_path: Path, 
                            duplicates_path: Path, output_path: Path):
    """Generate quality_decisions.csv with every image; decision=review."""
    if skip_if_exists(output_path, output_path.name):
        return
    
    inventory = read_csv(resolve(root, inventory_path), required=("image_id",))
    quality = read_csv(resolve(root, quality_path), required=("image_id", "quality_flags"))
    dup_path = resolve(root, duplicates_path)
    duplicates = read_csv(dup_path, required=("image_id",)) if dup_path.exists() else []
    
    quality_lookup = {q["image_id"]: q["quality_flags"] for q in quality}
    dup_groups = {d["image_id"]: d.get("duplicate_group_id", "") for d in duplicates}
    
    rows, flagged, dups = [], 0, 0
    for inv_row in inventory:
        image_id = inv_row["image_id"]
        flags = quality_lookup.get(image_id, "")
        dup_group = dup_groups.get(image_id, "")
        
        reasons = []
        if flags:
            reasons.append(f"Quality flags: {flags}")
            flagged += 1
        if dup_group:
            reasons.append(f"Part of {dup_group}")
            dups += 1
        
        rows.append({
            "image_id": image_id,
            "decision": "review",
            "reviewed_by": "",
            "reason": "; ".join(reasons) if reasons else "No quality issues",
        })
    
    write_csv(root, output_path, DECISION_FIELDS, rows)
    print(f"Generated {output_path.name}: {len(rows)} decisions; {flagged} flagged, {dups} duplicates")


def build_groups(root: Path, inventory_path: Path, output_path: Path, leaf_map: dict):
    """Generate groups.csv from metadata."""
    if skip_if_exists(output_path, output_path.name):
        return
    
    inventory = read_csv(resolve(root, inventory_path), required=("image_id", "source", "original_path"))
    rows, grouped_pv, review_pv, plantdoc = [], 0, 0, 0
    
    for inv_row in inventory:
        image_id, source, path_str = inv_row["image_id"], inv_row["source"], inv_row["original_path"].replace("\\", "/")
        
        if source == "plantvillage":
            matched = any(leaf_key in path_str for leaf_key in leaf_map.keys())
            if matched:
                for leaf_key in sorted(leaf_map.keys()):
                    if leaf_key in path_str:
                        rows.append({
                            "image_id": image_id, "source": "plantvillage", "plant_group_id": leaf_key,
                            "group_status": "grouped", "reviewed_by": "", "evidence": "PlantVillage leaf-map key matched"
                        })
                        grouped_pv += 1
                        break
            else:
                rows.append({
                    "image_id": image_id, "source": "plantvillage", "plant_group_id": "",
                    "group_status": "review", "reviewed_by": "", "evidence": "Leaf-map key not found in path"
                })
                review_pv += 1
        else:
            rows.append({
                "image_id": image_id, "source": source, "plant_group_id": "",
                "group_status": "review", "reviewed_by": "", "evidence": f"Grouping not available for {source}"
            })
            plantdoc += (1 if source == "plantdoc" else 0)
    
    write_csv(root, output_path, GROUP_FIELDS, rows)
    print(f"Generated {output_path.name}: {len(rows)} groups; PV grouped={grouped_pv} review={review_pv}")


def build_license_review(root: Path, output_path: Path):
    """Generate source_license_review.csv."""
    if skip_if_exists(output_path, output_path.name):
        return
    
    rows = []
    for source in ("plantvillage", "plantdoc", "smartphone"):
        meta = load_acquisition_metadata(root, source)
        rows.append({
            "source": source,
            "observed_license": meta.get("observed_license", "unknown"),
            "uncertainty": meta.get("license_uncertainty", ""),
            "approval_status": "pending",
            "reviewed_by": "",
        })
    
    write_csv(root, output_path, ["source", "observed_license", "uncertainty", "approval_status", "reviewed_by"], rows)
    print(f"Generated {output_path.name}: {len(rows)} license reviews pending")


def build_approvals_proposed(root: Path, output_path: Path, hashes: dict):
    """Generate approvals_proposed.json."""
    if skip_if_exists(output_path, output_path.name):
        return
    
    content = {
        "G1": {"status": "pending", "reviewed_by": "", "reviewed_at": "", "evidence": "Source registry and license approval pending",
               "input_sha256": {"registry": hashes.get("registry", "")}},
        "G2": {"status": "pending", "reviewed_by": "", "reviewed_at": "", "evidence": "Label mapping approval pending",
               "input_sha256": {"mappings": hashes.get("mappings", "")}},
        "G3": {"status": "pending", "reviewed_by": "", "reviewed_at": "", "evidence": "Quality decisions and duplicate resolution pending",
               "input_sha256": {"quality": hashes.get("quality", ""), "decisions": hashes.get("decisions", "")}},
    }
    write_json(root, output_path, content)
    print(f"Generated {output_path.name}: approval structure pending")


def build_review_summary(root: Path, inventory_path: Path, quality_path: Path, 
                        duplicates_path: Path, output_path: Path):
    """Generate review_summary.json."""
    if skip_if_exists(output_path, output_path.name):
        return
    
    inventory = read_csv(resolve(root, inventory_path), required=("source", "original_label"))
    quality = read_csv(resolve(root, quality_path), required=("quality_flags",))
    dup_path = resolve(root, duplicates_path)
    duplicates = read_csv(dup_path, required=("duplicate_group_id",)) if dup_path.exists() else []
    
    summary = {
        "total_images": len(inventory),
        "by_source": dict(Counter(r["source"] for r in inventory)),
        "quality_flagged": sum(1 for q in quality if q.get("quality_flags", "")),
        "duplicate_groups": len(set(d.get("duplicate_group_id", "") for d in duplicates if d.get("duplicate_group_id", ""))),
        "review_status": "All decisions pending Engineer 1 review",
    }
    write_json(root, output_path, summary)
    print(f"Generated {output_path.name}: {summary['total_images']} images, {summary['quality_flagged']} flagged")


def build_handoff(root: Path, output_path: Path):
    """Generate HANDOFF.md."""
    if skip_if_exists(output_path, output_path.name):
        return
    
    output_path.write_text("""# Engineer 1 Review Packet Handoff

Generated review packet ready for human decisions. All decisions are pending approval.

## Files for Human Review
- **mapping_review.csv**: Label mapping proposals; fill reviewed_by and notes.
- **quality_decisions.csv**: Every image with decision=review; fill reviewed_by and reason.
- **groups.csv**: Plant/leaf grouping status; mark group_status and reviewed_by.
- **source_license_review.csv**: Observed license terms; mark approval_status and reviewed_by.

## After Human Review
1. Update reviewed files in data/templates/ and data/manifests/review/
2. Update configs/approvals.json with actual hashes after edits
3. Run split command:

```bash
python -m plant_health split \\
  --mappings data/templates/approved_mappings.csv \\
  --groups data/templates/groups.csv \\
  --decisions data/templates/quality_decisions.csv \\
  --approvals configs/approvals.json
```

## Review Status
- Exact/near-duplicate groups: Check duplicate_groups.csv; add reviewed_by decisions
- PlantVillage leaf grouping: Verify group_status and evidence from metadata
- Quality flags: Review quality_report.csv for each flagged image
- Source boundaries: Confirm original source splits (train/test) preserved
- Smartphone: Keep separate in test_smartphone; no training contamination

Do not overwrite existing review files; they preserve prior decisions.
""", encoding="utf-8")
    print(f"Generated {output_path.name}")


def compute_hashes(root: Path, paths: dict) -> dict:
    """Compute SHA256 hashes."""
    return {name: sha256(resolve(root, path)) for name, path in paths.items() if resolve(root, path).exists()}


def main(argv=None):
    args = parse_args(argv)
    root = resolve(args.root, Path.cwd() if args.root == Path.cwd() else args.root)
    output_dir = resolve(root, args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    
    print(f"Building review packet under {output_dir}")
    
    leaf_map = load_leaf_mapping(root)
    input_hashes = compute_hashes(root, {
        "registry": Path("data/manifests/dataset_registry.csv"),
        "mappings": args.mappings,
        "quality": args.quality,
        "decisions": output_dir / "quality_decisions.csv",
    })
    
    build_mapping_review(root, args.mappings, output_dir / "mapping_review.csv")
    build_quality_decisions(root, args.inventory, args.quality, args.duplicates, output_dir / "quality_decisions.csv")
    build_groups(root, args.inventory, output_dir / "groups.csv", leaf_map)
    build_license_review(root, output_dir / "source_license_review.csv")
    build_approvals_proposed(root, output_dir / "approvals_proposed.json", input_hashes)
    build_review_summary(root, args.inventory, args.quality, args.duplicates, output_dir / "review_summary.json")
    build_handoff(root, output_dir / "HANDOFF.md")
    
    print(f"Review packet complete: {output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

