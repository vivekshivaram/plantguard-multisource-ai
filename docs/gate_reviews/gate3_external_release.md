# Gate 3 Review: External (PlantWild) One-Time Evaluation Release

- reviewer: automated-review-agent
- authorized_by: Vivek Singh
- disclosure: This is an automated review written by an AI agent under the user's authorization. It is not a human review.
- date: 2026-12-06
- scope: `docs/gate_reviews/gate1_data_and_training_config.md`, `docs/gate_reviews/gate2_results_and_freeze.md`, `results/selection.json`, `models/E{1..4}/best.pt`, `results/training/experiment_registry.csv`, `scripts/evaluate_models.py` (`plantwild_rows()`, `external()`, `score()`, `gradcam()`, `summary()`), `scripts/run_experiments.py` (`select()`), `src/plant_health/modeling.py` (`build_cache`), `src/plant_health/common.py` (`sha256`), `.gitignore`, `data/website_evaluation/README.md`, and the member list and candidate manifest inside `data/website_evaluation/plantwild_v2_sample.zip`
- method: I recomputed every hash with `.venv/bin/python` (hashlib). I read the ZIP's member list and parsed `data/manifests/external/test_external_candidates.csv` in memory from the ZIP to re-apply the filter and count rows. I compared the manifest's sha256 and pHash values with `data/manifests/subset/splits.csv`. I did **not** run `scripts/evaluate_models.py`, did not extract the ZIP, did not open or decode any PlantWild image, and did not record any per-image result. No project files were changed apart from this one.
- decision being authorised: running `python scripts/evaluate_models.py --external` **exactly once**.

## Gate results

| Check | Result | Evidence |
|---|---|---|
| G3.1 Gate 2 passed | PASS | `gate2_results_and_freeze.md` ends with the line `OVERALL: PASS` and has no blocking findings. Gate 1 also passed, with finding N1 on external-evaluation filtering (see G3.4/G3.6). |
| G3.2 Model frozen; selection uses CV only | PASS | sha256 of `models/E2/best.pt` = `d76a5b6e…af24d4`, which equals `selection.json.checkpoint_sha256`. `select()` reads only `results/cv/cv_metrics.csv`. |
| G3.3 Run-once guard, gate check, SHA check, role labels | PASS | `external()` lines 118–147. `results/evaluation/plantwild/` does not exist. |
| G3.4 Data filtering, image integrity, no overwrite | PASS | 268 rows across 6 classes will be scored. Image sha256 is checked. Extraction skips existing files. |
| G3.5 Licence compliance (CC BY-NC-ND 4.0) | PASS | PlantWild-derived pixels go only to git-ignored `data/processed/plantwild_224` and `data/raw/`. Grad-CAM uses public test only. `results/` receives CSV/JSON only (and aggregate confusion-matrix PNGs from `--summary`). |
| G3.6 Leakage | PASS (residual risk noted) | 0 of 268 kept sha256 values appear in `splits.csv`. The minimum pHash Hamming distance to any of the 7,297 split rows is 8. All 32 quarantined rows are excluded. |

**G3.1 Prior gates: PASS**
- The last line of `docs/gate_reviews/gate2_results_and_freeze.md` is `OVERALL: PASS`. Its "Blocking: none." covers the trained checkpoints, the CV table, the selection of E2 and the freeze timestamp (04:01:39 +0530, before any evaluation output).
- Gate 1 also passed. Its finding N1 was marked "must fix before G6/external evaluation". It asked the external code to (a) keep only `overlap_status == no_detected_public_match` and (b) assert disjointness from `splits.csv` at run time. Part (a) is met in effect (see G3.4). Part (b) is not in code, so I performed that check myself for this review (G3.6, finding F1).

**G3.2 Model frozen: PASS**
- `results/selection.json`: `selected = E2`, `checkpoint = models/E2/best.pt`, `checkpoint_sha256 = d76a5b6ec98bd8bfb6efebf32b10a056500710e53c74e03e558257a3e6af24d4`, `frozen_at = 2026-12-06T04:01:39+0530`.
- Recomputed sha256 of `models/E2/best.pt` = `d76a5b6ec98bd8bfb6efebf32b10a056500710e53c74e03e558257a3e6af24d4`, so they match. File mtime: checkpoint 01:57, selection 04:01.
- The comparison checkpoints E1, E3 and E4 also match their `experiment_registry.csv` `checkpoint_sha256` (4/4 match).
- For the audit trail (Gate 2 F5): sha256 of `results/selection.json` = `6d60d62ebba7013c784f434ea32680bcefe4d011b36aecce3607a678f528b474`.
- Rule text: "highest mean 3-fold CV macro F1 on held-out folds (both sources). Ties within 0.005 go to the higher mean PlantDoc macro F1. Public test and PlantWild results are never used for selection." `select()` (`run_experiments.py` lines 131–151) reads only `results/cv/cv_metrics.csv` and the config, and opens the chosen checkpoint only to hash it.

**G3.3 Run-once guard and labelling: PASS**
- Line 118–120: if `results/evaluation/plantwild/E5_run_record.json` exists, the script stops with `SystemExit("E5 already executed …")`.
- Line 121–123: the script refuses to run unless `docs/gate_reviews/gate3_external_release.md` exists and contains the text `OVERALL: PASS`.
- Line 124–127: the script recomputes the sha256 of `selection["checkpoint"]` and stops if it differs from `selection["checkpoint_sha256"]`. This happens before any extraction, caching or scoring.
- Line 129–131: every kept image's sha256 is checked against the manifest before the cache is built.
- Line 136: the selected model is scored first. Line 138–139: each summary row gets `role = "E5_primary"` if it belongs to the selected experiment and `"post_freeze_comparison"` otherwise. These rows are written to `results/evaluation/plantwild_metrics.csv`.
- Line 141–147: the run record stores `executed_at`, `selected_model`, `checkpoint_sha256`, image count, class counts, `manifest_sha256`, the gate file path and a licence statement.
- No feedback into selection: `evaluate_models.py` only reads `selection.json` and never writes it. `select()` reads nothing from `results/evaluation/`. `summary()` adds PlantWild columns to `comparison.csv/md` for description only.
- Current state: `find results -path '*plantwild*'` returns nothing. There is no `results/evaluation/plantwild/` directory, no run record and no `plantwild_metrics.csv`. `results/evaluation/` contains only `public_test/` and `public_test_metrics.csv`.

**G3.4 Data filtering: PASS**
- `plantwild_rows()` line 113 keeps a row only if `overlap_status != "quarantine"` and `standard_label in CLASSES`. `CLASSES` is the 6-class list from `configs/final_experiments.json`.
- Manifest values: `overlap_status` is `no_detected_public_match` on 268 rows and `quarantine` on 32. No other value occurs, so this denylist keeps exactly the same rows as the allowlist Gate 1 N1 asked for. I checked this: the kept ID lists are identical. All 300 `standard_label` values are one of the 6 project classes.
- Rows to be scored: **268**, 0 duplicate image IDs, 0 duplicate sha256 values.

| Class | Scored | Quarantined (excluded) |
|---|---|---|
| Apple___Apple_scab | 48 | 2 |
| Grape___Black_rot | 49 | 1 |
| Potato___Early_blight | 43 | 7 |
| Potato___Late_blight | 44 | 6 |
| Tomato___Early_blight | 39 | 11 |
| Tomato___Late_blight | 45 | 5 |
| **Total** | **268** | **32** |

- Image integrity: line 129–131 compares `sha256(original_path)` with the manifest `sha256` for each of the 268 rows and stops on any mismatch. `build_cache` also passes each row's sha256 to the loader.
- No overwrite: line 109 writes a ZIP member only if `not target.exists()`. The ZIP's 309 member names are all relative, with no leading `/`, no `..` segment and no backslash, so extraction cannot escape the repository root. All 268 kept `original_path` values are members of the ZIP. Neither `data/raw/external_test/` nor `data/manifests/external/` exists yet, so the run will extract the committed copy.
- Pinned manifest: sha256 of `data/manifests/external/test_external_candidates.csv` inside the ZIP = `3f4d96648b11085f3b6e3a3ca16467b749afedb5959356e9f3a1dbf08758e835`. ZIP sha256 = `0a20a38e7d8d243955cc41ed1d56b7b288d71197bb119191cb0115189a0eda1a`. The run record's `manifest_sha256` must equal the manifest value. Otherwise the run did not use the reviewed manifest (F1).

**G3.5 Licence compliance: PASS**
- Where PlantWild-derived data is written:
  - Extracted originals go to `data/raw/external_test/plantwild_v2/`. These are byte-identical, and `/data/raw/` is git-ignored.
  - Manifests go to `data/manifests/external/`, which is ignored by `/data/manifests/**`.
  - The resized 224×224 cache goes to `data/processed/plantwild_224/images.npy` (`modeling.build_cache`), which is ignored by `/data/processed/`.
- `results/` receives only:
  - `predictions.csv` (image_id, source, true/predicted label, confidence, class probabilities)
  - `per_class_all.csv`, `confusion_all.csv` and `top_confusions.csv`
  - `plantwild_metrics.csv` and `E5_run_record.json`
  - from `--summary`: confusion-matrix PNGs (`confusion_plantwild_E*.png`) and the aggregate bar chart.

  None of these contain image pixels. `image_id` is a hash-derived identifier, not a file path.
- `gradcam()` reads only `public_test/<selected>/predictions.csv` and the `subset_224` cache (PlantVillage + PlantDoc). It never touches PlantWild. `preprocessing_figure()` uses a PlantDoc **train** image (CC BY 4.0). `results/figures/` currently holds only `preprocessing_example.png`.
- The committed `data/website_evaluation/plantwild_v2_sample.zip` redistributes unmodified originals with attribution and licence evidence (`provenance/`). ND permits this for non-commercial use. This review does not change it.

**G3.6 Leakage: PASS (residual risk noted)**
- Overlap screening was done upstream: SHA-256 plus 64-bit DCT pHash against 56,883 public images, with quarantine inherited across duplicate components. Of the 32 quarantined rows, 28 are exact/perceptual public matches, 2 have incompatible labels within a duplicate component, and 2 are both. All 32 are excluded by line 113.
- I checked again against the actual training/public split (`splits.csv`, 7,297 rows, sha `e895bb21…9228f`):
  - 10 quarantined rows share a sha256 with a split row.
  - **0 of the 268 kept rows** share a sha256 with a split row.
  - The minimum pHash Hamming distance from any kept row to any split row is **8**. Three kept rows are within 10 (distances 8, 10, 10), and none are within 6 (the quarantine threshold).
- PlantWild is not referenced by the training, CV or selection code. Gate 1 grep found no PlantWild reference in `modeling.py`/`run_experiments.py`/`training.py`, and `select()` reads CV only.

## Findings

Blocking: none.

Non-blocking:
- F1 (Gate 1 N1, partly open): the code still uses a denylist (`!= "quarantine"`) and has no run-time sha256/pHash disjointness assertion against `splits.csv`. With the reviewed manifest (`3f4d9664…e835`) this makes no difference, because the denylist and allowlist select the same 268 rows and I verified disjointness above. The remaining risk is a different local manifest at `data/manifests/external/` before the run, since extraction never overwrites. Mitigation: after the run, confirm that `E5_run_record.json.manifest_sha256` equals the hash above and `images` = 268. If either differs, the E5 result is not the one this gate released.
- F2 (residual leakage risk): 3 kept candidates are at pHash distance 8–10 from a split row, which is near the threshold. Gate 1 asked for them to be reviewed visually. This review did not open any images, so that check is still pending. If a human later finds a true duplicate, report E5 both with and without those rows. Do not re-run the evaluation. The README also notes that no detected SHA/pHash match does not prove independent provenance: these are web images that may share origins with PlantDoc (which is also web-sourced).
- F3 (label validity): every row has `label_status = review` and `label_evidence = "Publisher class-folder annotation; not independently verified diagnosis"`. `eligibility` is `pending_label_license_and_model_freeze_review`. This gate closes the model-freeze part. Labels remain publisher annotations, and the report must say that E5 accuracy is measured against unverified web labels.
- F4 (robustness of the guard): the gate check is a substring test for `OVERALL: PASS`, so a failing review that quoted that phrase would still unlock the run. The run record is written only at the end, so a crash mid-run leaves partial CSVs and no record, which would allow a second attempt. If that happens, document it as a retry of an incomplete run, not a second evaluation.
- F5 (reporting): `comparison.csv/md` from `--summary` lists PlantWild metrics for E1–E4 side by side without the `role` column. In the report, label E2 as the primary E5 result and E1/E3/E4 as post-freeze comparison only, as `plantwild_metrics.csv` does.
- F6 (statistics): 39–49 images per class, single source scope. Report confidence intervals (e.g. bootstrap) for accuracy and macro F1, and avoid strong per-class claims.

OVERALL: PASS
