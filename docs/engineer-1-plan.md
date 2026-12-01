# Engineer 1: Data Pipeline and Readiness

**Owner:** Engineer 1. **Priority:** primary implementation workstream. **Scope:** acquisition/registration (A1), inventory (A2), proposed label mapping (A3), quality/duplicates (A4), and split preparation (A5). Automated candidate preparation is executed on real data; named human G1-G4 decisions remain pending. See [handoff document](engineer-1-handoff.md) for approval semantics and activation. Code completion does not imply approved data readiness.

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
- [x] Import both actual acquisitions into the registry as pending approval, preserving source and license evidence without inventing human decisions.
- [x] Generate the detailed 56,883-image inventory and source/class counts: all images readable, original source partitions retained, acquired file coverage and checksums verified.
- [x] Retain official source papers and reference pages for PlantVillage, PlantDoc, and PlantWild, with citation metadata, source URLs, sizes, retrieval record, and verified SHA-256 values under `reports/source_references/`. Paper/image license distinctions are documented in the [license dossier](source-license-review.md); use approval remains pending.

**Deliverables:** `dataset_registry.csv`, `checksums.sha256`, `download_log.txt`, `image_inventory.csv`, `class_counts.csv`, retained source README and license files, source papers/citations (if applicable), and provenance evidence. **Acceptance:** G1 is recorded, inventory totals refer to actual acquired files (not published counts), and all required provenance sources are present and attributed.

## Phase 3: Shared Labels and Collection (A3, G2)

**Inputs:** inventory, source label definitions, proposed shared-class scope.

- [x] Generate proposals for all 66 source-label entries, retaining ambiguous and source-only entries for explicit review; no mapping auto-approved.
- [x] Generate review packet with `mapping_review.csv`: 13 clear PD equivalents, 15 ambiguous, 40 unmatched/source-only for explicit team review.
- [ ] Obtain team approval of exact mappings and exclusions at G2. Mark each label as `approved` or `excluded` with reviewed_by and evidence. Never auto-approve equivalence.
- [ ] Version approved mappings and record reviewer, decision, and rationale independently of proposals.
- [x] Prepare an explicit three-class candidate scope after conservative grouping/exclusions: apple scab, grape black rot, and tomato two-spotted spider mites. Source annotations remain inherited proposals; no disease diagnosis or human approval inferred.
- [x] Replace mandatory original smartphone collection with publisher-linked PlantWild v2 website data: pinned archive and source/license evidence verified; reproducible 300-image sample acquired.
- [x] Compare against all 56,883 public images; quarantine 32 exact/near-related matches, leaving 268 candidates across six proposed disease classes. Preserve original bytes and record sample seed, source folders, dimensions, and hashes.
- [ ] Review CC BY-NC-ND 4.0 use rights, class equivalence, grouping, and privacy; exclude uncertain labels and unsupported classes. The sample has no healthy classes and is not proven independent.
- [ ] Assign an external-evaluation custodian and keep candidates outside training, selection, tuning, and augmentation decisions until G6 release.

**Deliverables:** approved class list/mapping, exclusion rationale, external sample/audit and approved E5 release protocol. **Acceptance:** all retained classes have G2 decisions; coverage and provenance limitations remain explicit. See [website workflow](../README.md#conflict-resolution-and-website-evaluation).

## Phase 4: Quality and Leakage Controls (A4, G3)

**Inputs:** immutable originals, inventory, grouping metadata, approved class mapping.

- [x] Analyze all 56,883 images for readability, exact SHA-256 duplicates, perceptual near duplicates, blur, darkness, overexposure, small size, and aspect-ratio crop warnings (not definitive cropping detection). Record 6,608 duplicate-group memberships. The 18-worker run matched serial outputs byte-for-byte.
- [x] Generate review packet with `quality_decisions.csv` (all 56,883 images), `groups.csv` (plant/leaf grouping status), `source_license_review.csv` (license verification), and `approvals_proposed.json` (G1-G3 gate structure).
- [x] Join exact publisher lookup keys to full class-specific leaf IDs: 40,490 PlantVillage images matched; 13,815 PlantVillage and 2,578 PlantDoc images have missing or ambiguous grouping evidence.
- [x] Build the transitive leaf/duplicate graph audit and `boundary_conflicts.csv`: 148 conflicting source-partition components involving 13,716 images before exclusions/class selection; 1,263 duplicate groups overall.
- [x] Verify review files survive builder reruns unchanged, approval hashes match their actual inputs, and pending G1 prevents split output.
- [ ] Obtain team review and approval of quality dispositions at G3. Mark each image as `keep` or `exclude` with reviewed_by. Require reviewed grouping for every retained image; excluded images need no invented grouping decision, while any known links remain in the conservative transitive graph.
- [x] Apply authorized holdout-first exclusion policy: 148 original boundary-conflict components resolved; 13,942 quarantined images and 42,941 candidates; zero retained boundary/proposed-label conflicts. No labels or approvals guessed.
- [ ] Review generated exclusions and resolve missing groups before approved splitting; automation does not supply missing grouping evidence.
- [x] Execute the stricter candidate policy: missing PlantVillage leaf IDs excluded, missing PlantDoc IDs overgrouped by complete source class, flagged images excluded as proposals, and unresolved labels/components excluded. Result: 3,038 candidates; only 2 PlantDoc training images, explicitly blocking meaningful E2-E4 source comparisons.
- [x] Audit the external website sample against the full public collection; record all matches and quarantine related external components without backfilling. Final E5 release remains pending.

**Deliverables:** `quality_report.csv`, `duplicate_groups.csv`, approved exclusion decisions, grouping provenance. **Acceptance:** Engineer 1 signs G3; flags alone are not exclusions or approvals.

## Phase 5: Execute Splits and Handoff (A5, G4)

**Inputs:** G1-G3 evidence (team approvals), approved mapping, quality decisions, reliable leaf/plant and duplicate groups, fixed split configuration/seed.

- [x] Prepare split command and integration instructions. See [handoff document](engineer-1-handoff.md) for exact PowerShell command, approval semantics, and verification steps.
- [x] Generate and audit provisional candidate partitions: 2,055 train / 414 validation / 569 public test; no detected component crossings or original-source boundary violations. All labels remain review-only.
- [x] Implement checksum-bound activation via `scripts/finalize_data_handoff.py`; default readiness mode makes no changes. Execution requires a named human and explicit noncommercial/license-uncertainty/source-label/conservative-policy acceptance. Official split validation remains mandatory.
- [ ] After actual G1-G3 approvals in the review packet's `approvals_proposed.json`, execute the documented split command; retain original source partitions without silently folding source test images into training.
- [ ] Keep connected leaf/plant/duplicate groups in one partition. Resolve conflicts between original source boundaries and grouping requirements explicitly.
- [ ] Keep PlantWild v2 candidates in the separate `data/manifests/external/` contract, not public split inputs or the legacy `test_smartphone.csv` output.
- [ ] Record actual per-source/class counts, exclusions, missing classes, group isolation evidence, seed, and manifest versions. Do not fabricate coverage or balance.
- [ ] Obtain Engineer 1's G4 integrity approval and Engineer 2's explicit acceptance before preprocessing/training.

**Deliverables:** `train.csv`, `validation.csv`, `test_public.csv`, public split audit, separate external candidate/audit files and versioned handoff record. The public CLI's legacy `test_smartphone.csv` may remain empty; it is not the website set. **Acceptance:** G4 demonstrates no known exact/near-duplicate or plant/leaf group crosses partitions; Engineer 2 can resolve approved public inputs without external-evaluation exposure.

## Dependencies and Completion

**Current Status:** Automated candidate handoff, source-reference collection, release activation tooling, and Engineer 2 pre-training preparation are implemented and executed where approvals permit. Candidate pack covers 3,038 images; original reviews and human gates remain unchanged. Named G1-G3 approval and subsequent G4 acceptance are pending because no human reviewer was available.

**Review Packet Contents (data/manifests/review/):**
- `mapping_review.csv` — 66 source labels for G2 approval
- `quality_decisions.csv` — All 56,883 images for G3 disposition
- `groups.csv` — Plant/leaf grouping status for G3 confirmation
- `source_license_review.csv` — License terms for G1 verification
- `approvals_proposed.json` — Gate structure with pending hashes
- `review_summary.json` — Statistical summary
- `boundary_conflicts.csv` — Connected groups crossing original source partitions; review before splitting
- [HANDOFF.md](engineer-1-handoff.md) — Integration guide and split command

**Blocking:** Official split execution requires actual source approval, accepted label/exclusion/grouping policy, and G1-G3 input bindings. The conservative candidate is technically feasible but too restricted for a meaningful combined-source comparison; improving it requires genuine additional grouping evidence or an explicitly reviewed redesign, not invented singletons. Website label/license approval and G6 release remain separate. Original smartphone collection is no longer required. Code or proposals cannot grant human approvals.

- [ ] Hand off the approved data contract, mappings, exclusions, provenance, split artifacts, checksums, and G1-G4 records to [Engineer 2](engineer-2-plan.md).
- [ ] Hand off only protected holdout metadata/access rules to [Engineer 3](engineer-3-plan.md); release evaluation access at G6, not at code completion.
- [ ] Track blockers and owner decisions. Engineer 1 does not approve G5 training configuration, unlock G6 unilaterally, or certify G7 results.