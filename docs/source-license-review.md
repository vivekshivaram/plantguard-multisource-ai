# Source License and Provenance Review

Status: evidence collected; named human use approval remains pending. Dataset
availability and publisher license declarations are not legal clearance or proof
that every web image's underlying rights are resolved. No human approver was
available during preparation, so no signature, review date, or gate was invented.

## Source Observations

| Source | Publisher declaration retained | Required decision |
|---|---|---|
| PlantVillage | Acquired dataset card declares CC BY-SA 3.0; the publisher loader describes the license as an assumption | Accept or resolve the declaration's uncertainty, applicable attribution/share-alike requirements, and intended use before G1 |
| PlantDoc | Repository README/license declares CC BY 4.0 | Confirm attribution and intended use; consider rights in the underlying internet-scraped images before G1 |
| PlantWild v2 | Publisher and dataset README declare CC BY-NC-ND 4.0 | Confirm strictly noncommercial use, attribution, unmodified originals, and restrictions on sharing adaptations; release for E5 is separate from the public training handoff |

Source evidence and its SHA-256 bindings are retained in the public dataset
registry/acquisition records and PlantWild v2 acquisition record. Do not equate a
website theme's license, paper license, or repository code license with image
dataset rights. Do not silently substitute one license for another.

## Retained Papers and Citations

`python scripts/prepare_data_handoff.py --collect-references` retains official PDF
and abstract/reference pages under `reports/source_references/`, with source URLs,
actual downloaded sizes, citations, retrieval time, and SHA-256 values recorded in
`references.json`. Reruns verify retained bytes; papers are not bundled into the
website-image ZIP or asserted to share an image dataset's license.

- Hughes, David P., and Marcel Salathe. *An open access repository of images on
  plant health to enable the development of mobile disease diagnostics.* 2015;
  retained revision v2 (2016). https://arxiv.org/abs/1511.08060v2
- Singh, Davinder; Jain, Naman; Jain, Pranjali; Kayal, Pratik; Kumawat, Sudhakar;
  and Batra, Nipun. *PlantDoc: A Dataset for Visual Plant Disease Detection.*
  2019 preprint, v1. https://arxiv.org/abs/1911.10317v1
- Wei, Tianqi; Chen, Zhi; Huang, Zi; and Yu, Xin. *Benchmarking In-the-Wild
  Multimodal Plant Disease Recognition and A Versatile Baseline.* ACM International
  Conference of Multimedia, 2024. https://arxiv.org/abs/2408.03120

The PlantWild paper describes the original dataset; the publisher separately
describes the expert-refined v2 release at https://tqwei05.github.io/PlantWild/.
Published paper counts are not the acquired/retained image counts used here.

## Current Review Boundary

The conservative public candidate contains three proposed classes: apple scab,
grape black rot, and tomato two-spotted spider mites. Source-folder labels are
inherited annotations, not independently verified diagnoses. All ambiguous and
unsupported classes remain excluded from this candidate scope; broad approval of
the original 13 clear naming proposals is not implied.

Missing PlantVillage leaf metadata is not interpreted as singleton evidence.
PlantDoc missing groups are proposed whole-source-class cohorts, deliberately
overgrouping images rather than asserting biological leaf identities. This removes
most development data and leaves only two PlantDoc training images, so E2-E4 cannot
support a meaningful source-diversity comparison on this candidate. Qualified
group/label review or an explicitly approved redesign is required to improve it.

Explicit named sign-off is required to activate G1-G3 with the finalizer. G4
integrity review/Engineer Two acceptance and G5 training-configuration approval
remain separate. No collection of citations or successful technical audit grants
those decisions automatically.