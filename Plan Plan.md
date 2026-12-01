# Plant Health Screening: Master Delivery Plan

**Purpose:** Combine controlled and real-world plant-leaf images, train robust classifiers, and evaluate the frozen final model on a separate website-sourced dataset. Original smartphone photography is no longer required; website provenance independence is not assumed.

**Current priority:** obtain named review of Engineer 1's executed conservative candidate handoff and address its limited combined-source training support. The candidate contains 3,038 images across three classes, but only two PlantDoc training images; a meaningful E2-E4 source comparison needs additional grouping evidence or an explicitly reviewed redesign. Engineer 2's limited pre-training configuration, gated loaders/model setup, real candidate audit, and synthetic CUDA architecture checks are prepared. Human G1-G5 approvals, official release execution, production preprocessing/training, and Engineer 3 evaluation/reporting remain pending. No approval or measured performance is inferred from machine checks.

Use the existing system Python 3.11.5 without a virtual environment. This setup scope excludes tests, CI test jobs, and Git initialization/commits. See the [README](README.md) for command discovery and the overall delivery checklist.

## 1. Scope and Success Criteria

- **Primary task:** Classify crop-disease combinations using PlantVillage and Cropped PlantDoc, then evaluate on reviewed PlantWild v2 website images outside training.
- **Research question:** Does combined-source training improve performance on a separately sourced, overlap-screened website evaluation set compared with PlantVillage-only training? Report shared-web-source and class-coverage limitations.
- **Primary metrics:** Macro F1-score, balanced accuracy, per-class recall, confusion matrix, and source-specific performance.
- **Guardrail:** This is professional screening support, not an agricultural diagnosis service. Predictions require qualified review before operational decisions.

## 2. Data to Download or Collect

Published counts below describe the source datasets, not verified local inventory or retained shared-class counts. Verify versions, availability, licenses, and attribution before use.

| Data item | Priority | What to obtain | Source | Use |
|---|---|---|---|---|
| PlantVillage color images | Required | 54,306 RGB images covering 14 crop species and 26 diseases. Download the color configuration and retain the original labels. | [PlantVillage repository](https://github.com/spMohanty/PlantVillage-Dataset) | Baseline training and controlled-domain data |
| PlantVillage leaf grouping/splits | Required | Download `leaf_grouping` metadata or use the provided group-aware 80/20 split. | [PlantVillage on Hugging Face](https://huggingface.co/datasets/mohanty/PlantVillage) | Prevent related views of the same leaf from crossing splits |
| Cropped PlantDoc classification dataset | Required | Download train/test image folders, README, and license. Contains 2,598 samples across 13 plant species and up to 17 disease classes. | [PlantDoc classification dataset](https://github.com/pratikkayal/PlantDoc-Dataset) | Real-world backgrounds and cross-source training |
| PlantDoc detection annotations | Optional | Download `TRAIN`, `TEST`, `train_labels.csv`, and `test_labels.csv`. | [PlantDoc object-detection dataset](https://github.com/pratikkayal/PlantDoc-Object-Detection-Dataset) | Optional leaf localization or cropping experiment |
| Website evaluation images | Required | Fixed sample of 300 unmodified PlantWild v2 images across six proposed disease classes; 32 overlap quarantines, 268 candidates pending label/license review. No healthy classes included. | [Publisher-linked PlantWild](https://tqwei05.github.io/PlantWild/) / [official archive](https://huggingface.co/datasets/uqtwei2/PlantWild) | Separate final evaluation; never training or tuning |
| Dataset papers and licenses | Required | Save each dataset's README, license, paper, and citation information. | Dataset sources above | Reproducibility, attribution, and legal use |
| Pretrained model weights | Required | Official ImageNet-pretrained EfficientNet-B0 and MobileNetV3-Small weights. | PyTorch `torchvision` or TensorFlow/Keras official packages | Transfer-learning initialization |

## 3. Phased Workstreams and Handoffs

| Owner and checklist | Responsibilities | Accepted handoff |
|---|---|---|
| [Engineer 1](docs/engineer-1-plan.md) | A1 acquisition/registration, A2 inventory, A3 proposed labels, A4 quality/duplicates, A5 splits | G1-G4 evidence, approved mapping/exclusions, versioned source-aware and group-aware manifests |
| [Engineer 2](docs/engineer-2-plan.md) | A6 preprocessing assistance now; A5 split acceptance and A7 training later | Accepted derivatives, G5 configuration, E1-E4 artifacts, frozen model/thresholds for G6 |
| [Engineer 3](docs/engineer-3-plan.md) | A8 evaluation, A9 explainability, A10 reporting; pending | Actual per-source/class results, one-time E5, error/Grad-CAM review, G7-approved report |

Each checklist specifies phases, owners, inputs, deliverables, dependencies, and acceptance. The [data contract](docs/data-contract.md) describes public schemas, the separate external candidate manifest, A1-A10 artifacts, and approval evidence. The [README](README.md) defines the repository layout and verified command workflow.

## 4. Scientific and Operational Controls

- Preserve raw images, source labels, and original source splits. Registering data is not downloading it or approving its license. Do not scrape unapproved websites, auto-approve mappings, or delete originals.
- Review ambiguous/source-specific labels and all proposed quality exclusions. Detect corruption, SHA-256 duplicates, perceptual near duplicates, blur, darkness, overexposure, small images, and heavy cropping; flags alone are not removal decisions.
- Use source-aware and group-aware splits. Keep related leaves/plants and transitive exact/approved near-duplicate groups together across sources. Preserve PlantVillage grouping evidence; resolve missing groups and source-split conflicts before claiming leakage isolation.
- Keep public test data outside model/threshold selection. Compare E1-E4 on compatible partitions and the approved shared class vocabulary; report source/class support differences.
- Use a pinned publisher-linked website archive with recorded revision, license, source folders, sample seed, and original content hashes. The PlantWild v2 sample is fixed at 50 images per proposed class; quarantine without backfilling to avoid outcome-based selection.
- Preserve website originals; review labels and use rights explicitly. PlantWild declares CC BY-NC-ND 4.0, not commercial-use permission. Do not equate publisher folder labels with verified diagnoses; inspect privacy and third-party rights before sharing.
- Keep external candidates outside training, validation, model selection, threshold tuning, and augmentation decisions. Screen against all public images and quarantine transitive overlap; no detected SHA/pHash match does not prove independence. E5 remains sealed against model-development access until G6.
- Authorized `holdout_first_v1` conflict resolution has quarantined 13,942 public images, retaining 42,941 candidates with no retained boundary/proposed-label conflicts. Preserve the audit; approvals and missing leaf/group evidence are still pending.
- Create 224 x 224 derivatives without overwriting originals, preserve aspect ratio where practical, and record normalization. Rotation, cropping, lighting, blur, and background augmentation are training-only; holdout transforms are frozen and deterministic.
- Record seeds, dataset/manifest versions, hyperparameters, architecture/weight configuration, stopping rules, execution time, checkpoints, and histories. Stop if required data or approved mappings are missing.
- Report accuracy, macro F1-score, balanced accuracy, per-class precision/recall, class support, confusion matrices, and separate source performance. Inspect frequent confusions and high-confidence errors; do not report only overall accuracy.
- Generate Grad-CAM for correct, incorrect, and uncertain predictions and flag background attention. Heat maps are not proof of reasoning. Never invent metrics or completed tasks; unavailable results are `MISSING`.

## 5. Human Approval Gates

| Gate | Approval required |
|---|---|
| G1 - Data license | Engineer 1 confirms source, license, and attribution requirements. |
| G2 - Shared class list | Team approves exact crop-disease mappings and exclusions. |
| G3 - Quality exclusions | Authorized conflict policy records auditable automated quarantines; Engineer 1 reviews final quality/grouping decisions. Automation does not grant human approval. |
| G4 - Split integrity | Engineer 1 verifies duplicate/group isolation; Engineer 2 accepts the manifests. |
| G5 - Training configuration | Engineer 2 approves architecture, official weights, augmentation, seed, selection criteria, and stopping rules. |
| G6 - Final test | Team authorizes holdout release only after model, thresholds, and preprocessing are frozen; Engineer 3 executes one-time E5. |
| G7 - Results | Engineer 3 validates metrics and confirms that reports use actual outputs. |

## 6. Experiment Plan

| ID | Training data | Model | Purpose |
|---|---|---|---|
| E1 | PlantVillage only | EfficientNet-B0 | Controlled baseline |
| E2 | PlantVillage + PlantDoc | EfficientNet-B0 | Measure the benefit of source diversity |
| E3 | Combined data with augmentation | EfficientNet-B0 | Improve robustness to lighting, cropping, blur, and backgrounds |
| E4 | Combined data with augmentation | MobileNetV3-Small | Evaluate a smaller deployable model |
| E5 | Frozen best model | Reviewed website-sourced external set | One-time separate-source evaluation; independence limitations disclosed |

E5 performs no training. Select the best model and thresholds using validation evidence, not public-test or external results. Public evaluation and error review describe frozen models, not a tuning loop. Later development after E5 requires a new evaluation design. Legacy smartphone schemas/output names remain backward-compatible only, not a collection requirement or the external set's identity.

## 7. Target Execution Schedule

This two-week sequence is a planning target, not evidence of completion. Shift dates when dependencies or approvals are missing; never bypass gates to meet the schedule.

| Day | Agent or gate | Deliverable | Owner |
|---|---|---|---|
| Day 1 | A1/A2, G1 | Authorize acquisition, register actual data, create initial inventory | Engineer 1 |
| Day 2 | A3 | Generate proposed label mappings and unmatched-label list | Engineer 1 |
| Day 3 | G2 | Approve shared classes and website evaluation class compatibility | All engineers |
| Day 4 | A4, G3 | Complete integrity, quality, duplicate analysis and reviewed dispositions | Engineer 1 |
| Day 5 | A5, G4 | Execute source/group-aware splits and accept handoff | Engineers 1 and 2 |
| Day 6 | A6 | Prepare model-ready data and augmentation configuration | Engineer 2 |
| Day 7 | A7, G5 | Approve configuration and train PlantVillage-only baseline E1 | Engineer 2 |
| Day 8 | A7 | Train combined model E2 | Engineer 2 |
| Day 9 | A7 | Train robustness model E3 and lightweight model E4 | Engineer 2 |
| Day 10 | A8 | Evaluate public test data by source and class | Engineer 3 |
| Day 11 | Human review | Review errors and document model/threshold freeze based on validation selection | All engineers |
| Day 12 | A8/A9, G6 | Authorize and run one-time external website evaluation and Grad-CAM review | Engineer 3, team |
| Day 13 | A10 | Build final tables, limitations, and STAR narrative | Engineer 3 |
| Day 14 | All, G7 | Validate results, review reproducibility, and complete presentation/operational handoff | All engineers |

## 8. Definition of Done

- [ ] All public data sources, licenses, papers, citations, and acquisition evidence are retained.
- [ ] Shared classes, mappings, and quality exclusions are human-approved with G1-G3 records.
- [ ] Executed manifests pass G4 review: no known exact/near-duplicate or plant/leaf group crosses splits.
- [ ] Derivatives preserve originals/provenance; E1-E4 have G5-approved configurations, seeds, manifest versions, checkpoints, and histories.
- [ ] G7-approved actual performance is reported overall, per class, and separately for every source.
- [ ] The reviewed external website set excludes quarantines and unsupported labels; E5 uses frozen artifacts only after G6, with independence/coverage/license limitations disclosed.
- [ ] Failure cases, limitations, weekly summaries, report/presentation tables, STAR summary, and reproducibility handoff are complete.
- [ ] No metrics or completed tasks are invented; missing work remains explicit.
- [ ] Each engineer's and agent's contribution is recorded.

## 9. Source References

- [PlantVillage official repository](https://github.com/spMohanty/PlantVillage-Dataset)
- [PlantVillage Hugging Face dataset](https://huggingface.co/datasets/mohanty/PlantVillage)
- [Cropped PlantDoc classification dataset](https://github.com/pratikkayal/PlantDoc-Dataset)
- [PlantDoc object-detection dataset](https://github.com/pratikkayal/PlantDoc-Object-Detection-Dataset)
- [PlantDoc paper](https://arxiv.org/abs/1911.10317)
- [PlantWild publisher](https://tqwei05.github.io/PlantWild/)
- [PlantWild official archive](https://huggingface.co/datasets/uqtwei2/PlantWild)
