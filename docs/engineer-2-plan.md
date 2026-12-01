# Engineer 2: Preprocessing and Model Development

**Owner:** Engineer 2. **Current scope:** limited preprocessing assistance to Engineer 1, implemented and verified with temporary synthetic images. **Later scope:** training E1-E4 after the approved data handoff. Code and operational deliverables are tracked separately; real-data processing and training remain pending.

## Phase 1: Preprocessing Assistance (A6)

**Inputs:** [data contract](data-contract.md), Engineer 1's manifest interfaces, system Python 3.11.5. Interface work may precede G4; production preprocessing may not.

- [x] Implement the `preprocess` interface with the pipeline owner and publish actual command help, accepted schema, and output paths for integration.
- [x] Implement 224 x 224 derivatives with aspect-preserving padding, EXIF-corrected RGB, and LANCZOS interpolation; verify with temporary sample images.
- [x] Preserve originals and carry manifest identity/provenance forward with SHA256 verification.
- [x] Record ImageNet normalization information for later tensor processing; do not bake normalization into saved pixels.
- [x] Keep implemented transforms deterministic; defer stochastic augmentation to training.
- [x] Reject nonpublic inputs, including PlantWild v2 website candidates, in this development pipeline; defer authorized external evaluation processing to the frozen workflow. Original smartphone collection is no longer required.
- [x] Record implementation verification separately from actual preprocessing execution. No test files or CI test jobs added.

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

- [ ] Specify EfficientNet-B0 and MobileNetV3-Small weight versions, architecture configuration, optimization, stopping rules, random seed, and available compute.
- [ ] Confirm the recorded resize and normalization recipe is compatible with the selected official weight versions.
- [ ] Define training-only rotation, cropping, lighting, blur, and background variation; document valid label-preserving ranges.
- [ ] Use compatible held-out public partitions and the same retained label space for comparisons. Record any source/class support differences.
- [ ] Define model-selection and any threshold criteria using validation data only; never use public-test or external website results to tune.
- [ ] Approve architecture, augmentation, seed, and stopping rules at G5; stop if approved data or mappings are missing.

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