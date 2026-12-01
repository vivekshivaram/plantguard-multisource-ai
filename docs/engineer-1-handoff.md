# Engineer 1 Handoff: Data Review Packet and Split Preparation

**Date:** 2026-12-01 · **Owner:** Engineer 1 · **Status:** Pending team review and approvals (G1-G3).

## Current Automated Candidate and Activation

The recommended activation path is now the checksum-bound candidate workflow:

```powershell
python scripts/prepare_data_handoff.py --collect-references
python scripts/finalize_data_handoff.py
python scripts/prepare_pretraining.py --workers 18
```

Default finalization is readiness-only and writes no approval or release. The
candidate report and review inputs are under `data/manifests/handoff_candidate/`;
pre-training evidence is under `reports/pretraining/`. All 3,038 candidate originals
were rehashed and decoded, with provisional partitions of 2,055 train, 414
validation, and 569 public test; no detected component crossing or original-source
boundary violation. Labels remain proposals. Production preprocessing and loaders
reject unapproved candidates.

Candidate classes are apple scab, grape black rot, and tomato two-spotted spider
mites. Missing PlantVillage groups are excluded, not treated as singletons.
PlantDoc missing groups form conservative complete source-class cohorts, not
invented biological leaf IDs. Only two PlantDoc training images remain; E2-E4
source-comparison proposals are marked insufficient. This stricter 3,038-image
scope is distinct from the original 42,941 conflict-only candidates.

Official source papers/reference pages and citation/checksum records are retained
under `reports/source_references/`; see the [license dossier](source-license-review.md).
No human reviewer was available, so G1-G4 remain pending. A real named reviewer
must explicitly accept intended noncommercial use, license uncertainties, inherited
source labels, and conservative exclusions/grouping before running finalization
with `--execute`. See the exact command in the [README](../README.md#engineer-1-candidate-handoff-and-engineer-2-preparation).

Execution creates approved input snapshots and G1-G3 bindings, then invokes the
official split validator under `data/manifests/release_v1/`. Its G4 acceptance
record remains pending for Engineer 1 integrity review and Engineer 2 acceptance.
The older manual workflow below remains available but must not be mixed with a
different candidate's hashes or silently substituted for this versioned release.

## Completed Tasks

### Pipeline Implementation (Phases 1-4)
- [x] Core CLI implemented and verified, including acquisition import and review-only inventory.
- [x] PlantVillage and PlantDoc acquired and verified: **54,305 + 2,578 = 56,883 images**, all readable.
- [x] Registry and inventory generated with source partition and checksum verification; sources remain pending approval.
- [x] All 66 source labels have review proposals: 13 clear PlantDoc naming equivalents; 15 ambiguous PlantDoc entries; 40 unmatched/source-only entries overall. These categories overlap.
- [x] Quality analysis complete: 3,222 flagged images; 1,263 duplicate groups with 6,608 memberships. The 18-worker run matches serial output byte-for-byte (191 seconds).
- [x] Review packet generated and rerun preservation verified; approval hashes match the actual review files.
- [x] Grouping audit: 40,490 PlantVillage images linked to publisher leaf IDs; 13,815 PlantVillage and 2,578 PlantDoc images require grouping decisions. There are 148 boundary-conflict components involving 13,716 images before exclusions/class selection.
- [x] Authorized conflict resolution: 148 original boundary-conflict components resolved through exclusions; 10,840 development images quarantined to protect original test components, plus 3,102 incompatible-proposed-label images; 42,941 candidates remain. No G1-G4 approval changed.
- [x] Website data replaces mandatory original smartphone collection: pinned PlantWild v2 archive verified; 300 unmodified originals sampled across six proposed disease classes; 32 overlap quarantines; 268 candidates with no detected public match. Labels, CC BY-NC-ND 4.0 use rights, and final E5 release remain pending.

### Review Packet Contents
All files written to `data/manifests/review/` and ready for human review:

| File | Purpose | Action Required |
|---|---|---|
| `mapping_review.csv` | Label mapping decisions | Classify each of 66 source labels as `approved` or `excluded`; fill `reviewed_by` |
| `quality_decisions.csv` | Per-image quality disposition | Mark all 56,883 images as `keep` or `exclude`; fill `reviewed_by` |
| `groups.csv` | Plant/leaf grouping status | Confirm PlantVillage leaf-map grouping; mark PlantDoc and unmatched PV as `grouped` or `singleton` |
| `source_license_review.csv` | License verification | Confirm observed license terms; set `approval_status` and fill `reviewed_by` |
| `approvals_proposed.json` | G1-G3 gate structure | Update hashes and approvals after reviews complete |
| `review_summary.json` | Statistical summary | Counts and coverage metadata |
| `boundary_conflicts.csv` | Transitive group/source-partition conflicts | Review and resolve before approved splitting |
| `HANDOFF.md` | Split command instructions | (Generated; see below) |

---

## Human Decisions Required

### G1: Source and License Approval
**Input:** `data/manifests/dataset_registry.csv`, `source_license_review.csv`, source evidence, and review `approvals_proposed.json`  
**Status:** Pending  
**Decision:** 
- Verify PlantVillage CC-BY-SA 3.0 and PlantDoc CC-BY 4.0 license terms
- Confirm observed_license in `source_license_review.csv` matches source declarations
- Mark each source as `approved` in the license review file
- Do NOT auto-approve; explicitly record approver name and timestamp

**Keys:**
- PlantVillage declares CC-BY-SA 3.0 on its dataset card, but the publisher loader calls this an assumption; resolve that uncertainty during source review.
- PlantDoc declares CC-BY 4.0 in its README/license; its internet-scraped images still require third-party rights consideration.
- External website evaluation: PlantWild v2 acquisition is complete; review publisher CC BY-NC-ND 4.0 use/attribution restrictions and underlying web-source rights. Original smartphone collection is no longer required.

### G2: Label Mapping Approval
**Input:** `mapping_review.csv` (all 66 source labels)  
**Status:** Pending  
**Coverage:** 
- **Approved mappings:** Every retained class must appear in both public sources
- **Clear naming equivalents:** 13 PlantDoc labels (for example, Apple Scab Leaf to Apple___Apple_scab). These are proposals, not reviewed diagnoses.
- **Ambiguous:** 15 PlantDoc labels requiring interpretation, including bare leaf labels and nonspecific disease names.
- **Unmatched/source-only:** 40 labels present in only one source or unmappable

**Decision Framework:**
- Approve only mappings supported by both sources; mark others as excluded
- Do not leave any proposal in "review" status for training
- Ambiguous labels require explicit human judgment, not heuristic resolution
- Record reviewer, decision timestamp, and rationale in the mapping template

**Key Constraint:** Mapping decisions propagate downstream—excluded labels must exclude all corresponding images from splits.

### G3: Quality and Duplicate Disposition
**Input:** `quality_decisions.csv` (all 56,883 images) with proposed flags  
**Status:** Pending  
**Analysis:** 
- Quality flags included: blur, darkness, overexposure, small size, aspect-ratio crop warning, grayscale detection
- Duplicate structure: 6,608 memberships across exact (SHA-256) and perceptual (pHash) groups
- The original combined leaf/duplicate graph contains 148 source-partition conflict components. Authorized exclusions in `data/manifests/resolution/` leave zero retained boundary/proposed-label conflicts. Missing grouping evidence and human quality approval still block a final isolation claim.
- PlantDoc leaf grouping is unavailable; PlantVillage uses publisher leaf-map IDs where exact class-specific matches exist. All group reviewers remain blank.

**Decision Framework:**
- Review proposed exclusions (quality flags, duplicates) for every image
- Decision values: `keep` or `exclude` (no other values)
- Flags alone are NOT exclusions; every flagged image must have explicit human disposition
- It is valid to exclude redundant or conflicting images and retain others with recorded reasons. Every retained connected group must remain in one partition; no original test image may move into development.
- Keep all images in the final dataset must have clean quality status or explicit keep decision despite flags

**Handoff to Engineer 2:**
- If image is excluded, all references must be removed from splits
- Splits must not contain any image marked `exclude` in final quality_decisions.csv
- Duplicate-group membership is immutable; cannot split group members across partitions

---

## Website Evaluation Candidates

Original smartphone collection is no longer required. `scripts/download_external_evaluation.py --per-class 50 --seed 42 --workers 18` acquires PlantWild v2 from its publisher-linked pinned archive, preserves originals and license/source evidence, and writes the separate candidate manifest, overlap audit, and report to `data/manifests/external/`. See the [data contract](data-contract.md#website-evaluation-record).

The 300-image fixed sample includes 32 quarantines; the 268 remaining candidates cover apple scab, grape black rot, potato early/late blight, and tomato early/late blight, with no healthy class. Screening uses all 56,883 public images and propagates quarantine across detected external duplicate links. No detected SHA/pHash match does not prove independent provenance. Labels are source-folder proposals, not reviewed diagnoses; rights are CC BY-NC-ND 4.0 pending use approval.

Never evaluate the candidate CSV wholesale. A future reviewed E5 release must exclude quarantines, require approved labels/licenses, restrict to model-supported classes, and record versions and remaining limitations. Keep it outside public split/training inputs. The public preprocessor rejects PlantWild v2; authorized deterministic evaluation is a later Engineer 3 responsibility after model freeze/G6. Legacy smartphone filenames remain optional compatibility only.

---

## Exact Command to Execute Splits (After G1-G3 Approval)

**Prerequisites:**
1. Complete mapping/group/license reviews in `data/manifests/review/`. Preserve generated resolution outputs; create `data/manifests/review/quality_decisions_final.csv` from `data/manifests/resolution/quality_decisions_resolved.csv` as a separately reviewed working copy. Review every keep/exclude decision and retain explicit conflict exclusion reasons.
2. Record actual source approval, `approved_by`, and `approved_at` in `data/manifests/dataset_registry.csv`.
3. Rerun `python scripts/build_review_packet.py` to refresh current hashes in `review_summary.json` without overwriting decisions.
4. Record G1-G3 approval in the review packet's `approvals_proposed.json` only after review. Bind G1 to the actual registry, G2 to mapping_review.csv, and G3 to quality_report.csv and **quality_decisions_final.csv**. The builder's original quality_decisions.csv hash is not this final copy's hash; compute the final decision hash explicitly. Record actual reviewer/date/evidence.
5. Confirm authorized conflict exclusions and resolve missing grouping decisions. Never alter original source partitions to make the split succeed.

**Single-line PowerShell command:**
```powershell
python -m plant_health split --mappings data/manifests/review/mapping_review.csv --groups data/manifests/review/groups.csv --decisions data/manifests/review/quality_decisions_final.csv --approvals data/manifests/review/approvals_proposed.json
```

**Post-execution verification:**
```powershell
Get-FileHash data/manifests/dataset_registry.csv -Algorithm SHA256
Get-FileHash data/manifests/review/mapping_review.csv -Algorithm SHA256
Get-FileHash data/manifests/quality_report.csv -Algorithm SHA256
Get-FileHash data/manifests/review/quality_decisions_final.csv -Algorithm SHA256
Get-FileHash data/manifests/splits/train.csv -Algorithm SHA256
```

**What this command does:**
1. Validates all G1-G3 approvals are recorded and hashes match input files
2. Generates source-aware, group-aware split manifests respecting original source boundaries
3. Outputs `train.csv`, `validation.csv`, `test_public.csv`, legacy `test_smartphone.csv`, and `split_report.json` under `data/manifests/splits`. The legacy smartphone file may be empty; PlantWild v2 stays in its separate external manifest, not this file.
4. Records seed, group isolation evidence, and version metadata
5. Produces audit log with any conflicts detected (source test boundaries, missing groups, boundary violations)

**Conflict Resolution Rules (Explicit, Audited Exclusions):**
- Source test images NEVER moved to training (original boundaries respected)
- Duplicate-group members kept together (same partition for all group members)
- Retained plant/leaf and duplicate connected groups must stay together; unresolved conflicts stop splitting.
- Missing grouping evidence for images → documented, not silently treated as singletons

---

## Key Operational Semantics

### Source Registry and License Approval (`G1`)
- **Registry location:** `data/manifests/dataset_registry.csv`; the split command above uses the review packet's `approvals_proposed.json` for G1-G3 gate evidence.
- **Input validation:** Each source acquisition.json must have `download_status="complete"` and `observed_license` defined
- **Approval semantics:** `approved_by` and `approved_at` fields are **required**; `approval_status` must be explicit "approved" (not inferred from presence of approvals)
- **Third-party restrictions:** The old Wikimedia experiment remains exploratory; the authorized PlantWild v2 website sample replaces smartphone collection but is not training data or proven independent.
- **Missing source papers/citations:** Do not auto-fetch; note as pending if required by attribution contracts

### Label Mapping Approval (`G2`)
- **Template:** All 66 source labels copied to `mapping_review.csv` with status "review"
- **Public-pair constraint:** Only approved labels with matches in BOTH sources can enter final training splits
- **Reviewer requirement:** Every approved/excluded label must have `reviewed_by` name and optional `notes`
- **Ambiguous handling:** 15 labels require explicit human judgment (not heuristic tie-breaking)
- **Downstream propagation:** Any label marked excluded → all images with that label removed from all splits

### Group Status and Plant/Leaf Semantics (`G3` partial)
- **PlantVillage:** Leaf-map.json keys provide grouping evidence; "grouped" only where match found; no invented IDs
- **PlantDoc:** Metadata unavailable; all entries marked "review" for human decision (singleton or reference external evidence)
- **Website evaluation:** Separate publisher/source metadata and duplicate-component IDs; a blank plant_group_id does not prove singleton status.
- **Review status:** "grouped" contains an evidence-based proposed or reviewed membership. It is not accepted until `reviewed_by` and `evidence` are populated. "singleton" requires explicit review with a blank group ID; "review" is pending.
- **Empty plant_group_id:** Not implicit singleton approval; must be explicitly marked reviewed_by before split

### Quality Decisions and Exclusion (`G3` partial)
- **Decision values:** "keep" or "exclude" only
- **Reviewer requirement:** Every final quality disposition requires `reviewed_by`; every retained image needs reviewed grouping. Excluded images need no invented grouping sign-off, but known links remain transitive constraints.
- **Duplicate-group consistency:** Individual exclusions are allowed with evidence. All retained connected members must occupy the same split.
- **Quality-flag semantics:** Flags are observations (blur, darkness, etc.); flags alone do not trigger exclusion without explicit human decision
- **Readable validation:** Unreadable/corrupt images cannot be retained; the pipeline rejects them until explicitly excluded, rather than silently deleting or excluding them.

### Split Output Validation
- **Counts:** Verify train/validation/test_public sum to expected retained images
- **Source balance:** Per-source/class breakdown recorded in audit
- **Duplicate isolation:** No duplicate-group member appears in multiple partitions
- **External protection:** PlantWild v2 is excluded from all public split inputs and development; legacy smartphone support is separate and optional.
- **Source-split fidelity:** Original PlantVillage/PlantDoc train/test boundaries documented (not silently violated)

---

## Handoff Checklist for Engineer 2

**Engineer 1 delivers to Engineer 2:**
- [ ] Versioned approved label mapping (G2 record).
- [ ] Versioned quality decisions and accepted grouping evidence (G3 record).
- [ ] Actual split manifests and `split_report.json` from an approved successful run.
- [ ] G4 integrity approval: seed, duplicate/group isolation evidence, and audit.
- [ ] Checksums for split artifacts and approved inputs.
- [ ] G1-G3 approval records with actual reviewers, dates, and evidence.

**Engineer 2 must verify before preprocessing:**
- Approve G4 by confirming: source boundaries respected, no test→train moves, duplicate groups isolated, all excluded labels removed
- Confirm handoff manifest rows reconcile with approved mappings and quality decisions
- Record G4 acceptance in the handoff record before preprocessing. G4 is manual, not granted by a successful command.
- Do NOT preprocess data or begin training until G4 formally accepted

**Engineer 3 receives frozen artifacts at G6:**
- Reviewed external website evaluation data remains outside model development until G6-authorized E5; candidate-manifest quarantines must never enter the release.
- Evaluation access is authorized at G6 after model/preprocessing freeze. G7 approves actual results afterward.

---

## Common Questions and Decisions

**Q: Can we auto-approve ambiguous labels if most images agree?**  
A: No. All 15 ambiguous labels require explicit human review and decision. Heuristic tie-breaking is not approved; every mapping decision must have reviewed_by and evidence.

**Q: Can we exclude a single image from a duplicate group and keep others?**  
A: Yes, with an explicit reason. All remaining related images must stay together, and original source boundaries still apply.

**Q: Can PlantDoc test images move to PV training to balance class distribution?**  
A: No. Original source test boundaries are immutable. If class balance requires additional training images, use approved mappings and quality decisions, not cross-source boundary violations.

**Q: Is original smartphone collection still required?**  
A: No. The user authorized website-sourced evaluation instead. The PlantWild v2 sample is prepared with original bytes, provenance/license evidence, and overlap quarantines. It still needs label/use approval and a frozen E5 release; do not call it original smartphone data or claim proven independence. The earlier tiny Commons experiment remains exploratory.

**Q: Can we infer group_status="singleton" for images with no plant_group_id?**  
A: No. Missing group_id requires explicit human review (checked evidence field). An empty group_id with group_status="review" means pending decision, not implicit approval.

---

## Completion Status

| Gate | Status | Evidence | Next Owner |
|---|---|---|---|
| G1 (source/license) | Pending | License observations in source_license_review.csv | Team review |
| G2 (mapping) | Pending | All 66 labels in mapping_review.csv; 13 clear, 15 ambiguous, 40 unmatched | Team review |
| G3 (quality/groups) | Pending | All 56,883 images in quality_decisions.csv; grouping in groups.csv | Team review |
| G4 (split integrity) | Pending | Split command ready; blocked until G1-G3 approved | Engineer 1 (after reviews) → Engineer 2 |
| G5+ | Blocked | Requires G4 and Engineer 2 acceptance | Engineer 2 (downstream) |

**Engineer 1 notes:** Candidate preparation and real original-file audits are executed; release activation tooling is implemented and readiness-checked. No G1-G4 signature was fabricated. Official release execution remains pending actual G1-G3 approval and subsequent G4 acceptance. Engineer 2's proposed settings, loaders/model setup, and synthetic CUDA forward checks are prepared, not trained-model results.
