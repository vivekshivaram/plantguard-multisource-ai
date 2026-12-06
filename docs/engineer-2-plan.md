# Engineer 2: Preprocessing and Model Development

**Owner:** Engineer 2. **Current scope:** limited preprocessing and pre-training preparation. Gated loaders/model setup and the real 3,038-image candidate audit are implemented; synthetic architecture forward checks succeeded on CUDA. **Later scope:** production preprocessing and E1-E4 training after actual approval. No optimization, pretrained-weight download, or model evaluation has run.

## Phase 1: Preprocessing Assistance (A6)

**Inputs:** [data contract](data-contract.md), Engineer 1's manifest interfaces, system Python 3.11.5. Interface work may precede G4; production preprocessing may not.

- [x] Implement the `preprocess` interface with the pipeline owner and publish actual command help, accepted schema, and output paths for integration.
- [x] Implement 224 x 224 derivatives with aspect-preserving padding, EXIF-corrected RGB, and LANCZOS interpolation; verify with temporary sample images.
- [x] Preserve originals and carry manifest identity/provenance forward with SHA256 verification.
- [x] Record ImageNet normalization information for later tensor processing; do not bake normalization into saved pixels.
- [x] Keep implemented transforms deterministic; defer stochastic augmentation to training.
- [x] Reject nonpublic inputs, including PlantWild v2 website candidates, in this development pipeline; defer authorized external evaluation processing to the frozen workflow. Original smartphone collection is no longer required.
- [x] Record implementation verification separately from actual preprocessing execution. No test files or CI test jobs added.
- [x] Reject review-only candidate manifests before production preprocessing writes outputs; preserve the distinction between provisional split intent and approved labels.
- [x] Implement public train/validation manifest loaders with source-content verification, EXIF/RGB/224-padding, ImageNet normalization, reproducible worker seeds, and train-only augmentation/loss weights. The factory requires actual G4 acceptance before production batches.

**Deliverables:** preprocessing implementation, processed-image manifest interface, `preprocessing_config.json`. **Acceptance:** the schema boundary and documented recipe have been checked with the CLI; this does not assert that real data has been processed.

## Phase 2: Accept and Process the Data Handoff (G4)

**Inputs:** Engineer 1's G1-G3 approvals, approved labels/exclusions, generated split manifests, grouping audit and artifact versions.

- [ ] Verify the handoff contains provenance, licenses, class mapping, group isolation evidence, counts, seed, and paths to approved originals.
- [ ] Accept G4 explicitly only after Engineer 1 confirms split integrity; return missing approvals or unresolved leakage to Engineer 1.
- [ ] Execute preprocessing on accepted public splits and record output counts, failures, hashes/versions, and configuration.
- [ ] Confirm processed records preserve labels, image IDs, and split assignments without modifying originals or silently dropping failed files.

**Deliverables:** G4 acceptance, real processed-image manifest and derivatives, execution record. **Acceptance:** source and processed records reconcile, and failures are resolved or explicitly approved before training.

## Phase 3: Approve Training Configuration (A7, G5)

**Inputs:** G4-accepted public data, preprocessing configuration, shared class vocabulary, official ImageNet-pretrained weight references.

- [x] Propose explicit EfficientNet-B0 and MobileNetV3-Small ImageNet weight enums, AdamW settings, warmup/maximum epochs, early stopping, seed, batch size, and compute in [configs/pretraining.json](../configs/pretraining.json). These are not G5-approved or executed training settings.
- [x] Record weight recipe compatibility: ImageNet normalization matches; project LANCZOS centered padding differs from official resize/center-crop and requires explicit G5 acceptance.
- [x] Implement proposed training-only flip, rotation, lighting/color, and blur ranges; validation is deterministic. Cropping/background replacement and demonstrated robustness are not claimed.
- [x] Verify both randomly initialized architectures produce finite `(2, 3)` logits on synthetic tensors using RTX PRO 2000 Blackwell; no dataset predictions or pretrained downloads.
- [x] Audit all 3,038 candidate originals with 18 processes and write candidate class order, source/class counts, experiment-specific train-only class weights, and E1-E4 proposals under `reports/pretraining/`.
- [ ] Use compatible held-out public partitions and the same retained label space for comparisons. Record any source/class support differences.
- [ ] Define model-selection and any threshold criteria using validation data only; never use public-test or external website results to tune.
- [ ] Approve architecture, augmentation, seed, and stopping rules at G5; stop if approved data or mappings are missing.
- [ ] Resolve the source-support blocker before E2-E4: only 2 PlantDoc training images survive conservative grouping, with missing class/source support. Generated proposals mark this as insufficient rather than silently running a misleading comparison.

**Deliverables:** approved experiment configurations and G5 record. **Acceptance:** every experiment can be traced to fixed input versions, pretrained weights, and selection rules.

## Phase 4: Execute E1-E4

**Inputs:** approved G5 configurations and public training/validation data only.

- [ ] **E1:** train EfficientNet-B0 on PlantVillage only as the controlled baseline.
- [ ] **E2:** train EfficientNet-B0 on PlantVillage + PlantDoc to measure source-diversity benefit.
- [ ] **E3:** train EfficientNet-B0 on combined data with augmentation for lighting, crop, blur, and background robustness.
- [ ] **E4:** train MobileNetV3-Small on combined data with augmentation as the smaller deployable-model comparison.
- [ ] Record dataset/manifest version, seed, hyperparameters, model configuration, execution time, checkpoint, and training history for each actual run in `experiment_registry.csv`.
- [ ] Mark unavailable runs/results `MISSING`; do not substitute illustrative metrics or claim training from configuration alone.

**Deliverables:** real checkpoints, histories, run registry, validation-based selection evidence. **Acceptance:** runs are traceable and comparable; all deviations and failures are documented.

## Phase 5: Freeze and Handoff (G6)

**Inputs:** validation-based selection record, frozen checkpoint, class order, deterministic preprocessing and prediction/threshold settings.

- [ ] Deliver frozen E1-E4 artifacts to [Engineer 3](engineer-3-plan.md) for public evaluation without using public-test findings to retune the reported models.
- [ ] Record the selected model and thresholds before external evaluation access; obtain the team's G6 release authorization.
- [ ] Supply artifact identifiers/checksums, class ordering, preprocessing/normalization, inference configuration, and limitations for E5.
- [ ] Keep the PlantWild v2 external set outside training, selection, threshold, and augmentation decisions. Use only a reviewed E5 release, never the entire candidate CSV, which includes quarantines. Any later development needs a new evaluation design; no detected match does not establish provenance independence.

**Deliverables:** signed freeze record and accepted evaluation handoff. **Acceptance:** Engineer 3 can reproduce inference from fixed artifacts; G6 authorizes one-time E5, and G7 remains pending actual result review.
## Final-project status (six-class subset, 2026-12-06)

The final course project ran on a smaller **six-class subset** (the diseases shared by PlantVillage, PlantDoc and PlantWild) instead of the full pipeline above. The unchecked items above still describe the full-dataset plan; this section records what was actually done for the submission.

| Item | Status | Evidence |
|---|---|---|
| Splits accepted | Done | Leakage-safe subset split, 0 violations (`results/data/split_summary.json`). Gate 1 review PASS (`docs/gate_reviews/gate1_data_and_training_config.md`) |
| Preprocessing | Done | EXIF orientation, RGB, aspect-preserving pad to 224, ImageNet normalisation (`src/plant_health/modeling.py`). Quality-flagged images (149) were kept on purpose |
| Training rules fixed before training | Done | `configs/final_experiments.json`: architectures, augmentation, seed 42, stopping, and the CV selection rule |
| E1–E4 trained | Done | `models/E#/best.pt` (not committed); `results/training/experiment_registry.csv` and `E#_history.csv` |
| 3-fold group CV and selection | Done | `results/cv/cv_metrics.csv`; `results/selection.json` selects E2, frozen 2026-12-06 04:01 +05:30 with checkpoint SHA-256. Gate 2 review PASS |
| Release for external evaluation | Done | Gate 3 review PASS (`docs/gate_reviews/gate3_external_release.md`) |

Contribution: Smriti Shikha (training setup, E1–E4, cross-validation and model selection). The runs were executed with an AI coding assistant; see the README's AI-assistance disclosure.
