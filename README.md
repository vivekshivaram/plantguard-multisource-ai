# Plant Health Screening

Combine controlled and real-world leaf images to evaluate crop-disease classifiers against an independent smartphone holdout. This is a professional screening tool, not an agricultural diagnosis service. Predictions require qualified review before operational decisions.

## Status and Ownership

Engineer 1's data pipeline and the deterministic public-image preprocessing handoff are implemented. Command help, Python compilation, and a temporary synthetic-data workflow have been validated with system Python 3.11.5. No test files were added. Dataset acquisition, license verification, label and quality approvals, real-data split execution, model training, and measured results remain pending until supported by recorded evidence.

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

**Resource requirements:** Ensure at least 8 GiB free disk before each new acquisition. Completed acquisitions retain approximately 4.3 GiB of image data plus filesystem overhead. Archives and provenance metadata are preserved. Downloads support resumable partial transfers on servers that honor HTTP Range headers; existing final files are never overwritten.

**Network handling:** Network issues, rate limiting (HTTP 429), or source outages require manual retry. The script logs attempts and retains partial downloads; after addressing the cause (rate limit wait time, service restoration, TLS/firewall issues), rerun the same command. Do not disable TLS certificate verification; use the system Windows certificate store (via truststore dependency).

**Verified dataset counts (pinned versions):**
- **PlantVillage:** 54,305 images, 38 disease classes  
  Train: 43,596 | Test: 10,709
- **PlantDoc:** 2,578 images, 28 disease classes  
  Train: 2,342 | Test: 236

**Status:** Dataset acquisition and local inventory completed. Licenses remain pending human review. Quality reviews (G3), formal registration (G1), pipeline execution (G4-G5), and results approval (G7) have not yet been completed. Downloaded images and provenance metadata are stored under `data/raw/` and are excluded from Git.

**Optional web candidates:** [scripts/download_web_candidates.py](scripts/download_web_candidates.py) acquires exploratory image candidates from Wikimedia Commons under license verification; it is not part of the official pipeline and must not be used as an independent evaluation set. Only 2 of 6 candidates have been downloaded; one failed with HTTP 429 rate limiting. Labels, duplication review, and integration remain incomplete and are not suitable for model training.

## Workflow

| Order | Command or decision | Prerequisite and expected purpose |
|---|---|---|
| 1 | `init` | Inspect help and initialize the pipeline's working layout. |
| 2 | `register` | Record approved sources and available local data. Registration is not evidence of download or license approval. Complete G1 before dataset use. |
| 3 | `inventory` | Acquire or collect authorized originals separately, then inventory the available raw files without modifying them. |
| 4 | `propose-labels` | Generate mapping candidates for human review. Complete G2 before smartphone collection and use of shared labels. |
| 5 | `quality` | Flag corrupt files, quality concerns, and exact/near duplicates. Engineer 1 records G3 dispositions; nothing is automatically deleted. |
| 6 | `split` | Use approved labels, quality decisions, and leaf/plant/duplicate grouping. Review actual outputs for G4 before downstream use. |
| 7 | `preprocess` | Use G4-accepted manifests to create derivatives without overwriting originals. Keep the smartphone holdout sealed. |
| 8 | Later phases | G5 authorizes training E1-E4; G6 authorizes one-time E5; G7 approves results. These are not additional promised CLI commands. |

Public-source acquisition and smartphone collection are human-controlled prerequisites, not assumed CLI capabilities. A successful command does not replace a human approval gate. Final holdout preprocessing, if needed, is restricted to a frozen deterministic recipe and authorized access; it must not expose images or results for tuning.

### Engineer 1 Commands

Initialize the working directories, then register each locally acquired dataset using the flags shown by `register --help`. Registration requires the official source URL, raw directory, license terms, source README, license evidence, and a human decision. Archives additionally require acquisition evidence; registration does not download files.

```powershell
& $py -m plant_health init
& $py -m plant_health register --help
```

After registration:

```powershell
& $py -m plant_health inventory
& $py -m plant_health propose-labels
& $py -m plant_health quality
```

Review the generated reports and complete the mapping, grouping, and quality-decision CSVs under [data/templates](data/templates). Record G1-G3 decisions and input hashes in [configs/approvals.json](configs/approvals.json), following the [data contract](docs/data-contract.md). Do not approve generated labels automatically. Every retained public image needs reviewed leaf/plant grouping evidence or an explicitly reviewed singleton declaration.

```powershell
& $py -m plant_health split --smartphone-metadata data/templates/smartphone_metadata.csv
```

The four split manifests and audit report are written under `data/manifests/splits`. Missing approvals, conflicting source boundaries, holdout overlap, or insufficient independent groups stop the command. Record G4 acceptance before using the public manifests. After acceptance, the optional Engineer 2 handoff is:

```powershell
& $py -m plant_health preprocess --manifest data/manifests/splits/train.csv --output-dir data/processed/train --output-manifest data/manifests/processed_train.csv
```

Repeat for validation and public evaluation using separate destinations. Preprocessing verifies original checksums, preserves aspect ratio, and writes 224 x 224 RGB PNGs with a configuration record. It refuses existing outputs and smartphone images. Large-dataset execution and performance are not yet verified.

## Delivery Checklist

- [x] Professional repository structure, ignore rules, and three phased engineer plans.
- [x] Engineer 1 implementation: registration, inventory, proposed mappings, quality/duplicate analysis, and group-aware splitting.
- [x] Engineer 2 assistance: deterministic public-image preprocessing and normalization metadata.
- [x] Python 3.11.5 command and synthetic workflow validation, without a virtual environment or test files.
- [ ] [Master plan](Plan%20Plan.md): approve scope, ownership, scientific controls, and G1-G7.
- [ ] [Engineer 1 phased checklist](docs/engineer-1-plan.md): acquire/register actual data and obtain G1-G4 evidence.
- [ ] [Engineer 2 phased checklist](docs/engineer-2-plan.md): assist with preprocessing, accept the data handoff, then configure and run E1-E4.
- [ ] [Engineer 3 phased checklist](docs/engineer-3-plan.md): pending public evaluation, sealed E5, explainability, and evidence-based reporting.
- [ ] [Data contract](docs/data-contract.md): obtain explicit acceptance of actual data artifacts.
- [ ] Record actual outputs and approvals before marking operational tasks complete; unavailable results remain `MISSING`.

## Repository Layout

The intended layout is below; directory names do not imply that data or results exist.

```text
data/raw/{plantvillage,plantdoc,smartphone}/  Untouched originals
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