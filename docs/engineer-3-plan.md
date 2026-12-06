# Engineer 3: Evaluation, Explainability, and Reporting

**Owner:** Engineer 3. **Status:** pending. Do not imply evaluation tooling, trained models, or results already exist. Begin operational evaluation only after the upstream handoff is accepted.

## Phase 1: Accept Evaluation Inputs (A8)

**Inputs:** [Engineer 1](engineer-1-plan.md)'s G1-G4 evidence, [Engineer 2](engineer-2-plan.md)'s G5-approved runs, frozen checkpoints, public manifests, class order, and inference configuration.

- [ ] Accept input versions, provenance, labels, grouping audit, class support, checkpoint identifiers, and deterministic preprocessing.
- [ ] Define accuracy, macro F1-score, balanced accuracy, per-class precision/recall, confusion matrices, and source-specific reporting with explicit denominators and undefined-metric handling.
- [ ] Confirm evaluation outputs retain image IDs, true labels, predictions, scores, source, and model/manifest versions for traceability.
- [ ] Keep external website images and outputs out of model development; preparation and overlap auditing are not G6 authorization. Website data replaces mandatory original smartphone collection.

**Deliverables:** evaluation specification and accepted handoff. **Acceptance:** missing artifacts or approvals block execution rather than producing assumed results. No tests or CI test jobs are requested.

## Phase 2: Evaluate Public Data (A8)

**Inputs:** frozen E1-E4 checkpoints and accepted `test_public.csv` with source provenance.

- [ ] Calculate overall and separate PlantVillage/PlantDoc metrics on actual predictions, including class support and exclusions.
- [ ] Produce confusion matrices, frequent confusion pairs, and an error gallery including high-confidence incorrect predictions.
- [ ] Compare E1-E4 using compatible partitions and class definitions; state differences that limit comparisons.
- [ ] Record coverage gaps and limitations; do not report only overall accuracy or feed public-test findings back into tuning of the reported models.

**Deliverables:** `metrics.csv`, prediction artifacts, confusion matrices, public error gallery. **Acceptance:** values reconcile with real prediction records and declared metric definitions; missing outputs remain `MISSING`.

## Phase 3: External Website Evaluation (E5, G6)

**Inputs:** team-authorized G6 record, validation-selected frozen model and thresholds, reviewed release from `data/manifests/external/test_external_candidates.csv`, approved labels and license/use decision. Current preparation acquired 300 PlantWild v2 originals and quarantined 32 overlaps; 268 are candidates, not an approved E5 release. The candidate CSV intentionally includes quarantines; never evaluate it unfiltered.

- [ ] Confirm the model, thresholds, class ordering, and preprocessing were fixed before evaluation release and that no external results informed development.
- [ ] Require label/license approval, exclude every quarantine, retain only model-supported approved classes, preserve source identities, and checksum the reviewed E5 release. Respect CC BY-NC-ND 4.0 and record authorized use.
- [ ] Implement the separately authorized deterministic evaluation path; the public preprocessing command rejects PlantWild v2 sources. Do not repurpose the legacy smartphone manifest name.
- [ ] Run **E5: frozen best model on the final website-sourced set** once, without tuning.
- [ ] Record access, artifact versions, execution details, counts, failures, and actual external metrics separately from public-source results.
- [ ] Disclose class imbalance, six-disease-only coverage with no healthy class, uncertain/excluded labels, web-source selection bias, possible undetected overlap, and domain shift. SHA/pHash screening does not prove independent provenance.
- [ ] Document interrupted execution and its disposition. Do not repeatedly evaluate or tune against this set; later development requires a new evaluation design.

**Deliverables:** reviewed E5 manifest, real external predictions, metrics/confusion matrix, access/execution record, and provenance/coverage limitations. **Acceptance:** the team can verify G6 preceded model evaluation, quarantines were excluded, and E5 was not a model-selection loop. No metrics currently exist.

## Phase 4: Explainability Review (A9)

**Inputs:** selected frozen model and actual correct, incorrect, and uncertain predictions; external website examples only after G6/E5.

- [ ] Generate Grad-CAM examples for correct, incorrect, and uncertain predictions.
- [ ] Flag attention concentrated on backgrounds rather than leaf symptoms and record reviewer observations.
- [ ] State that heat maps are qualitative review aids, not proof of model reasoning or disease diagnosis.

**Deliverables:** Grad-CAM gallery and explainability review sheet. **Acceptance:** examples trace to actual model outputs and do not trigger holdout-based tuning.

## Phase 5: Results and Operational Handoff (A10, G7)

**Inputs:** approved logs, predictions, metrics, provenance, limitations, and explainability review.

- [ ] Validate all metrics against actual outputs and record Engineer 3's G7 approval.
- [ ] Produce E1-E5 comparison tables, weekly progress summaries, methodology, results, limitations, presentation tables, and a concise STAR (Situation, Task, Action, Result) delivery summary.
- [ ] Mark unavailable values and incomplete work `MISSING`; distinguish code implemented, data approved, jobs executed, and outcomes measured.
- [ ] Record each engineer's and automation agent's contributions, artifact locations, reproducibility instructions, and known failure cases.
- [ ] Retain source attribution and the professional screening, not agricultural diagnosis, disclaimer throughout the report and handoff.

**Deliverables:** reviewed report, presentation tables, STAR summary, G7 record, reproducibility handoff. **Acceptance:** all completion claims have evidence, privacy/access controls remain intact, and unresolved limitations are explicit.
## Final-project status (six-class subset, 2026-12-06)

The final course project ran on the **six-class subset**. The unchecked items above describe the full-dataset plan; this section records what was delivered.

| Item | Status | Evidence |
|---|---|---|
| Metrics defined, with undefined-metric handling | Done | `src/plant_health/metrics.py`; matches scikit-learn on 200 random cases |
| Public test, per source | Done | `results/evaluation/public_test_metrics.csv` and per-experiment predictions, per-class tables, confusion matrices and top confusions |
| E1–E4 comparison | Done | `results/comparison.csv` / `.md`, `results/figures/macro_f1_comparison.png`, bootstrap CIs in `results/evaluation/bootstrap_ci.csv` |
| E5: PlantWild, run once | Done | Run record `results/evaluation/plantwild/E5_run_record.json`: 268 images, quarantines excluded, checkpoint and manifest hashes verified. No PlantWild-derived images are published (CC BY-NC-ND) |
| Grad-CAM (correct / incorrect / uncertain) | Done | `results/figures/gradcam_gallery.png`, plus `gradcam_pairs.png` (each photo above its heat map, used on the slides); reviewer notes in `results/evaluation/gradcam_review.csv` (AI-assisted, labelled as such) |
| Demo | Done | Live static Space: https://huggingface.co/spaces/vivekingh/plantguard-leaf-disease. The browser model is exported by `scripts/export_web_demo.py`; a local Gradio app is in `app/app.py` |
| Report and slides | Done | `docs/report/Team06_FinalReport.pdf`, `docs/presentation/Team06_Presentation-Slides.pptx` |
| Gate approvals | Automated | Gates 1–3 were checked by an automated review agent authorised by Vivek Singh (`docs/gate_reviews/`), not by human sign-off |

Known limitations and failure cases are listed in the report (Discussion section).
