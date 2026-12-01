"""Activate a reviewed candidate only with explicit named human G1-G3 sign-off."""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

from plant_health.common import MANIFEST_FIELDS, filesystem_root, output_path, read_csv, relative, sha256, write_csv, write_json
from plant_health.registry import REGISTRY_FIELDS
from plant_health.splitting import split
from plant_health.templates import DECISION_FIELDS, GROUP_FIELDS, MAPPING_FIELDS


def finalize(args) -> None:
    root = filesystem_root(args.root)
    candidate = output_path(root, args.candidate_dir)
    report_path = candidate / "handoff_report.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    for name, checksum in report["output_sha256"].items():
        path = output_path(root, candidate / name)
        if not path.is_relative_to(candidate) or sha256(path) != checksum:
            raise ValueError(f"Candidate artifact changed: {name}; renew the candidate review")
    bindings = {
        "registry": "data/manifests/dataset_registry.csv", "inventory": "data/manifests/image_inventory.csv",
        "quality": "data/manifests/quality_report.csv", "duplicates": "data/manifests/duplicate_groups.csv",
        "mappings": "data/manifests/review/mapping_review.csv", "groups": "data/manifests/review/groups.csv",
        "decisions": "data/manifests/review/quality_decisions.csv", "resolution": "data/manifests/resolution/resolution_report.json",
        "resolved_decisions": "data/manifests/resolution/quality_decisions_resolved.csv",
        "quality_metadata": "data/manifests/quality_report.meta.json",
    }
    for name, checksum in report["input_sha256"].items():
        if name not in bindings or sha256(root / bindings[name]) != checksum:
            raise ValueError(f"Candidate input changed: {name}")
    if report["allocation_error"] or not report["selected_images"]:
        raise ValueError("Candidate allocation is not feasible")
    print(f"Candidate: {report['selected_images']:,} images, {len(report['proposed_classes'])} classes; {report['plantdoc_development_images']} PlantDoc training images.")
    if not args.execute:
        print("Readiness only: no files changed. Named human G1-G3 sign-off and explicit policy acceptance are required for --execute. G4 remains a separate handoff acceptance.")
        return
    if not args.reviewer or args.reviewer.strip().lower() in {"pending", "automated", "copilot", "github copilot"} or args.reviewer.lower().startswith("automated:"):
        raise ValueError("--execute requires an actual human --reviewer name; do not infer or fabricate sign-off")
    if not all((args.noncommercial_use, args.accept_license_uncertainties, args.accept_source_labels, args.accept_conservative_policy)):
        raise ValueError("--execute requires --noncommercial-use --accept-license-uncertainties --accept-source-labels --accept-conservative-policy")
    destination = output_path(root, args.output_dir)
    if destination == candidate or destination.is_relative_to(candidate) or candidate.is_relative_to(destination):
        raise ValueError("Release and candidate directories must be disjoint")
    if destination.exists() and any(destination.iterdir()):
        raise ValueError("Release destination must be empty; retain existing reviewed releases")
    reviewer = args.reviewer.strip()
    reviewed_at = datetime.now(timezone.utc).isoformat()
    kept = {}
    for split_name in ("train", "validation", "test_public"):
        for row in read_csv(candidate / f"{split_name}_candidates.csv", MANIFEST_FIELDS):
            if row["image_id"] in kept:
                raise ValueError("Candidate image appears in multiple partitions")
            kept[row["image_id"]] = row
    registry = read_csv(candidate / "registry_snapshot.csv", REGISTRY_FIELDS)
    for row in registry:
        row.update(approval_status="approved", approved_by=reviewer, approved_at=reviewed_at)
    mappings = read_csv(candidate / "mappings_proposed.csv", MAPPING_FIELDS)
    for row in mappings:
        approved = row["standard_label"] in report["proposed_classes"]
        row.update(label_status="approved" if approved else "excluded", reviewed_by=reviewer)
        row["notes"] += "; Human accepted inherited source-label scope and conservative candidate exclusions; no independent diagnosis certification"
    decisions = read_csv(candidate / "quality_decisions_proposed.csv", DECISION_FIELDS)
    for row in decisions:
        row["reviewed_by"] = reviewer
        if (row["decision"] == "keep") != (row["image_id"] in kept):
            raise ValueError("Candidate selection disagrees with proposed disposition")
    groups = read_csv(candidate / "groups_proposed.csv", GROUP_FIELDS)
    for row in groups:
        if row["image_id"] in kept:
            if row["group_status"] != "grouped" or not row["plant_group_id"] or not row["evidence"]:
                raise ValueError("Retained candidate lacks conservative grouping evidence")
            row["reviewed_by"] = reviewer
    targets = {}
    for name, fields, rows in (("registry", REGISTRY_FIELDS, registry), ("mappings", MAPPING_FIELDS, mappings),
                               ("decisions", DECISION_FIELDS, decisions), ("groups", GROUP_FIELDS, groups)):
        path = destination / f"{name}.csv"
        write_csv(root, path, fields, rows)
        targets[name] = path
    quality = root / bindings["quality"]
    evidence_path = destination / "signoff.json"
    write_json(root, evidence_path, dict(reviewed_by=reviewer, reviewed_at=reviewed_at,
               candidate_report_sha256=sha256(report_path), candidate_report=relative(root, report_path),
               statements=dict(noncommercial_use=True, license_uncertainties_accepted=True,
                               inherited_source_labels_accepted=True, conservative_exclusions_and_groups_accepted=True),
               limitations=report["limitations"], external_evaluation="Separate license/label/G6 release still pending"))
    approvals = {}
    for gate, names in {"G1": ("registry",), "G2": ("mappings",), "G3": ("quality", "decisions")}.items():
        approvals[gate] = dict(status="approved", reviewed_by=reviewer, reviewed_at=reviewed_at,
                               evidence=relative(root, evidence_path),
                               input_sha256={name: sha256(quality if name == "quality" else targets[name]) for name in names})
    approval_path = destination / "approvals.json"
    write_json(root, approval_path, approvals)
    split(SimpleNamespace(root=root, **targets, approvals=approval_path, inventory=root / bindings["inventory"],
                          quality=quality, duplicates=root / bindings["duplicates"], quality_metadata=root / bindings["quality_metadata"],
                          smartphone_metadata=None, output_dir=destination / "splits", seed=report["configuration"]["seed"],
                          train_fraction=0.7, validation_fraction=0.15, test_fraction=0.15))
    split_report = destination / "splits/split_report.json"
    write_json(root, destination / "g4_acceptance.json", dict(status="pending", engineer1_reviewed_by="", engineer2_accepted_by="",
               reviewed_at="", evidence="", split_report_sha256=sha256(split_report)))
    print("Named G1-G3 sign-off and official split recorded. G4 requires Engineer 1 integrity review and Engineer 2 acceptance before production preprocessing/training.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--candidate-dir", type=Path, default=Path("data/manifests/handoff_candidate"))
    parser.add_argument("--output-dir", type=Path, default=Path("data/manifests/release_v1"))
    parser.add_argument("--execute", action="store_true", help="Record only an actual human sign-off, then run official split validation")
    parser.add_argument("--reviewer")
    parser.add_argument("--noncommercial-use", action="store_true")
    parser.add_argument("--accept-license-uncertainties", action="store_true")
    parser.add_argument("--accept-source-labels", action="store_true")
    parser.add_argument("--accept-conservative-policy", action="store_true")
    args = parser.parse_args(argv)
    finalize(args)


if __name__ == "__main__":
    main()