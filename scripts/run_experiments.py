"""Step 3: train E1-E4 (final models) and run 3-fold group cross-validation.

Usage (from the repository root)::

    python scripts/run_experiments.py --final          # 4 final models -> models/E#/best.pt
    python scripts/run_experiments.py --cv             # 4 x 3 CV runs -> results/cv/
    python scripts/run_experiments.py --select         # apply the pre-registered selection rule
    python scripts/run_experiments.py --final --only E1 --smoke   # quick pipeline check

Checkpoints go to ``models/`` (ignored by Git); histories, CV metrics and the
experiment registry are small CSV/JSON files under ``results/`` (committed).
"""

import argparse
import csv
import json
import platform
import sys
import time
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import numpy as np  # noqa: E402
import torch  # noqa: E402

from plant_health import metrics, modeling, subset_split  # noqa: E402
from plant_health.common import sha256  # noqa: E402

CONFIG = json.loads((ROOT / "configs/final_experiments.json").read_text(encoding="utf-8"))
CLASSES = CONFIG["classes"]
CACHE = ROOT / "data/processed/subset_224"
RESULTS = ROOT / "results"


def write_rows(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def merge_rows(path: Path, new_rows: list[dict], replaced: set[str]) -> list[dict]:
    """Keep existing rows for experiments not being re-run, so ``--only`` never drops other results."""
    kept = []
    if path.exists():
        with path.open(encoding="utf-8") as stream:
            kept = [row for row in csv.DictReader(stream) if row["experiment"] not in replaced]
    return sorted(kept + new_rows, key=lambda row: row["experiment"])


def train_config(experiment: dict, smoke: bool, cv: bool = False) -> modeling.TrainConfig:
    settings = CONFIG["training"]
    return modeling.TrainConfig(
        model=experiment["model"], augment=experiment["augment"], seed=CONFIG["seed"],
        batch_size=settings["batch_size"], head_epochs=1 if smoke else settings["head_epochs"],
        finetune_epochs=1 if smoke else (5 if cv else settings["finetune_epochs"]),
        head_lr=settings["head_lr"], finetune_lr=settings["finetune_lr"],
        weight_decay=settings["weight_decay"], early_stopping=not cv)


def ensure_cache(rows: list[dict]) -> modeling.ImageCache:
    if not (CACHE / "index.json").exists():
        modeling.build_cache(ROOT, rows, CACHE.name)
    cache = modeling.ImageCache(CACHE)
    missing = [row["image_id"] for row in rows if row["image_id"] not in cache.index]
    if missing:
        raise SystemExit(f"Image cache is stale ({len(missing)} missing); delete {CACHE} and rerun")
    return cache


def per_source_summary(rows: list[dict], predicted: np.ndarray) -> dict:
    labels = np.array([CLASSES.index(row["standard_label"]) for row in rows])
    sources = np.array([row["source"] for row in rows])
    result = {"all": metrics.summarize(labels, predicted, len(CLASSES))}
    for source in ("plantvillage", "plantdoc"):
        mask = sources == source
        if mask.any():
            result[source] = metrics.summarize(labels[mask], predicted[mask], len(CLASSES))
    return result


def run_final(rows, cache, experiments, smoke):
    registry = []
    for experiment in experiments:
        sources = set(experiment["sources"])
        train = [r for r in rows if r["project_split"] == "train" and r["source"] in sources]
        validation = [r for r in rows if r["project_split"] == "validation" and r["source"] in sources]
        config = train_config(experiment, smoke)
        print(f"== {experiment['id']}: {len(train)} train / {len(validation)} validation", flush=True)
        started = time.time()
        model, history = modeling.fit(cache, train, validation, CLASSES, config)
        elapsed = time.time() - started
        suffix = "_smoke" if smoke else ""
        checkpoint = ROOT / f"models/{experiment['id']}{suffix}/best.pt"
        best = max(history, key=lambda item: item["val_macro_f1"])
        modeling.save_checkpoint(checkpoint, model, CLASSES, config,
                                 {"experiment": experiment, "best_epoch": best["epoch"]})
        write_rows(RESULTS / f"training/{experiment['id']}{suffix}_history.csv", history)
        registry.append({
            "experiment": experiment["id"], "model": experiment["model"],
            "sources": "+".join(experiment["sources"]), "augment": experiment["augment"],
            "train_images": len(train), "validation_images": len(validation),
            "epochs_run": len(history), "best_epoch": best["epoch"],
            "best_val_macro_f1": round(best["val_macro_f1"], 4),
            "best_val_accuracy": round(best["val_accuracy"], 4),
            "train_minutes": round(elapsed / 60, 1),
            "parameters": sum(p.numel() for p in model.parameters()),
            "checkpoint": checkpoint.relative_to(ROOT).as_posix(),
            "checkpoint_sha256": sha256(checkpoint), "seed": config.seed,
            "splits_sha256": sha256(ROOT / subset_split.SPLITS),
            "device": str(modeling.device()), "torch": torch.__version__,
            "python": platform.python_version(), "config": json.dumps(asdict(config)),
        })
        path = RESULTS / f"training/experiment_registry{suffix}.csv"
        write_rows(path, merge_rows(path, registry, {e["id"] for e in experiments}))


def run_cv(rows, cache, experiments, smoke):
    development = [r for r in rows if r["project_split"] in ("train", "validation")]
    summary_rows, path = [], RESULTS / f"cv/cv_metrics{'_smoke' if smoke else ''}.csv"
    replaced = {e["id"] for e in experiments}
    for experiment in experiments:
        sources = set(experiment["sources"])
        for fold in range(CONFIG["cross_validation"]["folds"]):
            train = [r for r in development if r["cv_fold"] != str(fold) and r["source"] in sources]
            held_out = [r for r in development if r["cv_fold"] == str(fold)]  # both sources
            print(f"== CV {experiment['id']} fold {fold}: {len(train)} train / {len(held_out)} held-out", flush=True)
            config = train_config(experiment, smoke, cv=True)
            model, _ = modeling.fit(cache, train, held_out, CLASSES, config)
            data = modeling.loader(modeling.CachedImages(cache, held_out, CLASSES), config, shuffle=False)
            predicted = modeling.predict_probabilities(model, data, modeling.device()).argmax(axis=1)
            for scope, values in per_source_summary(held_out, predicted).items():
                summary_rows.append({"experiment": experiment["id"], "fold": fold, "scope": scope,
                                     **{k: round(v, 4) if isinstance(v, float) else v for k, v in values.items()}})
            write_rows(path, merge_rows(path, summary_rows, replaced))


def select(force: bool = False):
    target = RESULTS / "selection.json"
    if target.exists() and not force:
        raise SystemExit(f"{target.relative_to(ROOT)} already exists (the model is frozen); pass --force to re-select.")
    with (RESULTS / "cv/cv_metrics.csv").open(encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    folds = CONFIG["cross_validation"]["folds"]
    for experiment in CONFIG["experiments"]:
        found = {r["fold"] for r in rows if r["experiment"] == experiment["id"] and r["scope"] == "all"}
        if len(found) != folds:
            raise SystemExit(f"CV results incomplete for {experiment['id']}: {len(found)}/{folds} folds")
    table = {}
    for experiment in CONFIG["experiments"]:
        def mean(scope, key="macro_f1"):
            values = [float(r[key]) for r in rows if r["experiment"] == experiment["id"] and r["scope"] == scope]
            return (float(np.mean(values)), float(np.std(values))) if values else (float("nan"), float("nan"))
        table[experiment["id"]] = {"all": mean("all"), "plantdoc": mean("plantdoc"),
                                   "plantvillage": mean("plantvillage")}
    top = max(table, key=lambda e: table[e]["all"][0])
    # Tie rule (configs/final_experiments.json): among experiments within 0.005
    # of the top CV macro F1, prefer the highest PlantDoc macro F1.
    tied = [e for e in table if table[top]["all"][0] - table[e]["all"][0] <= 0.005]
    best = max(tied, key=lambda e: table[e]["plantdoc"][0])
    checkpoint = ROOT / f"models/{best}/best.pt"
    record = {"rule": CONFIG["selection_rule"], "cv_macro_f1_mean_std": table, "selected": best,
              "checkpoint": checkpoint.relative_to(ROOT).as_posix(), "checkpoint_sha256": sha256(checkpoint),
              "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
              "note": "Frozen before public-test and PlantWild evaluation; neither may change this choice."}
    target.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(record, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--final", action="store_true")
    parser.add_argument("--cv", action="store_true")
    parser.add_argument("--select", action="store_true")
    parser.add_argument("--only", nargs="*", help="Experiment IDs to run (default: all)")
    parser.add_argument("--smoke", action="store_true", help="1+1 epochs on a small sample to test the pipeline")
    parser.add_argument("--force", action="store_true", help="allow --select to replace an existing selection.json")
    args = parser.parse_args()
    rows = [r for r in subset_split.load_splits(ROOT) if r["project_split"] != "excluded"]
    experiments = [e for e in CONFIG["experiments"] if not args.only or e["id"] in args.only]
    if args.smoke:  # small, stratified-enough sample for a quick end-to-end check
        rows = rows[::12]
    if args.final or args.cv:
        cache = ensure_cache([r for r in subset_split.load_splits(ROOT) if r["project_split"] != "excluded"])
        if args.final:
            run_final(rows, cache, experiments, args.smoke)
        if args.cv:
            run_cv(rows, cache, experiments, args.smoke)
    if args.select:
        select(args.force)


if __name__ == "__main__":
    main()
