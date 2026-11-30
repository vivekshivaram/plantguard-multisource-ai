# Data and Handoff Contract

This contract describes the implemented data pipeline and the later training/evaluation handoff. Fields become mandatory at the stage where their evidence exists; never fabricate approval, labels, licenses, hashes, or split assignments to fill an earlier-stage record. Training and evaluation artifacts below are planned, not generated.

## Artifact Boundaries

| Producer | Inputs | Required deliverables | Consumer and acceptance |
|---|---|---|---|
| Engineer 1 / A1 | Authorized sources and local data | `dataset_registry.csv`, archive `checksums.sha256`, `download_log.txt`, retained README/license/paper/citations | Inventory; G1 provenance and license decision |
| Engineer 1 / A2 | Untouched raw files | `image_inventory.csv`, `class_counts.csv` | Label/quality review; actual files enumerated |
| Engineer 1 / A3 | Inventory and source labels | `label_mapping_proposed.csv`, `unmatched_labels.csv`, separately versioned approved mapping | Split preparation; G2 team approval |
| Engineer 1 / A4 | Inventory and grouping evidence | `quality_report.csv`, `duplicate_groups.csv`, reviewed dispositions | Split preparation; G3 approval |
| Engineer 1 / A5 | Approved mapping/dispositions and groups | `train.csv`, `validation.csv`, `test_public.csv`, protected `test_smartphone.csv`, split audit | Engineer 2; G4 integrity approval and acceptance |
| Engineer 2 / A6 | Accepted public manifests | Processed-image manifest, derivatives, `preprocessing_config.json` | Training; counts/identities/splits reconcile |
| Engineer 2 / A7 | G5 configuration and public train/validation | Checkpoints, histories, `experiment_registry.csv`, freeze record | Engineer 3; public evaluation and G6-controlled E5 |
| Engineer 3 / A8-A10 | Frozen artifacts and authorized evaluation data | Actual predictions, `metrics.csv`, confusion matrices, error/Grad-CAM galleries, reviewed report | Team; G7 result approval |

## Image Identity and Required Fields

Use stable, project-unique `image_id` values. Paths must resolve to the intended artifact root; record that root and avoid committing machine-specific personal paths. Preserve original provenance even after mapping or preprocessing.

| Field | Required meaning |
|---|---|
| `image_id` | Stable unique project image ID |
| `source` | `plantvillage`, `plantdoc`, or `smartphone` |
| `original_path` | Path to untouched source image |
| `crop_original`, `disease_original` | Components of a source label with the explicit PlantVillage `___` separator; otherwise blank pending human interpretation, with the exact folder label preserved in `original_label` |
| `standard_label` | Human-approved shared crop-disease label; unresolved candidates cannot enter approved splits |
| `plant_group_id` | Related leaf/plant identifier with source-scoped uniqueness and recorded grouping evidence |
| `source_split` | Original dataset partition, when supplied; never silently overwrite |
| `project_split` | `train`, `validation`, `test_public`, or `test_smartphone`, assigned only by approved split preparation |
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
- Groups: `image_id,source,plant_group_id,group_status,reviewed_by,evidence`. Each retained public image needs `grouped` with a group identifier or an explicitly reviewed `singleton` with a blank identifier. Missing metadata is not implicit singleton approval.
- Quality decisions: `image_id,decision,reviewed_by,reason`. Decide every inventoried image as `keep` or `exclude`; unreadable images cannot be retained.
- Smartphone metadata: use the collection fields below, with `review_status=approved`, `label_confidence=high`, and a retained public class for every included image.

[configs/approvals.json](../configs/approvals.json) starts with G1-G3 pending. Each gate requires `status=approved`, a reviewer, review date, evidence reference, and matching `input_sha256` values: G1 binds `registry`, G2 binds `mappings`, and G3 binds `quality` and `decisions`. Compute hashes only after review inputs are finalized, for example with PowerShell `Get-FileHash -Algorithm SHA256`. Approval dates and rationale must reflect actual human decisions. G4 acceptance is a separate human handoff, not automatically granted by `split` or `preprocess`.

Split outputs live in `data/manifests/splits`, including `split_report.json`. Preserve the quality report's `.meta.json` companion and generated duplicate memberships; the split command validates their provenance. Connected perceptual matches are conservative grouping constraints, not automatic exclusions. Record questionable links for review rather than silently editing generated duplicate records.

The original source `train` partition may be divided between project training and validation, but never reassigned to public evaluation. Supplied test boundaries remain fixed. Allocation requires each retained class in all three public partitions and fails when the constraints cannot be satisfied; requested ratios may be approximate at group level.

## Smartphone Collection Record

Each original smartphone image requires the following metadata, joined by `image_id`:

`image_id`, `file_name`, `standard_label`, `crop`, `disease`, `healthy_or_diseased`, `collector`, `capture_date`, `phone_model`, `location_type`, `plant_group_id`, `label_confidence`, `consent_source`, `notes`, `review_status`.

- Approve the exact shared classes at G2 before collection. Target approximately 150-300 originals, ideally 30-50 per retained class, including healthy and diseased leaves; record feasibility and coverage gaps.
- Capture several plants/leaves and vary lighting, distance, angle, background, phone model, orientation, leaf size, and partial occlusion.
- Preserve originals; no filters, sharpening, background removal, or social-media compression.
- Review or exclude uncertain disease labels; do not infer approval from confidence scores or guess from appearance alone.
- Avoid faces, house numbers, plates, GPS coordinates, and other personal information. Use pseudonymous collector identifiers; inspect metadata under authorized custody. Keep private originals protected and use approved sanitized derivatives when sharing is necessary.
- Record who holds the sealed set and who may perform provenance/label/quality review. Such review does not authorize model-development access.

## Split and Holdout Invariants

- Preserve PlantVillage leaf grouping metadata or documented group-aware 80/20 boundaries. Missing reliable grouping is a blocker to a leakage-free claim; do not treat every image as independent by default.
- Retain PlantDoc's original train/test provenance. Document partition policy and resolve source-split/group conflicts explicitly; never silently move original test images into training.
- Combine related leaf/plant and approved exact/near-duplicate links transitively across sources. No connected group may cross project partitions. Review perceptual matches before treating them as confirmed duplicates.
- Keep smartphone images entirely in `test_smartphone`. Public/smartphone overlap must be resolved and recorded before claiming independent evaluation.
- Record seed, ratios, algorithm/configuration, dataset/mapping/grouping versions, per-source/class counts, exclusions, and isolation evidence. G4 requires Engineer 1 approval and Engineer 2 acceptance of actual outputs.
- Keep public test data out of model/threshold selection. Smartphone data must also stay out of training, validation, augmentation decisions, and all tuning.
- G6 requires a frozen model, thresholds, class ordering, and deterministic preprocessing before holdout release. E5 is a one-time independent evaluation, not a repeated development benchmark.

## Derivatives and Run Evidence

Implemented preprocessing preserves every input column and adds `processed_path` and `size`. It writes a `preprocessing_config.json` alongside the derivatives, verifies source SHA256 values, and aborts on errors rather than silently dropping records. A write failure may leave partial outputs; retain the failure evidence and choose clean destinations before retrying. Outputs are 224 x 224 RGB PNGs with centered padding and preserved aspect ratio. ImageNet normalization is recorded for later tensor processing, not applied to the saved pixels. Stochastic augmentation remains training-only future work. No transformation may overwrite originals. Smartphone preprocessing is rejected until a separate frozen evaluation workflow is implemented.

Each experiment records its ID, source selection, dataset/manifest version, seed, hyperparameters, architecture/weight version, preprocessing/augmentation configuration, stopping rules, execution time, checkpoint, and history. Evaluation retains prediction-level evidence and reports accuracy, macro F1, balanced accuracy, per-class precision/recall, class support, confusion matrices, and separate source results. Define handling for unsupported classes and undefined metrics; use `MISSING` for unavailable results, never synthetic substitutes.

Every handoff records producer, accepting owner, date, artifact versions/checksums, gate decisions, unresolved blockers, and authorized storage/access location. Large or private artifacts remain outside Git but must be durably retained. See the [master gates](../Plan%20Plan.md) and the [Engineer 1](engineer-1-plan.md), [Engineer 2](engineer-2-plan.md), and [Engineer 3](engineer-3-plan.md) checklists.