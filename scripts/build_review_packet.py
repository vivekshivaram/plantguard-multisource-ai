#!/usr/bin/env python3
"""Generate Engineer 1 quality and grouping review packet with pending decisions."""

import argparse
import json
from collections import Counter
from pathlib import Path

try:
    from plant_health.common import Components, MANIFEST_FIELDS, filesystem_root, output_path, resolve, sha256, unique_rows, write_csv, write_json, read_csv
    from plant_health.splitting import join_related, permitted_splits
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


def load_leaf_mapping(root: Path) -> dict[str, list[str]]:
    """Load PlantVillage leaf_grouping/leaf-map.json."""
    path = root / "data/raw/plantvillage/provenance/leaf_grouping/leaf-map.json"
    if not path.exists():
        return {}
    acquisition = load_acquisition_metadata(root, "plantvillage")
    recorded = [record for record in acquisition.get("downloads", [])
                if record["path"].replace("\\", "/") == "provenance/leaf_grouping/leaf-map.json"]
    if len(recorded) != 1 or recorded[0]["sha256"] != sha256(path):
        raise ValueError("PlantVillage leaf metadata differs from acquisition evidence")
    mapping = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(mapping, dict) or any(
        not isinstance(key, str) or not isinstance(labels, list)
        or any(not isinstance(label, str) or ":::" not in label for label in labels)
        for key, labels in mapping.items()
    ):
        raise ValueError("Invalid PlantVillage leaf grouping metadata")
    return mapping


def load_acquisition_metadata(root: Path, source: str) -> dict:
    """Load source acquisition.json."""
    path = root / f"data/raw/{source}/acquisition.json"
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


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
            "reason": "; ".join(reasons) if reasons else "No heuristic flags; human keep/exclude decision still required",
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
            identifier = Path(path_str).name.replace("_final_masked", "").split("___")[-1].split("copy")[0]
            for extension in (".jpg", ".JPG", ".png", ".PNG"):
                identifier = identifier.replace(extension, "")
            key = identifier.lower().strip()
            label = inv_row["original_label"]
            candidates = sorted({value for value in leaf_map.get(key, []) if value.rsplit(":::", 1)[0] == label})
            if len(candidates) == 1:
                rows.append({
                    "image_id": image_id, "source": source, "plant_group_id": candidates[0],
                    "group_status": "grouped", "reviewed_by": "",
                    "evidence": f"Publisher leaf-map.json exact key={key}; class-specific leaf ID retained; review pending",
                })
                grouped_pv += 1
            else:
                rows.append({
                    "image_id": image_id, "source": "plantvillage", "plant_group_id": "",
                    "group_status": "review", "reviewed_by": "", "evidence": f"Publisher lookup key={key}: {len(candidates)} class-specific matches; no group inferred"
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
                        duplicates_path: Path, target: Path):
    """Generate review_summary.json."""
    inventory = read_csv(resolve(root, inventory_path), required=("source", "original_label"))
    quality = read_csv(resolve(root, quality_path), required=("quality_flags",))
    dup_path = resolve(root, duplicates_path)
    duplicates = read_csv(dup_path, required=("duplicate_group_id", "image_id"))
    directory = target.parent
    groups = read_csv(directory / "groups.csv", GROUP_FIELDS)
    mappings = read_csv(directory / "mapping_review.csv", MAPPING_FIELDS)
    decisions = read_csv(directory / "quality_decisions.csv", DECISION_FIELDS)
    lookup = {row["image_id"]: row for row in inventory}
    if set(unique_rows(groups, ("image_id",), "review groups")) != {(key,) for key in lookup}:
        raise ValueError("Preserved grouping review is stale; reconcile its image IDs before rebuilding")
    if set(unique_rows(decisions, ("image_id",), "quality decisions")) != {(key,) for key in lookup}:
        raise ValueError("Preserved quality decisions are stale; reconcile their image IDs before rebuilding")
    expected_labels = {(row["source"], row["original_label"]) for row in inventory if row["source"] in {"plantvillage", "plantdoc"}}
    if set(unique_rows(mappings, ("source", "original_label"), "mapping review")) != expected_labels:
        raise ValueError("Preserved mapping review is stale; reconcile its public label pairs")
    for row in groups:
        if row["source"] != lookup[row["image_id"]]["source"]:
            raise ValueError("Grouping review source disagrees with inventory")
    components = Components(list(lookup))
    join_related(components, [(row["image_id"], row["duplicate_group_id"]) for row in duplicates])
    join_related(components, [(row["image_id"], f"{row['source']}:{row['plant_group_id']}")
                              for row in groups if row["plant_group_id"] and row["group_status"] == "grouped"])
    conflicts = []
    mixed_labels = 0
    for members in components.groups():
        if len({lookup[identifier]["original_label"] for identifier in members}) > 1:
            mixed_labels += 1
        try:
            permitted_splits(members, lookup)
        except ValueError as error:
            for identifier in members:
                row = lookup[identifier]
                conflicts.append(dict(component_id=members[0], image_id=identifier, source=row["source"],
                                      source_split=row["source_split"], original_label=row["original_label"],
                                      original_path=row["original_path"], reason=str(error)))
    conflict_path = directory / "boundary_conflicts.csv"
    write_csv(root, conflict_path, ["component_id", "image_id", "source", "source_split", "original_label", "original_path", "reason"], conflicts)
    mapping_sources = {}
    for row in mappings:
        if row["standard_label"] and row["label_status"] != "excluded":
            mapping_sources.setdefault(row["standard_label"], set()).add(row["source"])
    flag_counts = Counter(flag for row in quality for flag in row["quality_flags"].split(";") if flag)
    registry_path = root / "data/manifests/dataset_registry.csv"
    summary = {
        "total_images": len(inventory),
        "by_source": dict(Counter(r["source"] for r in inventory)),
        "by_source_label": dict(sorted(Counter(f"{row['source']}:{row['original_label']}" for row in inventory).items())),
        "by_source_split": dict(sorted(Counter(f"{row['source']}:{row['source_split']}" for row in inventory).items())),
        "quality_flagged": sum(1 for q in quality if q.get("quality_flags", "")),
        "quality_flags": dict(sorted(flag_counts.items())),
        "duplicate_groups": len(set(d.get("duplicate_group_id", "") for d in duplicates if d.get("duplicate_group_id", ""))),
        "duplicate_memberships": len(duplicates),
        "grouped_by_source": dict(Counter(row["source"] for row in groups if row["plant_group_id"] and row["group_status"] == "grouped")),
        "missing_group_by_source": dict(Counter(row["source"] for row in groups if not row["plant_group_id"] and row["group_status"] != "singleton")),
        "pending_group_reviews": sum(not row["reviewed_by"] or row["group_status"] == "review" for row in groups),
        "pending_quality_decisions": sum(row["decision"] not in {"keep", "exclude"} or not row["reviewed_by"] for row in decisions),
        "pending_mapping_decisions": sum(row["label_status"] not in {"approved", "excluded"} or not row["reviewed_by"] for row in mappings),
        "proposed_shared_classes": sorted(label for label, sources in mapping_sources.items() if len(sources) >= 2),
        "boundary_conflict_components": len({row["component_id"] for row in conflicts}),
        "boundary_conflict_images": len(conflicts),
        "mixed_original_label_components": mixed_labels,
        "audit_scope": "All inventoried images, including pending or proposed exclusions; conflicts must be rechecked after actual review decisions.",
        "smartphone_collection": "Legacy optional support; original collection no longer required",
        "external_web": "Authorized separate PlantWild v2 evaluation workflow; see data/manifests/external/ and docs/data-contract.md. Not training data or proven independent provenance.",
        "current_input_sha256": compute_hashes(root, {"registry": registry_path, "inventory": inventory_path,
            "quality": quality_path, "duplicates": duplicates_path, "mappings": directory / "mapping_review.csv",
            "groups": directory / "groups.csv", "decisions": directory / "quality_decisions.csv"}),
        "review_status": "Human approval gates required; no final split or G4 acceptance implied",
    }
    write_json(root, target, summary)
    print(f"Generated {target.name}: {summary['total_images']} images, {summary['quality_flagged']} flagged, {summary['boundary_conflict_components']} boundary-conflict components")


def build_handoff(root: Path, output_path: Path):
    """Generate HANDOFF.md."""
    output_path.write_text("""# Engineer 1 Review Packet Handoff

Generated review packet ready for human decisions. All decisions are pending approval.

## Files for Human Review
- **mapping_review.csv**: Label mapping proposals; fill reviewed_by and notes.
- **quality_decisions.csv**: Every image with decision=review; fill reviewed_by and reason.
- **groups.csv**: Plant/leaf grouping status; mark group_status and reviewed_by.
- **source_license_review.csv**: Observed license terms; mark approval_status and reviewed_by.

## After Human Review
1. Complete mapping/group/license reviews in data/manifests/review/. Preserve generated conflict-resolution outputs and create a separately reviewed quality_decisions_final.csv from resolution/quality_decisions_resolved.csv; see docs/engineer-1-handoff.md.
2. Record source approval in dataset_registry.csv only after actual license/source review.
3. Rerun this builder to refresh review_summary.json.current_input_sha256. Existing human decisions are preserved.
4. Update approvals_proposed.json with actual reviewer, date, evidence, and current input hashes only after approval. Bind G3 decisions to the finalized quality_decisions_final.csv SHA256, not the original review CSV hash reported by this builder.
5. Review baseline boundary_conflicts.csv alongside resolution/resolution_report.json. Authorized exclusions do not grant approval or fix missing grouping evidence; never change original source partitions.
6. Run split command:

```powershell
python -m plant_health split --mappings data/manifests/review/mapping_review.csv --groups data/manifests/review/groups.csv --decisions data/manifests/review/quality_decisions_final.csv --approvals data/manifests/review/approvals_proposed.json
```

## Review Status
- Exact/near-duplicate groups: Inspect evidence; do not hand-edit generated duplicate memberships. Correct analysis settings and renew review if needed.
- PlantVillage leaf grouping: Verify group_status and evidence from metadata
- Quality flags: Review quality_report.csv for each flagged image
- Source boundaries: Confirm original source splits (train/test) preserved
- External website candidates: Separate PlantWild v2 manifest; no training contamination. Quarantines must not enter the future reviewed E5 release.

Website evaluation replaces mandatory original smartphone collection. It is not original smartphone photography or proven independent web provenance. Review labels, CC BY-NC-ND 4.0 use rights, quality, and supported class coverage before G6-authorized frozen-model evaluation.
G4 requires a successful approved split, Engineer 1 integrity review, and explicit Engineer 2 acceptance.
The builder preserves review CSVs and approval decisions; summary, conflict audit, and this generated handoff refresh on rerun.
""", encoding="utf-8")
    print(f"Generated {output_path.name}")


def compute_hashes(root: Path, paths: dict) -> dict:
    """Compute SHA256 hashes."""
    return {name: sha256(resolve(root, path)) for name, path in paths.items() if resolve(root, path).exists()}


def main(argv=None):
    args = parse_args(argv)
    root = filesystem_root(args.root)
    output_dir = output_path(root, args.output_dir)
    inputs = {name: resolve(root, getattr(args, name)) for name in ("inventory", "mappings", "quality", "duplicates")}
    targets = [output_dir / name for name in ("mapping_review.csv", "quality_decisions.csv", "groups.csv", "source_license_review.csv", "approvals_proposed.json", "review_summary.json", "boundary_conflicts.csv", "HANDOFF.md")]
    if set(targets) & set(inputs.values()) or output_dir.exists() and not output_dir.is_dir():
        raise ValueError("Review output must be a separate directory and cannot overwrite pipeline inputs")
    for target in targets:
        output_path(root, target)
    inventory = {key[0]: row for key, row in unique_rows(read_csv(inputs["inventory"], MANIFEST_FIELDS), ("image_id",), "inventory").items()}
    quality = {key[0]: row for key, row in unique_rows(read_csv(inputs["quality"], MANIFEST_FIELDS), ("image_id",), "quality").items()}
    if not inventory or set(inventory) != set(quality):
        raise ValueError("Quality report must cover exactly the current nonempty inventory")
    metadata = json.loads(inputs["quality"].with_suffix(".meta.json").read_text(encoding="utf-8"))
    for name in ("inventory", "quality", "duplicates"):
        if metadata.get(f"{name}_sha256") != sha256(inputs[name]):
            raise ValueError(f"Stale {name} quality provenance; rerun quality analysis")
    for identifier, row in inventory.items():
        if any(row[field] != quality[identifier][field] for field in MANIFEST_FIELDS if field not in {"readable", "phash", "quality_flags"}):
            raise ValueError(f"Quality provenance disagrees with inventory for {identifier}")
    duplicates = read_csv(inputs["duplicates"], ["image_id", "duplicate_group_id", "sha256", "phash"])
    unique_rows(duplicates, ("image_id",), "duplicate memberships")
    for row in duplicates:
        if not row["duplicate_group_id"] or row["image_id"] not in quality or any(row[field] != quality[row["image_id"]][field] for field in ("sha256", "phash")):
            raise ValueError("Duplicate membership differs from quality evidence")
    output_dir.mkdir(parents=True, exist_ok=True)
    
    print(f"Building review packet under {output_dir}")
    
    leaf_map = load_leaf_mapping(root)
    build_mapping_review(root, args.mappings, output_dir / "mapping_review.csv")
    build_quality_decisions(root, args.inventory, args.quality, args.duplicates, output_dir / "quality_decisions.csv")
    build_groups(root, args.inventory, output_dir / "groups.csv", leaf_map)
    build_license_review(root, output_dir / "source_license_review.csv")
    input_hashes = compute_hashes(root, {
        "registry": Path("data/manifests/dataset_registry.csv"),
        "mappings": output_dir / "mapping_review.csv",
        "quality": args.quality,
        "decisions": output_dir / "quality_decisions.csv",
    })
    build_approvals_proposed(root, output_dir / "approvals_proposed.json", input_hashes)
    build_review_summary(root, args.inventory, args.quality, args.duplicates, output_dir / "review_summary.json")
    build_handoff(root, output_dir / "HANDOFF.md")
    
    print(f"Review packet complete: {output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

