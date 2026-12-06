"""Step 4: evaluate frozen models on the public test set and the PlantWild set.

Usage (from the repository root)::

    python scripts/evaluate_models.py --public     # E1-E4 on test_public (PlantVillage + PlantDoc)
    python scripts/evaluate_models.py --external   # one-time E5 on PlantWild (requires gate 3)
    python scripts/evaluate_models.py --gradcam    # Grad-CAM gallery for the selected model
    python scripts/evaluate_models.py --summary    # comparison tables and figures
    python scripts/evaluate_models.py --bootstrap  # 95% bootstrap CIs and paired differences vs the selected model

The external run requires ``results/selection.json`` (model frozen by the
pre-registered CV rule) and a passing ``docs/gate_reviews/gate3_external_release.md``.
It writes a run record and refuses to run twice. Quarantined PlantWild images
(possible copies of public images) are excluded. The selected model is the
primary E5 result; E1-E4 are also scored on the same images, after the freeze,
as a descriptive comparison that cannot influence model choice.
"""

import argparse
import csv
import json
import sys
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import numpy as np  # noqa: E402
import torch  # noqa: E402

from plant_health import figures, metrics, modeling, subset_split  # noqa: E402
from plant_health.common import read_csv, sha256  # noqa: E402
from plant_health.figures import SHORT  # noqa: E402

CONFIG = json.loads((ROOT / "configs/final_experiments.json").read_text(encoding="utf-8"))
CLASSES = CONFIG["classes"]
EXPERIMENTS = [experiment["id"] for experiment in CONFIG["experiments"]]
RESULTS = ROOT / "results"
EVALUATION = RESULTS / "evaluation"
FIGURES = RESULTS / "figures"
PLANTWILD_ZIP = ROOT / "data/website_evaluation/plantwild_v2_sample.zip"
PLANTWILD_MANIFEST = ROOT / "data/manifests/external/test_external_candidates.csv"


def write_rows(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def round_values(values: dict) -> dict:
    return {key: round(value, 4) if isinstance(value, float) else value for key, value in values.items()}


def predict(experiment: str, rows: list[dict], cache: modeling.ImageCache) -> np.ndarray:
    model, _ = modeling.load_checkpoint(ROOT / f"models/{experiment}/best.pt")
    model = model.to(modeling.device())
    config = modeling.TrainConfig(workers=2)
    data = modeling.loader(modeling.CachedImages(cache, rows, CLASSES), config, shuffle=False)
    return modeling.predict_probabilities(model, data, modeling.device())


def score(experiment: str, dataset: str, rows: list[dict], probabilities: np.ndarray) -> list[dict]:
    """Save predictions + per-class metrics; return summary rows per scope."""
    predicted = probabilities.argmax(axis=1)
    labels = np.array([CLASSES.index(row["standard_label"]) for row in rows])
    folder = EVALUATION / dataset / experiment
    write_rows(folder / "predictions.csv", [
        {"image_id": row["image_id"], "source": row["source"], "true_label": row["standard_label"],
         "predicted_label": CLASSES[p], "confidence": round(float(prob.max()), 5),
         **{f"p_{name}": round(float(value), 5) for name, value in zip(CLASSES, prob)}}
        for row, p, prob in zip(rows, predicted, probabilities)])
    summaries = []
    sources = np.array([row["source"] for row in rows])
    scopes = {"all": np.ones(len(rows), bool)}
    scopes.update({source: sources == source for source in sorted(set(sources))} if len(set(sources)) > 1 else {})
    for scope, mask in scopes.items():
        write_rows(folder / f"per_class_{scope}.csv", [round_values(r) for r in
                   metrics.per_class_rows(labels[mask], predicted[mask], CLASSES)])
        matrix = metrics.confusion_matrix(labels[mask], predicted[mask], len(CLASSES))
        np.savetxt(folder / f"confusion_{scope}.csv", matrix, fmt="%d", delimiter=",")
        summaries.append({"dataset": dataset, "experiment": experiment, "scope": scope,
                          **round_values(metrics.summarize(labels[mask], predicted[mask], len(CLASSES)))})
    confusions = metrics.top_confusions(labels, predicted, CLASSES)
    if confusions:
        write_rows(folder / "top_confusions.csv", confusions)
    return summaries


def public() -> None:
    rows = [r for r in subset_split.load_splits(ROOT) if r["project_split"] == "test_public"]
    cache = modeling.ImageCache(ROOT / "data/processed/subset_224")
    summaries = []
    for experiment in EXPERIMENTS:
        probabilities = predict(experiment, rows, cache)
        summaries += score(experiment, "public_test", rows, probabilities)
        print(experiment, [s for s in summaries if s["experiment"] == experiment and s["scope"] == "all"][0])
    write_rows(EVALUATION / "public_test_metrics.csv", summaries)


def plantwild_rows() -> list[dict]:
    """Extract the committed PlantWild sample (never overwriting) and filter it."""
    with zipfile.ZipFile(PLANTWILD_ZIP) as archive:
        for member in archive.infolist():
            target = ROOT / member.filename
            if not member.is_dir() and not target.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(archive.read(member))
    rows = read_csv(PLANTWILD_MANIFEST)
    kept = [row for row in rows if row["overlap_status"] != "quarantine" and row["standard_label"] in CLASSES]
    return kept


def external() -> None:
    record_path = EVALUATION / "plantwild/E5_run_record.json"
    if record_path.exists():
        raise SystemExit(f"E5 already executed ({record_path}); it is a one-time evaluation.")
    gate = ROOT / "docs/gate_reviews/gate3_external_release.md"
    if not gate.exists() or "OVERALL: PASS" not in gate.read_text(encoding="utf-8"):
        raise SystemExit("Gate 3 review (external release) has not passed")
    selection = json.loads((RESULTS / "selection.json").read_text(encoding="utf-8"))
    checkpoint = ROOT / selection["checkpoint"]
    if sha256(checkpoint) != selection["checkpoint_sha256"]:
        raise SystemExit("Selected checkpoint changed after it was frozen")
    rows = plantwild_rows()
    for row in rows:
        if sha256(ROOT / row["original_path"]) != row["sha256"]:
            raise SystemExit(f"PlantWild image changed: {row['image_id']}")
    cache_dir = modeling.build_cache(ROOT, rows, "plantwild_224", workers=4)
    cache = modeling.ImageCache(cache_dir)
    started = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    summaries = []
    for experiment in [selection["selected"]] + [e for e in EXPERIMENTS if e != selection["selected"]]:
        summaries += score(experiment, "plantwild", rows, predict(experiment, rows, cache))
    for summary in summaries:
        summary["role"] = "E5_primary" if summary["experiment"] == selection["selected"] else "post_freeze_comparison"
    write_rows(EVALUATION / "plantwild_metrics.csv", summaries)
    record = {"executed_at": started, "selected_model": selection["selected"],
              "checkpoint_sha256": selection["checkpoint_sha256"], "images": len(rows),
              "excluded_quarantined": "all rows with overlap_status=quarantine",
              "class_counts": {name: sum(r["standard_label"] == name for r in rows) for name in CLASSES},
              "manifest_sha256": sha256(PLANTWILD_MANIFEST), "gate_review": gate.relative_to(ROOT).as_posix(),
              "license": "CC BY-NC-ND 4.0; originals unmodified; no derivative images published"}
    record_path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(record, indent=2))


def gradcam() -> None:
    from plant_health.gradcam import GradCAM, overlay, padding_attention
    selection = json.loads((RESULTS / "selection.json").read_text(encoding="utf-8"))
    experiment = selection["selected"]
    predictions = read_csv(EVALUATION / f"public_test/{experiment}/predictions.csv")
    rows = {r["image_id"]: r for r in subset_split.load_splits(ROOT)}
    model, _ = modeling.load_checkpoint(ROOT / f"models/{experiment}/best.pt")
    cam = GradCAM(model)
    cache = modeling.ImageCache(ROOT / "data/processed/subset_224")
    previous = {}  # keep reviewer notes when the figures are regenerated
    if (EVALUATION / "gradcam_review.csv").exists():
        previous = {r["image_id"]: r["reviewer_observation"] for r in read_csv(EVALUATION / "gradcam_review.csv")}
    review, images, originals, captions = [], [], [], []
    for source in ("plantvillage", "plantdoc"):
        subset = [p for p in predictions if p["source"] == source]
        correct = sorted((p for p in subset if p["true_label"] == p["predicted_label"]),
                         key=lambda p: -float(p["confidence"]))[:3]
        wrong = sorted((p for p in subset if p["true_label"] != p["predicted_label"]),
                       key=lambda p: -float(p["confidence"]))[:3]
        uncertain = sorted(subset, key=lambda p: float(p["confidence"]))[:2]
        for kind, picks in (("correct", correct), ("incorrect", wrong), ("uncertain", uncertain)):
            for pick in picks:
                image = np.array(cache[pick["image_id"]])
                heat, _ = cam(image)
                images.append(np.asarray(overlay(image, heat)))
                originals.append(image)
                captions.append(f"{source} | {kind}\ntrue: {SHORT[pick['true_label']]}\n"
                                f"pred: {SHORT[pick['predicted_label']]} ({float(pick['confidence']):.2f})")
                review.append({"image_id": pick["image_id"], "source": source, "category": kind,
                               "true_label": pick["true_label"], "predicted_label": pick["predicted_label"],
                               "confidence": pick["confidence"],
                               "padding_attention_share": round(padding_attention(image, heat), 4),
                               "original_path": rows[pick["image_id"]]["original_path"],
                               "reviewer_observation": previous.get(pick["image_id"], "")})
    figures.image_grid(images, captions, f"Grad-CAM, {experiment} on public test (red = high influence)",
                       FIGURES / "gradcam_gallery.png")
    # One-row strip for slides: PlantVillage correct, PlantDoc correct / incorrect / uncertain.
    order = [("plantvillage", "correct"), ("plantdoc", "correct"), ("plantdoc", "incorrect"), ("plantdoc", "uncertain")]
    strip = [next(i for i, r in enumerate(review) if (r["source"], r["category"]) == key) for key in order
             if any((r["source"], r["category"]) == key for r in review)]
    figures.image_grid([images[i] for i in strip], [captions[i] for i in strip], "", FIGURES / "gradcam_strip.png",
                       columns=len(strip))
    # Slide version: the photo as the model sees it above its heat map, numbered for the talk.
    labels = {"plantvillage": "Lab photo", "plantdoc": "Real-world photo"}
    pair_captions = [f"{n}. {labels[review[i]['source']]}, {review[i]['category']}\n"
                     f"true: {SHORT[review[i]['true_label']]}\n"
                     f"pred: {SHORT[review[i]['predicted_label']]} ({float(review[i]['confidence']):.0%})"
                     for n, i in enumerate(strip, start=1)]
    figures.paired_strip([originals[i] for i in strip], [images[i] for i in strip], pair_captions,
                         FIGURES / "gradcam_pairs.png")
    write_rows(EVALUATION / "gradcam_review.csv", review)


def preprocessing_figure() -> None:
    """Original PlantDoc photo -> padded 224 x 224 input -> three training augmentations."""
    from PIL import Image, ImageOps
    row = next(r for r in subset_split.load_splits(ROOT)
               if r["project_split"] == "train" and r["source"] == "plantdoc"
               and int(r["width"]) > 1.4 * int(r["height"]))
    with Image.open(ROOT / row["original_path"]) as original:
        original_rgb = np.asarray(ImageOps.exif_transpose(original).convert("RGB"))  # same orientation as training
    padded = modeling.load_and_pad(ROOT / row["original_path"], row["sha256"])
    augment = modeling.make_transform(True)
    torch.manual_seed(0)
    mean, std = np.array(modeling.MEAN), np.array(modeling.STD)
    variants = []
    for _ in range(3):
        tensor = augment(torch.from_numpy(padded).permute(2, 0, 1)).permute(1, 2, 0).numpy()
        variants.append(((tensor * std + mean).clip(0, 1) * 255).astype(np.uint8))
    figures.image_grid([original_rgb, padded] + variants,
                       [f"original {original_rgb.shape[1]}x{original_rgb.shape[0]}", "padded 224x224 (all splits)",
                        "augmented (train only)", "augmented (train only)", "augmented (train only)"],
                       "", FIGURES / "preprocessing_example.png", columns=5)


def summary() -> None:
    preprocessing_figure()
    public_rows = read_csv(EVALUATION / "public_test_metrics.csv")

    def get(rows, e, s, k="macro_f1"):
        return next((float(r[k]) for r in rows if r["experiment"] == e and r["scope"] == s), np.nan)
    cv = read_csv(RESULTS / "cv/cv_metrics.csv")
    cv_mean = {e: {s: float(np.mean([float(r["macro_f1"]) for r in cv if r["experiment"] == e and r["scope"] == s]))
                   for s in ("all", "plantvillage", "plantdoc")} for e in EXPERIMENTS}
    cv_std = {e: {s: float(np.std([float(r["macro_f1"]) for r in cv if r["experiment"] == e and r["scope"] == s]))
                  for s in ("all", "plantvillage", "plantdoc")} for e in EXPERIMENTS}
    wild_path = EVALUATION / "plantwild_metrics.csv"
    wild = read_csv(wild_path) if wild_path.exists() else []
    registry = {r["experiment"]: r for r in read_csv(RESULTS / "training/experiment_registry.csv")}
    table = []
    for e in EXPERIMENTS:
        table.append({
            "experiment": e, "model": registry[e]["model"], "train_sources": registry[e]["sources"],
            "augment": registry[e]["augment"], "parameters_M": round(int(registry[e]["parameters"]) / 1e6, 2),
            "train_minutes": registry[e]["train_minutes"],
            "cv_macro_f1": f"{cv_mean[e]['all']:.3f} ± {cv_std[e]['all']:.3f}",
            "cv_plantdoc_macro_f1": f"{cv_mean[e]['plantdoc']:.3f} ± {cv_std[e]['plantdoc']:.3f}",
            "test_accuracy": get(public_rows, e, "all", "accuracy"), "test_macro_f1": get(public_rows, e, "all"),
            "test_plantvillage_macro_f1": get(public_rows, e, "plantvillage"),
            "test_plantdoc_macro_f1": get(public_rows, e, "plantdoc"),
            "plantwild_accuracy": get(wild, e, "all", "accuracy") if wild else "MISSING",
            "plantwild_macro_f1": get(wild, e, "all") if wild else "MISSING",
            "plantwild_balanced_accuracy": get(wild, e, "all", "balanced_accuracy") if wild else "MISSING",
        })
    write_rows(RESULTS / "comparison.csv", table)
    header = list(table[0])
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(f"{v:.3f}" if isinstance(v, float) else str(v) for v in row.values()) + " |"
              for row in table]
    (RESULTS / "comparison.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    groups = {"CV (all)": ("cv", "all"), "Test PlantVillage": ("test", "plantvillage"),
              "Test PlantDoc": ("test", "plantdoc")}
    if wild:
        groups["PlantWild (web)"] = ("wild", "all")
    values = {e: {} for e in EXPERIMENTS}
    errors = {e: {} for e in EXPERIMENTS}
    for e in EXPERIMENTS:
        for label, (kind, scope) in groups.items():
            source_rows = public_rows if kind == "test" else wild
            values[e][label] = cv_mean[e][scope] if kind == "cv" else get(source_rows, e, scope)
            errors[e][label] = cv_std[e][scope] if kind == "cv" else float("nan")
    figures.grouped_bars(values, list(groups), "Macro F1 by experiment and evaluation set", "Macro F1",
                         FIGURES / "macro_f1_comparison.png", errors)
    histories = {e: read_csv(RESULTS / f"training/{e}_history.csv") for e in EXPERIMENTS}
    figures.history(histories, FIGURES / "training_curves.png")
    selected = json.loads((RESULTS / "selection.json").read_text(encoding="utf-8"))["selected"]
    for dataset, title in (("public_test", "public test"), ("plantwild", "PlantWild web images")):
        for e in EXPERIMENTS:
            path = EVALUATION / f"{dataset}/{e}/confusion_all.csv"
            if path.exists():
                matrix = np.loadtxt(path, delimiter=",", dtype=int)
                figures.confusion(matrix, CLASSES, f"{e} confusion matrix, {title}",
                                  FIGURES / f"confusion_{dataset}_{e}.png")
    print((RESULTS / "comparison.md").read_text(encoding="utf-8"))
    print("selected:", selected)


def bootstrap(resamples: int = 2000, seed: int = 42) -> None:
    """Percentile bootstrap CIs for macro F1, plus paired differences against the selected model.

    Images are resampled with replacement; every experiment is scored on the same
    resampled indices, so the differences are paired. Used only for reporting
    uncertainty after the freeze, never for selection.
    """
    selected = json.loads((RESULTS / "selection.json").read_text(encoding="utf-8"))["selected"]
    index = {name: k for k, name in enumerate(CLASSES)}
    sets = [("public_test", "all", None), ("public_test", "plantvillage", "plantvillage"),
            ("public_test", "plantdoc", "plantdoc")]
    if (EVALUATION / "plantwild" / selected / "predictions.csv").exists():
        sets.append(("plantwild", "all", None))
    rng = np.random.default_rng(seed)
    rows = []
    for dataset, scope, source in sets:
        folder = EVALUATION / dataset
        labels = {}
        for experiment in EXPERIMENTS:
            predictions = [r for r in read_csv(folder / experiment / "predictions.csv")
                           if source is None or r["source"] == source]
            truth = np.array([index[r["true_label"]] for r in predictions])
            labels[experiment] = (truth, np.array([index[r["predicted_label"]] for r in predictions]))
        n = len(next(iter(labels.values()))[0])
        draws = rng.integers(0, n, size=(resamples, n))
        scores = {e: np.array([metrics.summarize(t[d], p[d], len(CLASSES))["macro_f1"] for d in draws])
                  for e, (t, p) in labels.items()}
        for experiment in EXPERIMENTS:
            truth, predicted = labels[experiment]
            point = metrics.summarize(truth, predicted, len(CLASSES))["macro_f1"]
            low, high = np.percentile(scores[experiment], [2.5, 97.5])
            row = {"dataset": dataset, "scope": scope, "n": n, "experiment": experiment,
                   "macro_f1": point, "ci_low": low, "ci_high": high,
                   "diff_vs_selected": "", "diff_ci_low": "", "diff_ci_high": "", "p_diff_le_0": ""}
            if experiment != selected:
                diff = scores[selected] - scores[experiment]
                selected_point = metrics.summarize(*labels[selected], len(CLASSES))["macro_f1"]
                row.update({"diff_vs_selected": selected_point - point,
                            "diff_ci_low": np.percentile(diff, 2.5), "diff_ci_high": np.percentile(diff, 97.5),
                            "p_diff_le_0": float(np.mean(diff <= 0))})
            rows.append(round_values(row))
    write_rows(EVALUATION / "bootstrap_ci.csv", rows)
    for row in rows:
        print(row)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for flag in ("public", "external", "gradcam", "summary", "bootstrap"):
        parser.add_argument(f"--{flag}", action="store_true")
    args = parser.parse_args()
    torch.set_grad_enabled(True)
    if args.public:
        public()
    if args.external:
        external()
    if args.gradcam:
        gradcam()
    if args.summary:
        summary()
    if args.bootstrap:
        bootstrap()


if __name__ == "__main__":
    main()
