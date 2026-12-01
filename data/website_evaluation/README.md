# PlantWild v2 Website Evaluation Sample

`plantwild_v2_sample.zip` contains 300 unmodified website-sourced image originals,
their publisher/source/license evidence, and the sample manifest and overlap audit.
It is a fixed sample, not the complete PlantWild dataset or an approved evaluation
release. The full 1.64 GB source archive is intentionally not committed.

## Attribution and License

Credit: the PlantWild dataset authors and original image rights holders. Publisher
attribution and publication details are preserved in `provenance/publisher.html`.

- Publisher: https://tqwei05.github.io/PlantWild/
- Dataset: https://huggingface.co/datasets/uqtwei2/PlantWild
- Pinned revision: `527a72eb8f00c95e41698bb09d982c7d4625dce3`
- Publisher-declared dataset license: **CC BY-NC-ND 4.0**
- License: https://creativecommons.org/licenses/by-nc-nd/4.0/
- Full upstream archive SHA-256: `5c3fd0c6ecf9a346c9d2dd03ff47769c71e581eb1170a68477d718ab43cfee5b`

The images are redistributed without changing their bytes; local filenames differ
from the upstream names, which are retained in the manifest's `archive_member`.
Retain attribution and notices. This data is not covered by the repository's code
license. Do not assume commercial-use rights or permission to redistribute modified
images. Publisher declarations do not eliminate third-party rights questions; final
use/license approval remains pending.

## Contents and Extraction

The ZIP preserves repository-relative paths for:

- `data/raw/external_test/plantwild_v2/images/`: 300 originals.
- `data/raw/external_test/plantwild_v2/provenance/`: publisher page, dataset README,
  license page, pinned tree metadata, and download log.
- `data/raw/external_test/plantwild_v2/acquisition.json`: upstream acquisition record;
  its full-archive reference identifies the source download, not a file in this ZIP.
- `data/manifests/external/`: candidate CSV, overlap matches, and report/configuration.

From a fresh clone's repository root, extract without overwriting existing files:

```powershell
Expand-Archive -LiteralPath data/website_evaluation/plantwild_v2_sample.zip -DestinationPath .
```

Extracted runtime files remain ignored by Git. The candidate manifest records each
original image's SHA-256, source folder, proposed class, dimensions, and overlap status.

## Evaluation Restrictions

Selection uses seed 42, with 50 originals each for apple scab, grape black rot,
potato early/late blight, and tomato early/late blight. There are no healthy classes.
SHA-256 and 64-bit DCT pHash screening against all 56,883 public images quarantined
32 images, leaving 268 candidates with no detected public match. Quarantines were
not replaced. Related external duplicate components inherit quarantine.

**Do not evaluate the candidate CSV wholesale:** all 300 identities, including the
32 quarantines, are deliberately retained for audit. Labels remain proposals; a
reviewed release must exclude quarantines, require approved labels/use rights, and
retain only model-supported classes. Keep this sample outside training, validation,
augmentation decisions, and tuning. Model evaluation requires frozen artifacts and
G6 authorization. These are website images, not original smartphone captures; no
detected SHA/pHash match does not prove independent provenance. No model metrics
are included.