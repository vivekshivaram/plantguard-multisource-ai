# Plant Health Screening

Combine controlled and real-world leaf images to evaluate crop-disease classifiers against a separate website-sourced evaluation set. This is a professional screening tool, not an agricultural diagnosis service. Predictions require qualified review before operational decisions. Original smartphone collection is no longer required; source independence must not be assumed for web images.

## AAI-521 Final Project (Team 6): Six-Class Cross-Source Study

**Team:** Vivek Shivaram, Smriti Shikha, Vivek Singh. **Live demo:** [https://huggingface.co/spaces/vivekingh/plantguard-leaf-disease](https://huggingface.co/spaces/vivekingh/plantguard-leaf-disease)

The final course project trains and evaluates classifiers on the **six diseases shared by all three image sources** (apple scab, grape black rot, potato early/late blight, tomato early/late blight):

- PlantVillage: lab photos
- PlantDoc: real-world web photos
- PlantWild v2: independent web photos, used only as a one-time external test

It asks whether adding real-world training images and field-condition augmentation improves accuracy on photos from a different source.

### Results

| Experiment | Training data | Model | Aug. | Params | CV macro F1 | Test macro F1 (PlantVillage / PlantDoc) | PlantWild macro F1 [95% CI] |
|---|---|---|---|---|---|---|---|
| E1 | PlantVillage | EfficientNet-B0 | no | 4.0M | 0.918 ± 0.005 | 0.989 / 0.202 | 0.154 [0.119, 0.191] |
| **E2 (selected)** | PlantVillage + PlantDoc | EfficientNet-B0 | no | 4.0M | **0.949 ± 0.001** | 0.987 / 0.509 | **0.482 [0.413, 0.541]** |
| E3 | PlantVillage + PlantDoc | EfficientNet-B0 | yes | 4.0M | 0.898 ± 0.008 | 0.961 / 0.567 | 0.475 [0.406, 0.533] |
| E4 | PlantVillage + PlantDoc | MobileNetV3-Small | yes | 1.5M | 0.887 ± 0.007 | 0.961 / 0.588 | 0.419 [0.359, 0.476] |

**Key findings:**
- **Adding PlantDoc web photos (E1 → E2)** raised macro F1 on PlantDoc test images from 0.20 to 0.51 (paired bootstrap difference +0.31, 95% CI 0.17–0.44) and on PlantWild from 0.15 to 0.48 (+0.33, CI 0.26–0.39). It did this without losing PlantVillage accuracy.
- **A model trained only on lab photos (E1)** scores 0.99 on lab photos but falls below chance (about 0.17) on independent web photos.
- **Augmentation (E3) and the smaller MobileNet (E4)** did not beat E2 in CV under the short 10-epoch schedule. Their higher PlantDoc-test scores fall within the noise of the 48-image set.
- **PlantWild is only E2's primary (E5) result.** The other experiments were scored there after the freeze, for comparison only.

The macro F1 columns weight every disease equally. CV is the 3-fold group cross-validation mean ± population sd. "Test" is the original PlantVillage/PlantDoc test partition. PlantWild is 268 unseen web images. The model was selected by CV only, before any test or PlantWild evaluation. Full tables are in `results/`; figures are in `results/figures/`.

### Reproduce (macOS/Linux, Python 3.11)

Every command runs inside the project virtual environment:

```bash
uv venv --python 3.11 .venv                        # or: python3.11 -m venv .venv
uv pip install --python .venv/bin/python -e ".[project]"

.venv/bin/python scripts/subset_download.py        # 1. six classes from pinned PlantVillage/PlantDoc (~105 MB, <1 min)
.venv/bin/python scripts/subset_split.py           # 2. leakage-safe train/val/test + 3 CV folds, with checks
.venv/bin/python scripts/run_experiments.py --final --cv --select   # 3. train E1-E4, CV, freeze best (~2-3 h on Apple M1)
.venv/bin/python scripts/evaluate_models.py --public               # 4a. public test metrics
.venv/bin/python scripts/evaluate_models.py --external             # 4b. one-time PlantWild evaluation (needs gate 3; see note)
.venv/bin/python scripts/evaluate_models.py --gradcam --summary    # 4c. Grad-CAM, tables, figures
.venv/bin/python scripts/evaluate_models.py --bootstrap            # 4d. 95% bootstrap CIs, paired differences
.venv/bin/python app/app.py                                        # 5a. local Gradio demo on http://127.0.0.1:7860
.venv/bin/python scripts/export_web_demo.py                        # 5b. ONNX export for the browser demo (app/web/)
```

**Note on step 4b:** the PlantWild evaluation is allowed to run only once. Its run record, `results/evaluation/plantwild/E5_run_record.json`, is committed, so on a fresh clone the script will refuse to run again. That is intended, and the committed results are the official ones. `run_experiments.py --select` likewise refuses to replace the frozen `results/selection.json` unless you pass `--force`.

To check the code without long training, run `.venv/bin/python scripts/run_experiments.py --final --only E1 --smoke`. It does a 1+1-epoch run on a small sample.

### Notebooks: when to run them

The scripts above do the work and write everything to `results/`. The notebooks do not train anything. They read the saved files and present them with charts and short explanations, as the report's appendix. They are committed with outputs, so you can read them on GitHub without running anything.

| Notebook | Shows | Needs first | Run time |
|---|---|---|---|
| `01_data_eda.ipynb` | Sources, image sizes, class balance, quality flags, duplicates, the split | Steps 1–2 (downloaded data and `splits.csv`) | < 1 min |
| `02_training_and_cv.ipynb` | Training curves, CV table, how E2 was selected | Committed `results/` (or rerun after step 3) | seconds |
| `03_evaluation.ipynb` | Test and PlantWild metrics, per-class F1, confusion matrices, Grad-CAM | Committed `results/` (or rerun after step 4) | seconds |

**When to run them:**
- **01:** after step 2.
- **02 and 03:** at any time, because they use the committed results.

To refresh them after re-running the pipeline, open them interactively or re-execute them in place:

```bash
.venv/bin/jupyter lab notebooks/                     # open interactively (uses the venv's Python)
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/*.ipynb   # re-run all, saving outputs
```

| Step | Code | Output |
|---|---|---|
| Data download and inventory | `src/plant_health/subset_data.py` | `data/raw/subset/`, `data/manifests/subset/inventory.csv` |
| Leakage-safe split | `src/plant_health/subset_split.py` | `splits.csv`, `results/data/split_summary.json` |
| Training (transfer learning) | `src/plant_health/modeling.py`, `configs/final_experiments.json` | `models/E#/best.pt`, `results/training/`, `results/cv/`, `results/selection.json` |
| Metrics | `src/plant_health/metrics.py` | `results/evaluation/` |
| Grad-CAM | `src/plant_health/gradcam.py` | `results/figures/gradcam_gallery.png` |
| Notebooks (report appendix) | `notebooks/01_data_eda.ipynb`, `02_training_and_cv.ipynb`, `03_evaluation.ipynb` | executed, with outputs |
| Demo app (local) | `app/app.py` (Gradio) | http://127.0.0.1:7860 |
| Demo app (deployed) | `scripts/export_web_demo.py`, `app/web/index.html` | static Hugging Face Space: the model runs in the browser with ONNX Runtime Web |

**Deployment note:** Hugging Face now requires a paid plan for Gradio Spaces, so the public demo is a free static Space. `scripts/export_web_demo.py` exports the frozen E2 model to ONNX, with one class-activation map per class as a second output. For this network (global average pooling followed by one linear layer), that map equals Grad-CAM. The script checks that ONNX Runtime reproduces the PyTorch probabilities and the app's Grad-CAM, to within 2e-5. In the browser, image resizing only approximates PIL's LANCZOS filter, so probabilities can differ slightly from the Python app. To redeploy: `.venv/bin/hf upload <user>/<space> app/web . --repo-type space`.

**Gate reviews:** the approval gates were checked by an automated review agent, authorized by Vivek Singh, in place of human sign-off. Its reports are in `docs/gate_reviews/`. They are automated checks, not human approvals.

### AI-assistance disclosure

This project used Anthropic's Claude (Claude Code, Opus 5.5) as a coding and writing assistant for the final-project work in this section:

- the subset download, split, training, evaluation, Grad-CAM and demo code (Gradio app and browser demo)
- the notebooks
- report drafting

Claude also acted as the automated gate reviewer. Team members directed the work, chose the scope and experiments, and reviewed the code and results. All metrics come from actual runs recorded in `results/`.

Earlier repository work is described in the sections below.

## Status and Ownership

Engineer 1's pipeline has acquired, inventoried, and analyzed all **56,883 public images**. Conflict resolution quarantined **13,942 images**, leaving **42,941 candidates** with no retained source-boundary or proposed-class conflicts. Separately, a reproducible **300-image PlantWild v2 website sample** was acquired; **32 overlaps were quarantined**, leaving **268 candidates** across six classes. These are candidates, not approved training/evaluation splits. Human license, mapping, quality, and grouping decisions remain pending, as do final splits, training, and measured model results. Python 3.11.5 uses the existing system environment without test files. See the [Engineer 1 handoff](docs/engineer-1-handoff.md).

Engineer 1's data pipeline is the immediate priority. Engineer 2 provides limited preprocessing assistance now; training follows an accepted data handoff. Engineer 3's evaluation, explainability, and reporting work is pending.

## Setup

Use the existing system Python **3.11.5**, without creating a virtual environment. From the repository root:

```powershell
$py = 'C:\Python311\python.exe'
& $py -m pip install -e .
& $py -m plant_health --help
& $py -m plant_health register --help
```

Every command supports `--help`. To use the existing dependencies without installing the package, set `$env:PYTHONPATH = "$PWD\src"` instead of running `pip install`. Use `$py` consistently to avoid selecting another interpreter. No tests, CI test jobs, or Git initialization are part of this setup.

## Quickstart for Teammates: Official Dataset Download

To acquire the two official reference datasets (PlantVillage and PlantDoc), install download dependencies and run the scripts as documented in [scripts/download_official_datasets.py](scripts/download_official_datasets.py). Both datasets have been successfully acquired and verified from upstream. Published dataset sizes differ from actual pinned counts; use the verified counts below.

**Setup:**
```powershell
python -m pip install -e ".[download]"
```

**Download both official sources:**
```powershell
python scripts/download_official_datasets.py --source all
```

**Download a single source:**
```powershell
python scripts/download_official_datasets.py --source plantvillage
python scripts/download_official_datasets.py --source plantdoc
```

**Verify completed acquisitions offline (no network writes):**
```powershell
python scripts/download_official_datasets.py --verify-only
```

**Resource requirements:** Ensure at least 8 GiB free disk before each new acquisition. Completed acquisitions retain approximately 4.3 GiB including archives and provenance, plus filesystem overhead. Downloads support resumable partial transfers on servers that honor HTTP Range headers; existing final files are never overwritten.

**Network handling:** Network issues, rate limiting (HTTP 429), or source outages require manual retry. The script logs attempts and retains partial downloads; after addressing the cause (rate limit wait time, service restoration, TLS/firewall issues), rerun the same command. Do not disable TLS certificate verification; use the system Windows certificate store (via truststore dependency).

**Verified dataset counts (pinned versions):**
- **PlantVillage:** 54,305 images, 38 disease classes  
  Train: 43,596 | Test: 10,709
- **PlantDoc:** 2,578 images, 28 disease classes  
  Train: 2,342 | Test: 236

**Status:** Acquisition, registry import with pending status, full inventory, quality analysis, and review-packet generation are complete. Human license/mapping/quality approvals (G1-G3), accepted split execution (G4), training (G5), and results approval (G7) are pending. Downloaded images and provenance metadata are stored under `data/raw/` and excluded from Git.

**Optional web candidates:** [scripts/download_web_candidates.py](scripts/download_web_candidates.py) acquires exploratory image candidates from Wikimedia Commons under license verification; it is not part of the official pipeline and must not be used as an independent evaluation set. Only 2 of 6 candidates have been downloaded; one failed with HTTP 429 rate limiting. Labels, duplication review, and integration remain incomplete and are not suitable for model training.

## Conflict Resolution and Website Evaluation

After the public quality analysis and review packet exist, run:

```powershell
& $py scripts/resolve_data_conflicts.py
& $py scripts/download_external_evaluation.py --per-class 50 --seed 42 --workers 18
```

The conflict resolver preserves original files and source partitions. It excludes development images in components containing original test images, then quarantines retained components with incompatible proposed class labels rather than guessing diagnoses. Outputs are `data/manifests/resolution/{resolution.csv,quality_decisions_resolved.csv,resolution_report.json}`. This resolves the 148 original boundary-conflict components through explicit exclusions; it does not resolve missing grouping evidence or grant G1-G4 approval. Finalize reviewed decisions in a separate versioned copy and bind G3 to that exact copy's SHA-256; preserve the generated resolution audit.

The external downloader verifies the publisher-linked [PlantWild v2](https://tqwei05.github.io/PlantWild/) archive from Hugging Face at a pinned revision. It samples 50 unmodified originals each for apple scab, grape black rot, potato early/late blight, and tomato early/late blight. The six proposed labels still require review against the final approved class scope. Selection is fixed before model results, with seed 42, and quarantined images are not backfilled. The 1.64 GB archive requires at least 4 GiB free before acquisition. Originals and source/license evidence remain under `data/raw/external_test/plantwild_v2/`.

Outputs under `data/manifests/external/` are `test_external_candidates.csv`, `overlap_matches.csv`, and `external_evaluation_report.json`. All 300 identities remain in the candidate manifest, including 32 quarantined images; **never evaluate this entire CSV directly**. A later reviewed/frozen E5 release must exclude `overlap_status=quarantine`, require approved labels/licenses, and include only the final model's supported classes. No detected public match remains for 268 candidates: apple scab 48, grape black rot 49, potato early blight 43, potato late blight 44, tomato early blight 39, tomato late blight 45. There are no healthy classes in this sample; report this coverage limitation.

Overlap screening compares SHA-256 and 64-bit DCT pHash (Hamming distance <=6) against **all 56,883 public images**, including excluded ones; transitive external matches inherit quarantine. This cannot establish independent provenance or detect every altered copy. The set is website-sourced, not original smartphone photography. Publisher terms are **CC BY-NC-ND 4.0**: retain attribution and unmodified originals, and obtain license/use approval before use or redistribution; do not assume commercial-use rights. It is not registered as public training data and is rejected by the public preprocessing path. After model freeze and G6 release, Engineer 3 implements authorized deterministic evaluation separately. Reruns verify frozen identities and checksums; `--refresh-audit` recomputes an unchanged sample but refuses manually edited manifests. No model evaluation has been run.

## Workflow

| Order | Command or decision | Prerequisite and expected purpose |
|---|---|---|
| 1 | `init` | Inspect help and initialize the pipeline's working layout. |
| 2 | `import-acquisitions` or `register` | Import completed official downloads as pending, or register separately acquired sources with explicit evidence. Neither grants license approval. |
| 3 | `inventory --review-only` | Inspect imported pending sources without modifying raw files. Default inventory requires source approval. |
| 4 | `propose-labels` | Generate mapping candidates for human review. Complete G2 before use of shared labels; review external class compatibility separately. |
| 5 | `quality` | Flag corrupt files, quality concerns, and exact/near duplicates. Engineer 1 records G3 dispositions; nothing is automatically deleted. |
| 6 | `split` | Use approved labels, quality decisions, and leaf/plant/duplicate grouping. Review actual outputs for G4 before downstream use. |
| 7 | `preprocess` | Use G4-accepted public manifests only. Keep the external evaluation candidates out of development. |
| 8 | Later phases | G5 authorizes training E1-E4; G6 authorizes one-time E5; G7 approves results. These are not additional promised CLI commands. |

Acquisition scripts do not grant human source/label approval. Final external evaluation uses a frozen deterministic recipe and authorized access; it must not expose images or results for tuning. The legacy `test_smartphone.csv` output and metadata schema remain for compatibility only and do not contain the website sample.

### Engineer 1 Commands

After the official download command, initialize directories and import its acquisition records. Import preserves existing registry decisions and records new sources as pending, never approved. For separately acquired datasets, use `register --help` instead.

```powershell
& $py -m plant_health init
& $py -m plant_health import-acquisitions
```

After registration:

```powershell
& $py -m plant_health inventory --review-only
& $py -m plant_health propose-labels
& $py -m plant_health quality --workers 18
```

Quality analysis defaults to 18 worker processes, capped at available logical CPUs, and prints progress every 2,000 images. Use `--workers 1` for serial processing or set a smaller worker count to reduce CPU usage. Duplicate grouping remains deterministic. The full 56,883-image run completed in approximately 191 seconds on the current machine, with outputs identical to serial execution; timing varies by hardware and storage.

Generate the non-destructive review packet:

```powershell
& $py scripts/build_review_packet.py
```

Work in `data/manifests/review/`. The builder preserves human-editable review CSVs and approval decisions on rerun, while refreshing its summary and conflict audit. Current findings: **3,222 flagged images**, **1,263 duplicate groups**, and **148 boundary-conflict components involving 13,716 images**, before exclusions or shared-class selection. It resolves publisher leaf IDs for 40,490 PlantVillage images; 13,815 PlantVillage and 2,578 PlantDoc images need grouping decisions. Missing metadata is never silently treated as singleton approval.

Follow the [handoff](docs/engineer-1-handoff.md) to review licenses, all mappings, image dispositions, and grouping evidence. Preserve generated resolution outputs; finalize their decisions in the separate `data/manifests/review/quality_decisions_final.csv` working copy described there. Record actual source approval in the registry and G1-G3 in `approvals_proposed.json`, binding G3 to this final decision file's hash rather than the builder's original decision hash. Source train/test boundaries cannot be overridden. Only after reviews:

```powershell
& $py -m plant_health split --mappings data/manifests/review/mapping_review.csv --groups data/manifests/review/groups.csv --decisions data/manifests/review/quality_decisions_final.csv --approvals data/manifests/review/approvals_proposed.json
```

The four split manifests and audit report are written under `data/manifests/splits`. Missing approvals, conflicting source boundaries, holdout overlap, or insufficient independent groups stop the command. Record G4 acceptance before using the public manifests. After acceptance, the optional Engineer 2 handoff is:

```powershell
& $py -m plant_health preprocess --manifest data/manifests/splits/train.csv --output-dir data/processed/train --output-manifest data/manifests/processed_train.csv
```

Repeat for validation and public evaluation using separate destinations. Preprocessing verifies original checksums, preserves aspect ratio, and writes 224 x 224 RGB PNGs with a configuration record. It refuses existing outputs and nonpublic sources. Full-scale split allocation and preprocessing remain unverified until human approval and missing grouping decisions are complete.

## Engineer 1 Candidate Handoff and Engineer 2 Preparation

The remaining automated handoff preparation and limited pre-training setup are implemented:

```powershell
& $py scripts/prepare_data_handoff.py --collect-references
& $py scripts/finalize_data_handoff.py
& $py scripts/prepare_pretraining.py --workers 18
```

The finalizer's default is **readiness only**: it verifies current bindings and never records approvals or writes a release. Candidate artifacts are under `data/manifests/handoff_candidate/`; pre-training evidence is under `reports/pretraining/`; source papers and citation/checksum records are under `reports/source_references/`. See the [license dossier](docs/source-license-review.md).

The conservative candidate contains **3,038 images**: **2,055 train / 414 validation / 569 public test**, across apple scab, grape black rot, and tomato two-spotted spider mites. Missing PlantVillage leaf groups are excluded, never invented as singletons. PlantDoc missing groups become conservative whole-source-class cohorts, not biological leaf IDs; connected test images protect their original boundary through explicit development exclusions. Every candidate label remains `review`. Production preprocessing and training loaders reject these candidates.

Only **2 PlantDoc training images** survive; E2-E4 are explicitly flagged as unsuitable for a meaningful source-diversity comparison. The website sample covers only two of these three candidate classes; spider mites has no sampled website class. Neither additional class coverage nor scientific independence is claimed. The original 42,941 conflict-resolved candidates and the stricter 3,038-image candidate are different scopes, not contradictory counts.

The 18-worker pre-training audit rehashed and decoded all 3,038 originals, checked provisional source boundaries/component isolation, and generated class order, per-source/class counts, train-only loss weights, and E1-E4 proposals from [configs/pretraining.json](configs/pretraining.json). [src/plant_health/training.py](src/plant_health/training.py) implements approved-manifest loaders, reproducible workers, deterministic validation transforms, training-only augmentation, and EfficientNet-B0/MobileNetV3-Small classifier setup. Both architectures produced finite `(2, 3)` logits on synthetic inputs using the RTX PRO 2000 Blackwell GPU. **No production loaders were released, pretrained weights downloaded, optimization run, checkpoint created, or model performance measured.**

The installed system packages are `torch 2.11.0+cu128` and `torchvision 0.26.0+cu128`; no installation was needed. A future Blackwell setup must use matching CUDA 12.8 packages, not replace these with default CPU wheels. The proposed padding recipe shares ImageNet normalization with the official weights but differs from their resize/center-crop recipe; G5 must explicitly accept that choice.

After real human review, the named reviewer can activate the candidate with explicit policy acceptance:

```powershell
& $py scripts/finalize_data_handoff.py --execute --reviewer '<actual human reviewer>' --noncommercial-use --accept-license-uncertainties --accept-source-labels --accept-conservative-policy
```

This command snapshots approved inputs, binds G1-G3 to their actual SHA-256 values, and runs the existing official split validator into `data/manifests/release_v1/`. It does not modify original review files or grant G4/G5. The generated `g4_acceptance.json` remains pending until Engineer 1 reviews actual split integrity and Engineer 2 accepts it. The data-loader factory checks this acceptance and its report digest before exposing production batches. No reviewer was available during this preparation; **G1-G5 have not been fabricated or bypassed**. E5 website release remains separate and pending.

## Delivery Checklist

- [x] Professional repository structure, ignore rules, and three phased engineer plans.
- [x] Engineer 1 implementation: registration, inventory, proposed mappings, quality/duplicate analysis, and group-aware splitting.
- [x] Engineer 2 assistance: deterministic public-image preprocessing and normalization metadata.
- [x] Python 3.11.5 command and synthetic workflow validation, without a virtual environment or test files.
- [x] Real public-data acquisition, pending registry import, complete inventory, multicore quality analysis, and generated review packet.
- [x] Exact publisher leaf-ID matching, transitive boundary-conflict audit, approval hash checks, and preservation of review decisions.
- [x] Holdout-first conflict resolution: 148 original boundary-conflict components resolved by exclusions; 42,941 public candidates remain.
- [x] Website evaluation acquisition and fixed 300-image sample, full-public overlap audit, 32 quarantines, 268 pending-review candidates.
- [x] Conservative 3,038-image candidate handoff, immutable input/output bindings, and named-human release activation tooling.
- [x] Official source papers/reference pages retained and checksummed; license/provenance dossier prepared.
- [x] Engineer 2 pre-training configuration, gated loader/model setup, full candidate original-file audit, and offline GPU architecture checks.
- [ ] [Master plan](Plan%20Plan.md): approve scope, ownership, scientific controls, and G1-G7.
- [ ] [Engineer 1 phased checklist](docs/engineer-1-plan.md): obtain human reviews, finalize grouping and external-use decisions, generate approved splits, and complete G4 handoff.
- [ ] [Engineer 2 phased checklist](docs/engineer-2-plan.md): assist with preprocessing, accept the data handoff, then configure and run E1-E4.
- [ ] [Engineer 3 phased checklist](docs/engineer-3-plan.md): pending public evaluation, sealed E5, explainability, and evidence-based reporting.
- [ ] [Data contract](docs/data-contract.md): obtain explicit acceptance of actual data artifacts.
- [ ] Record actual outputs and approvals before marking operational tasks complete; unavailable results remain `MISSING`.

## Repository Layout

The intended layout is below; directory names do not imply that data or results exist.

```text
data/raw/{plantvillage,plantdoc}/            Untouched public originals
data/raw/external_test/plantwild_v2/        Untouched website evaluation originals
data/manifests/                             Generated inventories and splits
data/processed/                             Model-ready derivatives
data/templates/                             Human-reviewed CSV inputs
src/plant_health/                          Pipeline and preprocessing package
configs/                                  Source registry and approval settings
docs/                                     Ownership plans and data contract
models/                                   Generated checkpoints and exports
reports/                                  Generated metrics, figures, and reviews
```

Keep source code, configuration, input templates, and documentation in version control. Raw/processed images, generated manifests, checkpoints, runtime reports, caches, and secrets are excluded by the repository ignore rules. Store required dataset provenance, licenses, citations, approvals, and immutable artifact versions in an approved durable location; ignoring runtime files does not remove the obligation to preserve them.