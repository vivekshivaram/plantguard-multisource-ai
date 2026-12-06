# Data and Handoff Contract

This contract describes the implemented data pipeline and the later training/evaluation handoff. Fields become mandatory at the stage where their evidence exists; never fabricate approval, labels, licenses, hashes, or split assignments to fill an earlier-stage record. Training and evaluation artifacts below are planned, not generated.

## Artifact Boundaries

| Producer | Inputs | Required deliverables | Consumer and acceptance |
|---|---|---|---|
| Engineer 1 / A1 | Authorized sources and local data | `dataset_registry.csv`, archive `checksums.sha256`, `download_log.txt`, retained README/license/paper/citations | Inventory; G1 provenance and license decision |
| Engineer 1 / A2 | Untouched raw files | `image_inventory.csv`, `class_counts.csv` | Label/quality review; actual files enumerated |
| Engineer 1 / A3 | Inventory and source labels | `label_mapping_proposed.csv`, `unmatched_labels.csv`, separately versioned approved mapping | Split preparation; G2 team approval |
| Engineer 1 / A4 | Inventory and grouping evidence | `quality_report.csv`, `duplicate_groups.csv`, reviewed dispositions | Split preparation; G3 approval |
| Engineer 1 / A5 | Approved mapping/dispositions and groups | `train.csv`, `validation.csv`, `test_public.csv`, split audit; separate website candidate/audit files | Engineer 2; G4 public split acceptance; Engineer 3 receives external evaluation release at G6 |
| Engineer 2 / A6 | Accepted public manifests | Processed-image manifest, derivatives, `preprocessing_config.json` | Training; counts/identities/splits reconcile |
| Engineer 2 / A7 | G5 configuration and public train/validation | Checkpoints, histories, `experiment_registry.csv`, freeze record | Engineer 3; public evaluation and G6-controlled E5 |
| Engineer 3 / A8-A10 | Frozen artifacts and authorized evaluation data | Actual predictions, `metrics.csv`, confusion matrices, error/Grad-CAM galleries, reviewed report | Team; G7 result approval |

## Image Identity and Required Fields

Use stable, project-unique `image_id` values. Paths must resolve to the intended artifact root; record that root and avoid committing machine-specific personal paths. Preserve original provenance even after mapping or preprocessing.

| Field | Required meaning |
|---|---|
| `image_id` | Stable unique project image ID |
| `source` | Public pipeline: `plantvillage` or `plantdoc`; separate external manifest: `plantwild_v2`. `smartphone` is legacy optional support, not a required collection. |
| `original_path` | Path to untouched source image |
| `crop_original`, `disease_original` | Components of a source label with the explicit PlantVillage `___` separator; otherwise blank pending human interpretation, with the exact folder label preserved in `original_label` |
| `standard_label` | Human-approved shared crop-disease label; unresolved candidates cannot enter approved splits |
| `plant_group_id` | Related leaf/plant identifier with source-scoped uniqueness and recorded grouping evidence |
| `source_split` | Original dataset partition, when supplied; never silently overwrite |
| `project_split` | Approved public splits: `train`, `validation`, `test_public`; website candidate intent: `test_external`, not final release approval. Legacy `test_smartphone` is optional and is never the website set. |
| `width`, `height`, `channels` | Decoded image properties; unreadable files carry a failure record, not invented properties |
| `sha256` | Exact file-content hash |
| `phash` | Perceptual hash, with algorithm/version and comparison threshold recorded in configuration |
| `quality_flags` | Recorded blur, dark, overexposed, corrupt, small, cropped, or other documented flags |
| `label_status` | `approved`, `review`, or `excluded` |
| `license` | Applicable verified license or an explicit unresolved value pending G1 |
| `source_url` | Original dataset source/provenance |

Inventory additionally records file format, byte size, readability/error, and class counts by source. Quality flags are proposals, not deletion instructions. Keep label decisions separate from quality dispositions; retain their dated approval evidence and checksummed versions.

PlantDoc folder names do not supply a structured crop/disease separator. Inventory therefore preserves the complete source name without inventing component fields. Review its crop/disease interpretation through the mapping workflow before approval; unresolved components are a documented metadata limitation, not missing image provenance.

## Review Inputs

The versioned CSV headers under [data/templates](../data/templates) define the editable input schemas:

- Mapping: `source,original_label,standard_label,label_status,reviewed_by,notes`. Decide every public source label as `approved` or `excluded`. Approved classes must occur in both public sources; generated proposals remain `review`.
- Groups: `image_id,source,plant_group_id,group_status,reviewed_by,evidence`. Each retained public image needs `grouped` with a group identifier or an explicitly reviewed `singleton` with a blank identifier. Excluded images need no invented grouping review, but existing nonblank group links remain conservative transitive constraints. Missing metadata is not implicit singleton approval.
- Quality decisions: `image_id,decision,reviewed_by,reason`. Decide every inventoried image as `keep` or `exclude`; unreadable images cannot be retained.
- External website candidates: use the separate contract below; publisher labels are proposals, and quarantined rows cannot enter an E5 release. Original smartphone collection is no longer required.

[configs/approvals.json](../configs/approvals.json) starts with G1-G3 pending. Each gate requires `status=approved`, a reviewer, review date, evidence reference, and matching `input_sha256` values: G1 binds `registry`, G2 binds `mappings`, and G3 binds `quality` and `decisions`. Compute hashes only after review inputs are finalized, for example with PowerShell `Get-FileHash -Algorithm SHA256`. Approval dates and rationale must reflect actual human decisions. G4 acceptance is a separate human handoff, not automatically granted by `split` or `preprocess`.

Split outputs live in `data/manifests/splits`, including `split_report.json`. Preserve the quality report's `.meta.json` companion and generated duplicate memberships; the split command validates their provenance. Connected perceptual matches are conservative grouping constraints, not automatic exclusions. Record questionable links for review rather than silently editing generated duplicate records.

The original source `train` partition may be divided between project training and validation, but never reassigned to public evaluation. Supplied test boundaries remain fixed. Allocation requires each retained class in all three public partitions and fails when the constraints cannot be satisfied; requested ratios may be approximate at group level.

## Website Evaluation Record

The website sample replaces the original smartphone collection requirement. It remains separate from public inventory, source registration, splitting, and preprocessing. `scripts/download_external_evaluation.py` preserves publisher-linked PlantWild v2 evidence and its checksum-verified pinned archive, then samples unmodified originals deterministically (seed 42, 50 per proposed class). No sample identity depends on model outputs; quarantines are not backfilled.

Artifacts in `data/manifests/external/`:

- `test_external_candidates.csv`: all 300 sampled identities, **including quarantines**; never use the entire CSV for evaluation. Includes core manifest fields plus `archive_member`, `publisher_url`, `license_url`, `label_evidence`, `component_id`, `overlap_status`, `quarantine_reason`, and `eligibility`. `standard_label` is a proposal while `label_status=review`. `crop_original` and `disease_original` are explicit folder-name components, not independent diagnosis evidence. A blank `plant_group_id` means unknown, not singleton. `component_id` only represents detected sample duplicate relationships.
- `overlap_matches.csv`: `external_image_id,public_image_id,match_type,distance`, including exact SHA-256 and DCT pHash matches at Hamming distance <=6 against all 56,883 public images, even excluded ones. External duplicate links propagate quarantine transitively, and incompatible proposed labels within an external component trigger quarantine.
- `external_evaluation_report.json`: pinned revision/archive SHA-256, source-folder class proposals, sampling configuration, public-quality SHA-256, output digests, counts, and explicit pending-release/independence limitations. Reruns verify existing identities and output/original checksums; edited artifacts fail rather than being overwritten.

Current outcome: 32 quarantined images, 268 candidates with no detected public match; six disease classes and no healthy class. This screening does not prove independent web provenance or verified diagnoses. The publisher declares **CC BY-NC-ND 4.0**; obtain an explicit use/attribution decision, retain unmodified originals, and do not assume commercial-use or adaptation-redistribution rights.

A future reviewed, checksummed E5 release must exclude `overlap_status=quarantine`, require approved class mappings and use rights, retain only the model's supported approved classes, record reviewer/date and remaining quality/grouping/coverage limitations, and bind to the frozen checkpoint/preprocessing configuration before G6-authorized execution. No E5 release or model metrics currently exist. Keep candidates outside all development; the public preprocessing CLI rejects their source. Legacy smartphone metadata/output support is backward-compatible only, not a substitute name for website data.

## Authorized Conflict Resolution

`scripts/resolve_data_conflicts.py` applies `holdout_first_v1` to the complete transitive public leaf/duplicate graph without moving source partitions or modifying raw files or existing reviews. It preserves preexisting exclusions, excludes development members where a component contains original test images, and quarantines retained components containing incompatible proposed canonical labels rather than choosing a diagnosis. Missing grouping evidence remains unresolved.

Outputs under `data/manifests/resolution/` are the full-image `resolution.csv`, generated `quality_decisions_resolved.csv`, and checksummed `resolution_report.json`. Actual results: 148 original boundary-conflict components resolved; 13,942 quarantined images; 42,941 retained candidates; zero retained boundary/proposed-label conflicts. Automated exclusions identify `automated:holdout_first_v1`, not a human approver. Human G1-G4 approvals are unchanged. Preserve these generated artifacts; finalize reviewed decisions in a separately versioned copy and bind G3 to that exact file, not stale original-review hashes.

## Split and Holdout Invariants

- Preserve PlantVillage leaf grouping metadata or documented group-aware 80/20 boundaries. Missing reliable grouping is a blocker to a leakage-free claim; do not treat every image as independent by default.
- Retain PlantDoc's original train/test provenance. Document partition policy and resolve source-split/group conflicts explicitly; never silently move original test images into training.
- Combine related leaf/plant and approved exact/near-duplicate links transitively across sources. No connected group may cross project partitions. Review perceptual matches before treating them as confirmed duplicates.
- Keep website candidates entirely outside public split inputs and development. Quarantine detected public/external overlaps, preserve exclusions and source evidence, and disclose that no detected match does not establish independence. Legacy smartphone inputs, if ever separately authorized, still belong only in `test_smartphone`.
- Record seed, ratios, algorithm/configuration, dataset/mapping/grouping versions, per-source/class counts, exclusions, and isolation evidence. G4 requires Engineer 1 approval and Engineer 2 acceptance of actual outputs.
- Keep public test data and external website data out of model/threshold selection, augmentation decisions, and all tuning.
- G6 requires a frozen model, thresholds, class ordering, and deterministic preprocessing before evaluation release. E5 is a one-time separate-source evaluation, not a repeated development benchmark or a proven independence claim.

## Derivatives and Run Evidence

### Candidate Handoff and Production Activation

`scripts/prepare_data_handoff.py` writes immutable review-only artifacts under `data/manifests/handoff_candidate/`. The report binds all upstream files and every generated CSV to SHA-256. Candidate manifests carry `label_status=review` and `eligibility=candidate_not_approved`; their `project_split` indicates provisional intent only. They are rejected by production preprocessing and training datasets. No image or approval file is overwritten.

The conservative policy excludes missing PlantVillage groups, proposes whole-source-class PlantDoc cohorts for missing groups, excludes quality flags conservatively without asserting confirmed defects, preserves full transitive duplicate/group constraints, protects original test boundaries, and excludes unsupported/inconsistent classes. Current candidate: 3,038 images, three classes, 2,055/414/569 train/validation/public-test intent. This is a stricter scope than the 42,941 conflict-only candidates. Only two PlantDoc training images survive, preventing a meaningful E2-E4 source-comparison claim.

`scripts/finalize_data_handoff.py` defaults to checksum-verifying readiness only. `--execute` requires a real named human and explicit noncommercial, license-uncertainty, inherited-source-label, and conservative-policy acceptance. It creates a distinct versioned release with approved input snapshots, named sign-off, matching G1-G3 bindings, and official `split()` output. It does not grant G4 or G5. Its `g4_acceptance.json` requires `status=approved`, `engineer1_reviewed_by`, `engineer2_accepted_by`, `reviewed_at`, `evidence`, and the actual `split_report_sha256` after the human handoff review.

`scripts/prepare_pretraining.py` audits candidate identities/content/group/source boundaries without training, loading external evaluation images, or releasing production loaders. It writes class order, per-source/class counts, proposed experiment-specific training-only class weights, and machine/model-forward evidence. Its synthetic forward checks use random model initialization, not pretrained weights, actual image predictions, or measured accuracy. The proposed E1-E4 settings live in [configs/pretraining.json](../configs/pretraining.json).

`plant_health.training.build_loaders` checks named G4 acceptance, G1-G3 bindings, and approved split/input digests before constructing public train/validation loaders. Dataset records require approved labels, safe public-source paths, supported classes, and original SHA-256 verification on access. Augmentation and inverse-frequency class weights are train-only. `build_model(..., pretrained=False)` does not download weights; actual training and G5 approval are later work.

### Processed Artifacts

Implemented preprocessing preserves every input column and adds `processed_path` and `size`. It writes a `preprocessing_config.json` alongside the derivatives, verifies source SHA256 values, and aborts on errors rather than silently dropping records. A write failure may leave partial outputs; retain the failure evidence and choose clean destinations before retrying. Outputs are 224 x 224 RGB PNGs with centered padding and preserved aspect ratio. ImageNet normalization is recorded for later tensor processing, not applied to the saved pixels. Stochastic augmentation is implemented only in the gated training loader and has not run in production. No transformation may overwrite originals. Nonpublic sources, including PlantWild v2, are rejected until a separate authorized frozen evaluation workflow is implemented.

Each experiment records its ID, source selection, dataset/manifest version, seed, hyperparameters, architecture/weight version, preprocessing/augmentation configuration, stopping rules, execution time, checkpoint, and history. Evaluation retains prediction-level evidence and reports accuracy, macro F1, balanced accuracy, per-class precision/recall, class support, confusion matrices, and separate source results. Define handling for unsupported classes and undefined metrics; use `MISSING` for unavailable results, never synthetic substitutes.

Every handoff records producer, accepting owner, date, artifact versions/checksums, gate decisions, unresolved blockers, and authorized storage/access location. Large or private artifacts remain outside Git but must be durably retained. See the [master gates](../Plan%20Plan.md) and the [Engineer 1](engineer-1-plan.md), [Engineer 2](engineer-2-plan.md), and [Engineer 3](engineer-3-plan.md) checklists.
## Six-Class Subset (Final Course Project)

The final course project uses a separate, smaller manifest set under `data/manifests/subset/`, built by `scripts/subset_download.py` and `scripts/subset_split.py`. The full-dataset contract above is not changed.

- **Classes:** the six diseases shared by all three sources, with PlantVillage names as the standard labels (`src/plant_health/subset_data.py: CLASSES`).
- **Pinned sources:** PlantVillage HF revision `9e97599868962bd0079b8db4b7f1efa9185fa1e7` and PlantDoc commit `5467f6012d78d1c446145d5f582da6096f852ae8`. Each file is CRC/Git-hash verified; provenance is in `data/raw/subset/*/provenance/files.csv`.
- **Grouping:** PlantVillage leaf IDs, plus exact (SHA-256) and near-duplicate (pHash Hamming ≤ 6) links across sources, merged with union-find.
- **Exclusions:**
  - `plantvillage_missing_leaf_id` (990)
  - `duplicate_group_label_conflict` (175)
  - `duplicate_of_test_image` (37), resolved holdout-first
- **Splits:**
  - original test partitions → `test_public`
  - remaining groups → train/validation (~85/15) and 3 CV folds, stratified by (source, class)
- **Quality-flagged images are kept.** The 149 images flagged dark, blurry, small, over-exposed, grayscale or possible-crop remain in every split. Field photos are imperfect, and removing them would make evaluation unrealistically easy. Flags remain in `quality_flags` for analysis.
- **PlantWild:** the 268 non-quarantined candidates from the reviewed sample are scored once by `scripts/evaluate_models.py --external`. Originals and resized caches stay under ignored `data/` paths, and only aggregate CSV/JSON results and confusion-matrix figures are written to `results/`.
