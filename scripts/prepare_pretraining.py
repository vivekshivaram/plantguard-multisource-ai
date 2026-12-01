"""Audit real candidate data and validate model setup without training or evaluation."""

import argparse
import json
import os
import platform
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from PIL import Image

from plant_health.common import filesystem_root, output_path, read_csv, relative, resolve, sha256, write_csv, write_json
from plant_health.preprocessing import _read_image
from prepare_data_handoff import prepare


def verify_original(task):
    root, row = task
    path = resolve(root, row["original_path"])
    if row["source"] not in {"plantvillage", "plantdoc"} or not path.is_relative_to(root / "data/raw" / row["source"]):
        raise ValueError("Development candidate resolves outside its public source")
    with _read_image(path, row["sha256"]) as image:
        if image.width < 1 or image.height < 1:
            raise ValueError("Invalid image dimensions")
    return row["image_id"]


def preflight(args) -> None:
    root = filesystem_root(args.root)
    candidate = output_path(root, args.candidate_dir)
    candidate_report = candidate / "handoff_report.json"
    handoff = json.loads(candidate_report.read_text(encoding="utf-8"))
    prepare(root, candidate, handoff["configuration"]["seed"])
    config_path = output_path(root, args.config)
    config = json.loads(config_path.read_text(encoding="utf-8"))
    if config["image_size"] != 224 or config["seed"] != handoff["configuration"]["seed"] or config["workers"] < 0 or config["batch_size"] < 1:
        raise ValueError("Configuration does not match supported image size, candidate seed, or loader settings")
    destination = output_path(root, args.output_dir)
    if destination == candidate or candidate.is_relative_to(destination) or destination.is_relative_to(candidate):
        raise ValueError("Pre-training outputs must be separate from candidate inputs")
    bindings = dict(candidate_report=sha256(candidate_report), configuration=sha256(config_path),
                    training_implementation=sha256(root / "src/plant_health/training.py"),
                    preprocessing_implementation=sha256(root / "src/plant_health/preprocessing.py"),
                    preflight_implementation=sha256(Path(__file__)))
    marker = destination / "pretraining_report.json"
    if marker.exists():
        previous = json.loads(marker.read_text(encoding="utf-8"))
        if previous["input_sha256"] != bindings:
            raise ValueError("Pre-training inputs changed; use a new versioned output directory")
        for name, checksum in previous["output_sha256"].items():
            path = output_path(root, destination / name)
            if not path.is_relative_to(destination) or sha256(path) != checksum:
                raise ValueError("Pre-training artifact was edited; preserve it and use a new destination")
        print("Verified unchanged pre-training preparation; no training was performed.")
        return
    if destination.exists() and any(destination.iterdir()):
        raise ValueError("Refusing nonempty or partially generated pre-training destination")
    partitions = {name: read_csv(candidate / f"{name}_candidates.csv") for name in ("train", "validation", "test_public")}
    classes = sorted({row["standard_label"] for row in partitions["train"]})
    if classes != handoff["proposed_classes"] or len(classes) < 2:
        raise ValueError("Training class coverage differs from candidate report")
    all_rows = [row for rows in partitions.values() for row in rows]
    identifiers = [row["image_id"] for row in all_rows]
    if len(identifiers) != len(set(identifiers)) or len(identifiers) != handoff["selected_images"]:
        raise ValueError("Candidate image identity overlap or missing rows")
    seen_components = {}
    for split_name, rows in partitions.items():
        for row in rows:
            if row["project_split"] != split_name or row["standard_label"] not in classes:
                raise ValueError("Candidate class or partition mismatch")
            if row["source_split"].lower() in {"test", "testing"} and split_name != "test_public":
                raise ValueError("Original test image entered development")
            if row["source_split"].lower() in {"train", "training"} and split_name == "test_public":
                raise ValueError("Original development image entered public test")
            component = row["component_id"]
            if not component or seen_components.setdefault(component, split_name) != split_name:
                raise ValueError("Connected image component crosses candidate partitions")
    workers = min(args.workers, os.cpu_count() or 1, len(all_rows), 61)
    if workers < 1:
        raise ValueError("--workers must be positive")
    print(f"Verifying {len(all_rows):,} actual originals using {workers} processes...")
    with ProcessPoolExecutor(max_workers=workers) as pool:
        verified = list(pool.map(verify_original, ((root, row) for row in all_rows), chunksize=16))
    import torch
    import torchvision
    from plant_health.training import MODEL_WEIGHTS, build_model, class_weights
    torch.manual_seed(config["seed"])
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model_checks = {}
    for name in MODEL_WEIGHTS:
        model = build_model(name, len(classes), pretrained=False).to(device).eval()
        with torch.inference_mode():
            logits = model(torch.zeros((2, 3, 224, 224), device=device))
        if tuple(logits.shape) != (2, len(classes)) or not torch.isfinite(logits).all():
            raise ValueError(f"Invalid classifier output: {name}")
        model_checks[name] = dict(output_shape=list(logits.shape), finite=True, device=str(device),
                                 initialization="random; no pretrained weights downloaded", parameters=sum(parameter.numel() for parameter in model.parameters()))
        del model, logits
    statistics = Counter((row["source"], row["standard_label"], split_name) for split_name, rows in partitions.items() for row in rows)
    statistics_rows = [dict(source=source, standard_label=label, project_split=split_name, count=count)
                       for (source, label, split_name), count in sorted(statistics.items())]
    experiments = []
    for experiment in config["experiments"]:
        rows = [row for row in partitions["train"] if row["source"] in experiment["sources"]]
        source_counts = Counter((row["source"], row["standard_label"]) for row in rows)
        missing_support = []
        if len(experiment["sources"]) > 1:
            minimum = config["minimum_source_training_images_per_class_for_combined_comparison"]
            missing_support = [f"{source}:{label}={source_counts[(source, label)]}<{minimum}" for source in experiment["sources"] for label in classes if source_counts[(source, label)] < minimum]
        support = Counter(row["standard_label"] for row in rows)
        if any(support[label] == 0 for label in classes):
            raise ValueError("An experiment lacks training support for its output class order")
        experiments.append(dict(**experiment, candidate_training_images=len(rows), training_counts=dict(support),
                                proposed_class_weights=class_weights(rows, classes).tolist(),
                                weight_url=MODEL_WEIGHTS[experiment["model"]].url,
                                data_support_status="insufficient_for_source_comparison" if missing_support else "baseline_candidate_supported",
                                source_coverage_gaps=missing_support, training_authorized=False))
    artifacts = []
    class_path = destination / "class_order.json"
    write_json(root, class_path, dict(status="candidate_pending_G2_G4", classes=classes, class_to_index={label: index for index, label in enumerate(classes)}))
    artifacts.append(class_path)
    experiment_path = destination / "experiments_proposed.json"
    write_json(root, experiment_path, dict(status="proposed_pending_G4_G5", configuration=config, experiments=experiments))
    artifacts.append(experiment_path)
    statistics_path = destination / "source_class_counts.csv"
    write_csv(root, statistics_path, ["source", "standard_label", "project_split", "count"], statistics_rows)
    artifacts.append(statistics_path)
    report = dict(input_sha256=bindings, output_sha256={path.name: sha256(path) for path in artifacts},
                  candidate_directory=relative(root, candidate), verified_original_images=len(verified),
                  candidate_split_counts={name: len(rows) for name, rows in partitions.items()},
                  component_crossings=0, public_source_boundary_violations=0, classes=classes,
                  model_forward_checks=model_checks, versions=dict(python=platform.python_version(), torch=torch.__version__, torchvision=torchvision.__version__, pillow=Image.__version__),
                  gpu_name=torch.cuda.get_device_name(0) if device.type == "cuda" else None,
                  training_executed=False, model_evaluation_executed=False, pretrained_weights_downloaded=False,
                  production_preprocessing_executed=False,
                  blockers=["Named human G1-G3 sign-off is not available", "Official approved split execution and G4 handoff acceptance remain pending", "G5 training configuration approval and an actual training loop remain pending", "E2-E4 lack adequate PlantDoc training support under the conservative grouping policy"],
                  external_holdout="Not loaded or used by the preflight; separate release remains pending")
    write_json(root, marker, report)
    print(f"Prepared {len(experiments)} experiment proposals and {len(classes)}-class loaders; verified {len(verified):,} original images and both architectures on {device}. No training, data evaluation, or pretrained download performed.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--candidate-dir", type=Path, default=Path("data/manifests/handoff_candidate"))
    parser.add_argument("--config", type=Path, default=Path("configs/pretraining.json"))
    parser.add_argument("--output-dir", type=Path, default=Path("reports/pretraining"))
    parser.add_argument("--workers", type=int, default=18)
    args = parser.parse_args(argv)
    preflight(args)


if __name__ == "__main__":
    main()