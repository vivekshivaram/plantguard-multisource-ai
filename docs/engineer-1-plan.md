# Engineer 1: Data Pipeline and Readiness

**Owner:** Engineer 1. **Priority:** primary implementation workstream. **Scope:** acquisition/registration (A1), inventory (A2), proposed label mapping (A3), quality/duplicates (A4), and split preparation (A5). Phase 1 is implemented and verified on temporary synthetic data; operational phases remain pending. Code completion does not imply data readiness.

## Phase 1: Implement the Pipeline

**Inputs:** [master plan](../Plan%20Plan.md), [data contract](data-contract.md), approved source registry requirements, system Python 3.11.5.

- [x] Implement and integrate `python -m plant_health` with `init`, `register`, `inventory`, `propose-labels`, `quality`, and `split`; coordinate the `preprocess` boundary with Engineer 2.
- [x] Expose argparse help with actual flags, schema expectations, output paths, and failure conditions; provide integration details for the README.
- [x] Keep raw images immutable; require explicit reviewed decisions instead of inferring approval from generated proposals.
- [x] Reject or block downstream work when mandatory inputs, approved mappings, or reliable grouping evidence are missing.
- [x] Record implementation checks separately from operational runs. No test files or CI test jobs added.

**Deliverables:** implemented CLI, versioned configurations/templates, documented schemas and command help. **Acceptance:** the integrating owner verifies supported commands and reconciles the contract with actual outputs; no dataset-completion claim follows from this acceptance.

## Phase 2: Acquire, Register, and Inventory (A1-A2, G1)

**Inputs:** approved public sources, authorized local destinations, source licenses and attribution requirements.

**Completed (acquisition and local inventory):**
- [x] PlantVillage and PlantDoc datasets successfully downloaded and verified from upstream.
- [x] Verified counts: PlantVillage 54,305 images (43,596 train / 10,709 test) across 38 disease classes; PlantDoc 2,578 images (2,342 train / 236 test) across 28 classes. These pinned counts supersede published dataset sizes.
- [x] Acquisition logs and provenance metadata retained under `data/raw/*/provenance/`.
- [x] Local inventories generated for both sources.

**Pending (not yet completed):**
- [ ] G1 source verification decision: Review official sources for permitted use, redistribution, and attribution terms; record Engineer 1's formal G1 decision for each source. Do not scrape unapproved websites.
- [ ] License review and formal approval: Identify, document, and obtain human sign-off on license terms. Mark unknown or pending licenses explicitly unresolved; do not assume broad rights.
- [ ] Formal dataset registration: Register actual locally-acquired datasets in the pipeline system without claiming registration performed the download.
- [ ] Detailed image inventory: Itemize every image with provenance, original labels, dimensions, channels, format, file size, readability assessment, original source split, and storage location. Record class counts by source.
- [ ] Provenance source papers and citations: Obtain and preserve published source papers, official README files, and academic citations. Acquisition of datasets alone does not constitute acquisition of their published provenance documents; collect and document separately if required by attribution or approval processes.

**Deliverables:** `dataset_registry.csv`, `checksums.sha256`, `download_log.txt`, `image_inventory.csv`, `class_counts.csv`, retained source README and license files, source papers/citations (if applicable), and provenance evidence. **Acceptance:** G1 is recorded, inventory totals refer to actual acquired files (not published counts), and all required provenance sources are present and attributed.

## Phase 3: Shared Labels and Collection (A3, G2)

**Inputs:** inventory, source label definitions, proposed shared-class scope.

- [ ] Propose normalized crop-disease mappings and identify ambiguous, unsupported, and source-specific classes.
- [ ] Deliver `label_mapping_proposed.csv` and `unmatched_labels.csv`; obtain team approval of exact mappings and exclusions at G2. Never auto-approve equivalence.
- [ ] Version approved mappings and record reviewer, decision, and rationale independently of proposals.
- [ ] After G2, coordinate 150-300 original smartphone images, ideally 30-50 per retained class, subject to the approved scope and collection feasibility.
- [ ] Require multiple plants/leaves, plant groups, capture diversity, privacy safeguards, and complete smartphone metadata. Review or exclude uncertain disease labels; never guess them from appearance alone.
- [ ] Assign an authorized holdout custodian and seal smartphone images against training, selection, tuning, and augmentation decisions.

**Deliverables:** approved class list/mapping, exclusion rationale, collection instructions, protected smartphone metadata. **Acceptance:** all retained classes have G2 decisions; collection gaps remain explicit rather than being filled with unsupported labels.

## Phase 4: Quality and Leakage Controls (A4, G3)

**Inputs:** immutable originals, inventory, grouping metadata, approved class mapping.

- [ ] Flag unreadable/corrupt files, exact SHA-256 duplicates, perceptual near duplicates, blur, darkness, overexposure, small size, and heavy cropping.
- [ ] Review proposed near-duplicate links and quality exclusions; record G3 dispositions for every proposed removal. Preserve originals.
- [ ] Build transitive grouping constraints across sources, related leaves/plants, and reviewed duplicate links. Resolve missing or contradictory group evidence before splitting.
- [ ] Detect overlap with the independent smartphone collection under authorized custody; resolve contamination without exposing holdout content for model development.

**Deliverables:** `quality_report.csv`, `duplicate_groups.csv`, approved exclusion decisions, grouping provenance. **Acceptance:** Engineer 1 signs G3; flags alone are not exclusions or approvals.

## Phase 5: Execute Splits and Handoff (A5, G4)

**Inputs:** G1-G3 evidence, approved mapping, quality decisions, reliable leaf/plant and duplicate groups, fixed split configuration/seed.

- [ ] Generate source-aware, class-aware where feasible, group-aware manifests; retain original source splits and document any necessary departures without silently folding source test images into training.
- [ ] Keep connected leaf/plant/duplicate groups in one partition. Resolve conflicts between original source boundaries and grouping requirements explicitly.
- [ ] Keep all smartphone records in `test_smartphone`, outside public training, validation, and model selection.
- [ ] Record actual per-source/class counts, exclusions, missing classes, group isolation evidence, seed, and manifest versions. Do not fabricate coverage or balance.
- [ ] Obtain Engineer 1's G4 integrity approval and Engineer 2's explicit acceptance before preprocessing/training.

**Deliverables:** `train.csv`, `validation.csv`, `test_public.csv`, protected `test_smartphone.csv`, split audit and versioned handoff record. **Acceptance:** G4 demonstrates no known exact/near-duplicate or plant/leaf group crosses partitions; Engineer 2 can resolve approved public inputs without holdout exposure.

## Dependencies and Completion

- [ ] Hand off the approved data contract, mappings, exclusions, provenance, split artifacts, checksums, and G1-G4 records to [Engineer 2](engineer-2-plan.md).
- [ ] Hand off only protected holdout metadata/access rules to [Engineer 3](engineer-3-plan.md); release evaluation access at G6, not at code completion.
- [ ] Track blockers and owner decisions. Engineer 1 does not approve G5 training configuration, unlock G6 unilaterally, or certify G7 results.