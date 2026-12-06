# Gate 1 Review: Subset Data and Training Configuration

- reviewer: automated-review-agent
- authorized_by: Vivek Singh
- date: 2026-12-06
- scope: six-class PlantVillage + PlantDoc subset (`data/manifests/subset/splits.csv`, sha256 `e895bb21…228f`, matches `results/data/split_summary.json`), `configs/final_experiments.json`, `src/plant_health/modeling.py`, `scripts/run_experiments.py`
- method: I recomputed the checks myself with my own scripts (all-pairs pHash, sha256 recomputed from the files on disk, leaf IDs re-derived from `leaf-map.json`, the PlantWild ZIP extracted to an isolated scratch folder). I did not rely on `leakage_report`. No project files were changed apart from this one.

## Gate results

**G1 Data license/provenance: PASS**
- `subset_data.py` pins `PV_VERSION=9e97599868962bd0079b8db4b7f1efa9185fa1e7` and `PD_VERSION=5467f6012d78d1c446145d5f582da6096f852ae8`. These are the same values as in `scripts/download_official_datasets.py` (lines 32 and 34).
- License column: plantvillage = `CC-BY-SA-3.0 (HF dataset card)` on 6,719 rows, plantdoc = `CC-BY-4.0` on 578 rows. The provenance HF card says `license: cc-by-sa-3.0`. PlantDoc's `LICENSE.txt` is "Attribution 4.0 International", and its README links CC BY 4.0.
- Provenance files are present. PlantVillage: `README.md`, `leaf_grouping/leaf-map.json`, `splits/color_{train,test}.txt` (each checked against the pinned tree's git blob SHA-1). PlantDoc: `README.md`, `LICENSE.txt`, and `files.csv` (578 rows with a per-file git SHA-1). All 7,297 files on disk match the sha256 recorded in the manifest (0 mismatches).

**G2 Class mapping: PASS**
- The 6 `PLANTDOC_FOLDERS` mappings are correct: Apple Scab Leaf→Apple___Apple_scab (93), grape leaf black rot→Grape___Black_rot (64), Potato leaf early/late blight→Potato___Early/Late_blight (117/105), Tomato Early blight leaf→Tomato___Early_blight (88), Tomato leaf late blight→Tomato___Late_blight (111). No similar-looking folders were mixed in (healthy "grape leaf", "Tomato leaf", Septoria, etc.).
- PlantVillage class names match the HF card and the folder in every `source_path`. There are 0 inconsistencies between label, path and source split, and 0 `source_split` mismatches against `color_*.txt`.
- All 6 classes are present in train, validation and test_public for both sources. PlantDoc counts are small: validation has 8–15 per class (Grape 8), and test_public has 5–10 per class (Potato late blight 5, Potato early blight 6, Grape 8). Per-class PlantDoc test metrics will be very noisy.

**G3 Quality/exclusions: PASS (with a documentation gap)**
- Exclusions (1,202 total): `plantvillage_missing_leaf_id` 990 (989 Tomato late blight, 1 Tomato early blight); `duplicate_group_label_conflict` 175 (32 groups, mostly cross-class PlantVillage pHash collisions such as Potato early↔late); `duplicate_of_test_image` 37.
- The rules are applied as written in the docstring. Every excluded row has a reason and every row with a reason is excluded. No kept PlantVillage row lacks a leaf ID. Every label-conflict row is in a group with more than one label. Every duplicate-of-test row is in a group that contains a test image.
- Quality-flagged images are kept: 28 flags on 28 kept rows (train 20, validation 2, test 6; mostly blur and overexposed). Keeping them is reasonable because flags are observations, not defects (`docs/data-contract.md` line 40). However, the subset pipeline never documents this decision, and the older docs describe a stricter "exclude flagged" policy (finding N3).

**G4 Split integrity/leakage: PASS**
- Partitions: train 4,257 / validation 763 / test_public 1,075 / excluded 1,202. The split hash matches the summary file.
- (a) 0 sha256 values appear in both dev and test, and 0 appear in more than one CV fold. There are no repeated sha256 values among kept rows at all.
- (b) Of 1,341 leaf IDs, 0 span dev/test, 0 span CV folds and 0 span train/validation. Leaf IDs re-derived from `leaf-map.json` match the manifest (0 mismatches). The upstream train/test split is already leaf-disjoint.
- (c) I compared all pairs of the 6,095 kept rows, with every pHash being 16 hex characters. There are 31 pairs at Hamming distance ≤6, and all of them sit inside a single group_id. 0 pairs cross dev and test_public, 0 cross CV folds and 0 cross train and validation. The minimum dev→test Hamming distance is 8. I re-implemented the pHash and recomputed it on a random sample of 300 files: 0 mismatches with the stored values.
- (d) 0 rows with source_split=test sit outside test_public/excluded, and 0 test_public rows come from a non-test source split. test_public rows have no cv_fold, and every dev row has one.
- (e) The literal check fails on the full ZIP: 10 PlantWild files (9 distinct sha256 values) are byte-identical to PlantDoc rows in the splits (train, validation, test_public and excluded), and 30 PlantWild images are within Hamming distance 6 of a subset row. All 30 are already `quarantine`/`excluded_overlap_or_quality` in `test_external_candidates.csv`. The 268 eligible candidates have 0 sha256 matches and 0 pHash matches ≤6 against the splits. No PlantWild data enters training; these are PlantDoc images that also appear on the web. See finding N1.
- (f) Fold sizes are 1,678 / 1,677 / 1,665. Every source×class stratum is balanced to within ±4 images (for example PlantDoc Grape 19/19/18 and PlantVillage Tomato late blight 244/240/240). Validation per fold is 250/258/255.

**G5 Training config: PASS**
- Selection: `select()` reads only `results/cv/cv_metrics.csv`, which holds held-out CV folds built from train+validation rows. A grep of `modeling.py`, `run_experiments.py`, `training.py`, `metrics.py` and `preprocessing.py` finds no reference to PlantWild, `website_evaluation` or external data. `run_final` and `run_cv` filter to train/validation rows only. One caveat: `ensure_cache` decodes test_public images into the 224 px cache (index has 4,257 train, 763 validation and 1,075 test rows), but no code reads them for fitting or selection (N4).
- Class weights come from `train_data.labels` only, inside each run and each CV fold. Augmentation is applied only to the training `CachedImages`; validation, held-out and prediction loaders use `augment=False`.
- Early stopping and the best epoch use validation macro F1. Final runs restore `best_state`, which matches `best_epoch` in the registry because both take the first maximum. CV uses a fixed 2+5 epoch schedule with no restore, as the config states, so the held-out fold is used only for logging and scoring.
- Seeds: `random`, `numpy` and `torch` are seeded, the DataLoader generator is seeded, and `worker_init_fn` is set. The seed (42) comes from the config.
- Loop mechanics are correct. Stage 1 freezes `features` and optimizes the classifier only. Stage 2 unfreezes, builds a new AdamW, and steps `CosineAnnealingLR(T_max=finetune_epochs)` once per fine-tune epoch. `model.train()` and `model.eval()` are toggled each epoch. Macro F1 averages over classes that have support. I found no bug that would invalidate results (minor items N5–N7).

## Findings

Blocking: none.

Non-blocking:
- N1 (must fix before G6/external evaluation): 9 distinct PlantWild sha256 values (10 files) and 30 pHash near-duplicates overlap PlantDoc rows in train/validation/test_public. They are safe only because the manifest quarantines them. The external-evaluation code must drop every row whose `overlap_status` is not `no_detected_public_match`, and it should assert that sha256 and pHash ≤6 are disjoint from `splits.csv` at run time. The README warns against evaluating the CSV wholesale, but no code enforces it. 3 eligible candidates have a minimum Hamming distance of 7–10 to subset rows; review them visually.
- N2: Small PlantDoc counts (test_public 5–10 per class, validation 8–15). Report confidence intervals and avoid per-class PlantDoc claims.
- N3: The decision to keep quality-flagged images is not documented for the subset (the `subset_split.py` docstring and README are silent, and the older docs say "excluded"). Add one sentence and the counts above.
- N4: `ensure_cache` builds pixels for test_public along with dev rows. This is harmless, but either cache test rows separately or document it so the claim "test not read before freeze" stays accurate.
- N5: The `stale` counter also counts head-stage epochs, so early stopping can trigger after only 2 non-improving fine-tune epochs. The config says 3. This has low impact because the best state is still restored.
- N6: In the head stage, the frozen backbone's BatchNorm layers stay in train mode, so their running statistics still update. This is common practice and does not invalidate results.
- N7: The tie rule in `select()` compares each challenger with the current best, which may already have changed, so ties can chain beyond 0.005 of the top score. Compare against the top-ranked score instead.
- N8: 989 of 1,909 PlantVillage Tomato late blight images have no unambiguous leaf ID and are excluded. The class remains well represented (896 kept), but state this in the report. Also, the 175 label-conflict exclusions are probably pHash false positives on uniform lab backgrounds. Excluding them is conservative, but it removes some hard examples.
- N9: The provenance folders do not store the pinned revision strings or license files for PlantVillage; these exist only in code. Consider adding a `provenance/version.json`.

OVERALL: PASS
