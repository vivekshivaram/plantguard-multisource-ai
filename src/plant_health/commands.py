"""CLI dispatch with lazy image-processing imports."""

import argparse
from contextlib import chdir
from pathlib import Path

from .common import filesystem_root, output_path, resolve


def validate_outputs(root: Path, outputs: list[Path], inputs: list[Path]) -> None:
    paths = [output_path(root, path) for path in outputs]
    if len(set(paths)) != len(paths):
        raise ValueError("Output paths must be distinct.")
    if set(paths) & {path.resolve() for path in inputs}:
        raise ValueError("Outputs cannot overwrite input files. Choose a separate output path.")


def run(args: argparse.Namespace) -> None:
    args.root = filesystem_root(args.root)
    root = args.root
    for name, value in vars(args).items():
        if isinstance(value, Path) and name != "root":
            setattr(args, name, resolve(root, value))
    if args.command == "init":
        from .templates import initialize
        initialize(root)
    elif args.command == "import-acquisitions":
        from .acquisition import import_acquisitions
        validate_outputs(root, [args.registry, args.registry.parent / "checksums.sha256", args.registry.parent / "download_log.txt"], [])
        import_acquisitions(root, args.registry)
    elif args.command == "register":
        from .registry import register
        inputs = [args.readme, args.license_evidence] + [path for path in (args.archive, args.download_log) if path]
        validate_outputs(root, [args.registry, args.registry.parent / "checksums.sha256", args.registry.parent / "download_log.txt"], inputs)
        register(args)
    elif args.command == "inventory":
        from .inventory import inventory
        validate_outputs(root, [args.output, args.counts], [args.registry])
        inventory(root, args.registry, args.output, args.counts, review_only=args.review_only)
    elif args.command == "propose-labels":
        from .labels import propose
        validate_outputs(root, [args.output, args.unmatched], [args.inventory])
        propose(root, args.inventory, args.output, args.unmatched)
    elif args.command == "quality":
        from .quality import quality
        validate_outputs(root, [args.output, args.duplicates, args.output.with_suffix(".meta.json")], [args.inventory])
        quality(root, args.inventory, args.output, args.duplicates, args.phash_distance, workers=args.workers)
    elif args.command == "split":
        from .splitting import split
        inputs = [getattr(args, name) for name in ("registry", "inventory", "mappings", "quality", "duplicates", "groups", "decisions", "approvals")]
        inputs.extend(path for path in (args.smartphone_metadata, args.quality_metadata or args.quality.with_suffix(".meta.json")) if path)
        outputs = [args.output_dir / name for name in ("train.csv", "validation.csv", "test_public.csv", "test_smartphone.csv", "split_report.json")]
        validate_outputs(root, outputs, inputs)
        split(args)
    elif args.command == "preprocess":
        if args.size <= 0:
            raise ValueError("--size must be a positive integer.")
        validate_outputs(root, [args.output_manifest], [args.manifest])
        output_path(root, args.output_dir)
        try:
            from .preprocessing import run as preprocess
        except ModuleNotFoundError as error:
            if error.name != "plant_health.preprocessing":
                raise
            raise ValueError("The sibling plant_health.preprocessing module is not available yet.") from error
        with chdir(root):
            preprocess(manifest=args.manifest, output_dir=args.output_dir,
                       output_manifest=args.output_manifest, size=args.size)