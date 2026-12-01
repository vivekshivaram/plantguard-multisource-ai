"""Command-line entry point for plant image data preparation."""

import argparse
import importlib
import sys
from pathlib import Path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m plant_health", description="Prepare approved plant image datasets without changing raw images.")
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="Project root (default: current directory)")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init", help="Create directories and unapproved review templates; preserve existing files")
    import_acq = commands.add_parser("import-acquisitions", help="Import completed official acquisitions into the registry (pending approval)")
    import_acq.add_argument("--registry", type=Path, default=Path("data/manifests/dataset_registry.csv"))
    registration = commands.add_parser("register", help="Register locally acquired approved-source data; no downloads")
    registration.add_argument("--source", required=True, choices=("plantvillage", "plantdoc", "smartphone"))
    registration.add_argument("--source-url", required=True, help="Official URL listed in configs/official_sources.json; team://collection for smartphone")
    registration.add_argument("--raw-dir", type=Path, required=True, help="Existing directory below data/raw")
    registration.add_argument("--license", required=True, help="Human-verified license or team permission terms; never inferred")
    registration.add_argument("--readme", type=Path, required=True, help="Local nonempty source README or collection description")
    registration.add_argument("--license-evidence", type=Path, required=True, help="Local nonempty license or permission evidence")
    registration.add_argument("--approval-status", required=True, choices=("approved", "pending", "rejected"))
    registration.add_argument("--approved-by", required=True, help="Human making this status decision")
    registration.add_argument("--approved-at", required=True, help="Human-supplied decision date/time")
    registration.add_argument("--archive", type=Path, help="Existing downloaded archive to hash")
    registration.add_argument("--download-log", type=Path, help="Existing acquisition log evidence")
    registration.add_argument("--downloaded-at", help="Actual acquisition date/time; required with archive")
    registration.add_argument("--registry", type=Path, default=Path("data/manifests/dataset_registry.csv"))
    inventory = commands.add_parser("inventory", help="Read images and write inventory and source/class counts")
    inventory.add_argument("--registry", type=Path, default=Path("data/manifests/dataset_registry.csv"))
    inventory.add_argument("--output", type=Path, default=Path("data/manifests/image_inventory.csv"))
    inventory.add_argument("--counts", type=Path, default=Path("data/manifests/class_counts.csv"))
    inventory.add_argument("--review-only", action="store_true", help="Inspect pending sources; default requires approved only")
    proposals = commands.add_parser("propose-labels", help="Propose public label names; all remain review status")
    proposals.add_argument("--inventory", type=Path, default=Path("data/manifests/image_inventory.csv"))
    proposals.add_argument("--output", type=Path, default=Path("data/manifests/label_mapping_proposed.csv"))
    proposals.add_argument("--unmatched", type=Path, default=Path("data/manifests/unmatched_labels.csv"))
    quality = commands.add_parser("quality", help="Flag quality issues and compute duplicate connected components")
    quality.add_argument("--inventory", type=Path, default=Path("data/manifests/image_inventory.csv"))
    quality.add_argument("--output", type=Path, default=Path("data/manifests/quality_report.csv"))
    quality.add_argument("--duplicates", type=Path, default=Path("data/manifests/duplicate_groups.csv"))
    quality.add_argument("--phash-distance", type=int, default=6, help="64-bit Hamming threshold, 0-16; flags only")
    quality.add_argument("--workers", type=int, default=18, help="Image worker processes (default 18, capped at available CPUs); use 1 for serial")
    split = commands.add_parser("split", help="Require G1/G2/G3 and allocate reviewed connected groups")
    for name, default in {
        "registry": "data/manifests/dataset_registry.csv", "inventory": "data/manifests/image_inventory.csv",
        "mappings": "data/templates/approved_mappings.csv", "quality": "data/manifests/quality_report.csv",
        "duplicates": "data/manifests/duplicate_groups.csv", "groups": "data/templates/groups.csv",
        "decisions": "data/templates/quality_decisions.csv", "approvals": "configs/approvals.json",
    }.items():
        split.add_argument(f"--{name}", type=Path, default=Path(default))
    split.add_argument("--quality-metadata", type=Path, help="Defaults to quality report with .meta.json suffix")
    split.add_argument("--smartphone-metadata", type=Path, help="Required when keeping smartphone images")
    split.add_argument("--output-dir", type=Path, default=Path("data/manifests/splits"))
    split.add_argument("--seed", type=int, default=42)
    split.add_argument("--train-fraction", type=float, default=0.7)
    split.add_argument("--validation-fraction", type=float, default=0.15)
    split.add_argument("--test-fraction", type=float, default=0.15)
    preprocess = commands.add_parser("preprocess", help="Dispatch an approved split manifest to sibling preprocessing.run")
    preprocess.add_argument("--manifest", type=Path, required=True)
    preprocess.add_argument("--output-dir", type=Path, required=True)
    preprocess.add_argument("--output-manifest", type=Path, required=True)
    preprocess.add_argument("--size", type=int, default=224)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        module = importlib.import_module(".commands", package="plant_health")
        module.run(args)
    except (ValueError, OSError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())