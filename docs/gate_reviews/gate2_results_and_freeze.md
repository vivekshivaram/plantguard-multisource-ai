# Gate 2 Review: Training Results and Model Freeze

- reviewer: automated-review-agent
- authorized_by: Vivek Singh
- disclosure: This is an automated review written by an AI agent under the user's authorization. It is not a human review.
- date: 2026-12-06
- scope: `models/E{1..4}/best.pt`, `results/training/E*_history.csv`, `results/training/experiment_registry.csv`, `results/cv/cv_metrics.csv`, `results/selection.json`, `configs/final_experiments.json`, `scripts/run_experiments.py`, `src/plant_health/modeling.py`, `models/training.log`
- method: I recomputed every hash and statistic myself with `.venv/bin/python` (hashlib, `statistics.pstdev`/`stdev`, my own re-derivation of the CV folds from `splits.csv`). I loaded each checkpoint to read its stored metadata, and I cross-checked the per-epoch log against the CSV outputs. I did not open `results/evaluation/plantwild` or the PlantWild ZIP. For `results/evaluation/` I read only file timestamps, not contents. No project files were changed apart from this one.

## Gate results

| Check | Result | Evidence |
|---|---|---|
| G2.1 All four experiments trained; checkpoint hashes match registry | PASS | See G2.1 below |
| G2.2 Registry `splits_sha256` matches `splits.csv` | PASS | `e895bb2164cfaa25f556b595e6517e7fd847bf41f849edd1a56c07892749228f` (all 4 rows) |
| G2.3 CV table complete; mean/std reproduce `selection.json` | PASS | 36 rows = 4 exp × 3 folds × 3 scopes; all 12 mean/std pairs match to <1e-9 (population std) |
| G2.4 Selection rule re-applied gives E2; `select()` uses CV only | PASS | E2 0.9490 vs E1 0.9185 (margin 0.0305 > 0.005, so the tie rule is not triggered) |
| G2.5 Frozen checkpoint hash and freeze time | PASS | sha256 matches; `frozen_at` 04:01:39 +0530 is earlier than the first `results/evaluation/` file (12:36:00) |
| G2.6 Training sanity and CV fold handling | PASS | 0 NaN; `best_epoch` = argmax of val macro F1 in all 4 runs; folds disjoint; test_public never used |

**G2.1 Experiments trained: PASS**
- `models/E1..E4/best.pt` exist (16,336,037 / 16,336,101 / 16,336,101 / 6,216,617 bytes). `results/training/E1..E4_history.csv` exist with 10 rows each. `experiment_registry.csv` has exactly 4 rows (E1–E4).
- Recomputed sha256 = registry `checkpoint_sha256` for all four:
  - E1 `e6361e62ea9771bd702151c99c6f98eca8a17e80c9329b5701f400be79ea97f4`
  - E2 `d76a5b6ec98bd8bfb6efebf32b10a056500710e53c74e03e558257a3e6af24d4`
  - E3 `069577a9851c24909eb56bde053bab7fcc741e359ad75c663bbeb229c0792bb0`
  - E4 `eea7bee78255c79156de7265a648cd97cd2c8b2b5a4bbe1f881293c9f2d882bc`
- Checkpoint metadata matches the config. The stored `experiment.id`, model (efficientnet_b0 ×3, mobilenet_v3_small), `augment` (F/F/T/T), `early_stopping=True`, the six-class list in config order, and `best_epoch` (8/9/10/8) all agree with the registry.
- Registry image counts match the splits. E1 has 3,841 train / 690 validation (PlantVillage only). E2–E4 have 4,257 / 763 (both sources), which are the full train/validation partitions from Gate 1.

**G2.2 Split hash: PASS**
- The sha256 of `data/manifests/subset/splits.csv` is `e895bb21…9228f`. It equals `splits_sha256` in all 4 registry rows and the hash recorded at Gate 1.

**G2.3 CV table: PASS**
- `cv_metrics.csv` has 36 rows: every (experiment, scope) pair appears for folds 0, 1 and 2. Held-out n per fold is 1,678 / 1,677 / 1,665 (all), 1,516 / 1,512 / 1,503 (PlantVillage) and 162 / 165 / 162 (PlantDoc). These equal the fold sizes I re-derived from `splits.csv`.
- `select()` uses `np.std` with the default `ddof=0`, which is the **population** std. Recomputed with `statistics.pstdev`, all 12 values match `selection.json` exactly:

| Exp | all mean ± std | PlantDoc mean ± std | PlantVillage mean ± std |
|---|---|---|---|
| E1 | 0.9185 ± 0.0050 | 0.2657 ± 0.0302 | 0.9884 ± 0.0030 |
| E2 | 0.9490 ± 0.0014 | 0.5892 ± 0.0226 | 0.9895 ± 0.0022 |
| E3 | 0.8984 ± 0.0081 | 0.5423 ± 0.0380 | 0.9373 ± 0.0082 |
| E4 | 0.8868 ± 0.0074 | 0.4463 ± 0.0068 | 0.9337 ± 0.0081 |

- Cross-check: for each of the 12 CV runs, the last-epoch `val_macro_f1` and `val_accuracy` in `models/training.log` (where the held-out fold is the validation loader) equal the `all`-scope row in `cv_metrics.csv` to 4 d.p.

**G2.4 Selection: PASS**
- Rule (identical text in the config and `selection.json`): highest mean 3-fold CV macro F1 on both sources, ties within 0.005 broken by mean PlantDoc macro F1, public test and PlantWild never used.
- Re-applied by hand: E2 0.9490 > E1 0.9185 > E3 0.8984 > E4 0.8868. Only E2 is within 0.005 of the top score, so the tie rule does not apply. **E2 is correct.** E2 also has the highest PlantDoc CV macro F1 (0.5892), so the outcome would be the same under either criterion.
- `select()` (lines 131–151) reads only `results/cv/cv_metrics.csv` and `configs/final_experiments.json`. It opens `models/<best>/best.pt` only to hash it. It does not reference test_public, `results/evaluation`, PlantWild or any external data. The tie rule now compares every candidate against the top-ranked score (line 143), so Gate 1 finding N7 is fixed.

**G2.5 Freeze: PASS**
- The sha256 of `models/E2/best.pt` equals `selection.json.checkpoint_sha256` (`d76a5b6e…af24d4`). The checkpoint mtime (01:57:18) is earlier than the freeze.
- `frozen_at` = `2026-12-06T04:01:39+0530`. This equals the mtime of `selection.json` (04:01:39, system tz +0530) and comes 20 s after the last CV write (`cv_metrics.csv` 04:01:19).
- `results/evaluation/` exists (public-test evaluation is in progress). The earliest timestamp of the directory and of every file I listed (`public_test/E1/*`) is 12:36:00, and `results/public_eval.log` was created 12:35:38. Evaluation therefore started about 8.5 h after the freeze. I did not list or open the `plantwild` subfolder.

**G2.6 Training sanity and CV correctness: PASS**
- Histories show no NaN or inf in `train_loss`, `val_accuracy` or `val_macro_f1`. This is also true for all 84 CV epoch records in the log (124 epoch records = 4×10 final + 12×7 CV). Train loss falls steadily in every run: E2 0.835→0.019 at its best epoch, E4 0.594→0.064.
- `best_epoch` / `best_val_macro_f1` / `best_val_accuracy` in the registry equal the first argmax of `val_macro_f1` in each history: E1 8 (0.9896/0.9899), E2 9 (0.9563/0.9567), E3 10 (0.9369/0.9384), E4 8 (0.9129/0.9174).
- Early stopping: all four runs used the full 2+8 = 10 epochs, and the log contains no "Early stopping" line. I simulated the rule (patience 3, counter reset at the start of fine-tuning, line 222), and it would not have triggered on any of the four histories, so this behaviour is consistent. `modeling.py` and `run_experiments.py` were last modified at 01:00:47, just before E1 started (≈01:00:50, given 18.6 min ending 01:19). The Gate 1 N5 patience fix was therefore in effect for every run.
- The CV code is correct:
  - `run_cv` builds `development` from `train` and `validation` rows only. Fold k is trained on `cv_fold != k` restricted to the experiment's sources, and it is evaluated on `cv_fold == k` from both sources.
  - The 1,075 test_public rows have an empty `cv_fold` and are excluded before the fold filter, so they can never enter training.
  - Re-derived training sizes (PV-only 3,015 / 3,019 / 3,028; both sources 3,342 / 3,343 / 3,355) equal the `== CV …` lines in the log. Train/held-out image-ID overlap is 0 for every fold.
  - CV runs with `early_stopping=False` and does not restore a best state, so the held-out fold passed to `fit` as `validation_rows` is only logged each epoch and never used to choose weights. Class weights are computed from the fold's training labels.

## Findings

Blocking: none.

Non-blocking:
- F1 (report wording): `cv_macro_f1_mean_std` uses population std (ddof=0). With n=3, the sample std is about 1.22× larger (E2 all: 0.0014 → 0.0018; E2 PlantDoc: 0.0226 → 0.0277). State the convention in the report, or report the sample std or min–max, and avoid implying more precision than 3 folds support.
- F2 (interpretation): No run triggered early stopping, and E3 peaked at its last epoch (10). The augmented recipes (E3/E4) may be under-trained on the shortened 10-epoch / 7-epoch CV schedule. "Augmentation did not help" (E3 0.898 vs E2 0.949 CV) should be presented as a finding under this compute budget, not as a general conclusion.
- F3 (interpretation): The CV score measures the training recipe on train+validation folds. The frozen E2 checkpoint was trained on the fixed train split with validation-based epoch choice. Describe the CV numbers as recipe selection evidence, not as an estimate for the exact frozen weights. The public-test results provide that estimate.
- F4 (expected domain gap, worth highlighting): E1 (PlantVillage only) reaches 0.988 CV macro F1 on PlantVillage but only 0.266 on PlantDoc. E2 raises PlantDoc to 0.589 with no PlantVillage loss (0.9895). PlantDoc held-out folds are small (162–165 images, 6 classes), so per-fold PlantDoc variation (0.566–0.620 for E2) is noise-dominated (see Gate 1 N2).
- F5 (freeze evidence): The repository is not a git repository, so the freeze rests on filesystem mtimes and the self-reported `frozen_at`, which can both be changed after the fact. Before reporting, record the sha256 of `selection.json` and the E2 checkpoint in the report, or commit them, so the freeze can be audited later.
- F6 (minor): E1's best epoch 8 (0.989552) beats epoch 5 (0.989526) by 3e-5, which is effectively a tie. This has no effect on the results.
- F7 (housekeeping): Per-epoch time for the E2 final run rose from 153 s to 336 s while E3 ran at about 130 s per epoch on the same data, which suggests the machine was under contention or thermal throttling. This does not affect correctness, but `train_minutes` should not be quoted as a clean cost comparison between models.

OVERALL: PASS
