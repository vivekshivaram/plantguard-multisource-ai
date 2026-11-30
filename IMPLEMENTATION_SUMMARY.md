# DELIVERABLES: scripts/build_review_packet.py

## Summary
Implemented complete review packet generator for Engineer 1's quality and grouping phase (Phase 4 of data pipeline). The script reads generated data outputs and produces human-review templates with zero overwrite protection.

## Files Delivered
1. **scripts/build_review_packet.py** (245 lines) - Main implementation
2. **scripts/BUILD_REVIEW_PACKET_SCHEMA.md** - Complete schema documentation

## Key Features
✓ **Non-overwriting**: Existing review files are preserved; human decisions never lost  
✓ **Deterministic**: Output hashes support change detection after human edits  
✓ **Pragmatic**: Uses stdlib + plant_health utilities; no invented metrics or test code  
✓ **Source-aware**: PlantVillage uses leaf-map.json; PlantDoc/smartphone handled separately  
✓ **Efficient**: O(n) linear scan over ~57K images; dictionaries for O(1) lookups  

## Command Usage

### Basic (uses defaults)
```bash
python scripts/build_review_packet.py --root .
```

### Custom paths
```bash
python scripts/build_review_packet.py \
  --root /path/to/project \
  --inventory data/manifests/image_inventory.csv \
  --quality data/manifests/quality_report.csv \
  --output-dir data/manifests/review
```

### Help
```bash
python scripts/build_review_packet.py --help
```

## Input Requirements
Script reads **generated pipeline outputs** (created by previous `python -m plant_health` stages):
- `data/manifests/image_inventory.csv` — from `inventory` command
- `data/manifests/label_mapping_proposed.csv` — from `propose-labels` command
- `data/manifests/quality_report.csv` — from `quality` command  
- `data/manifests/duplicate_groups.csv` — from `quality` command
- Source metadata: `data/raw/*/acquisition.json`
- Leaf grouping: `data/raw/plantvillage/provenance/leaf_grouping/leaf-map.json`

## Output Files (data/manifests/review/)

### mapping_review.csv
- Copy of label proposals with blank `reviewed_by`
- Human fills: `reviewed_by` and confirms/rejects `standard_label`
- **Preservation:** If exists, NOT overwritten; prior review retained

### quality_decisions.csv  
- One row per image: `image_id, decision=review, reviewed_by=blank, reason`
- Reason includes quality flags (blur, dark, overexposed, etc.) and duplicate group IDs
- **Preservation:** If exists, NOT overwritten

### groups.csv
- PlantVillage: Attempts to match leaf-map.json keys; `group_status=grouped` only for confirmed matches
- PlantDoc/smartphone: `group_status=review` with evidence "metadata unavailable"
- **Never invents group IDs** — empty if no match found
- **Preservation:** If exists, NOT overwritten

### source_license_review.csv
- Extracted from acquisition.json: `source, observed_license, uncertainty, approval_status=pending, reviewed_by=blank`
- **Preservation:** If exists, NOT overwritten

### approvals_proposed.json
- Approval gate structure: `{"G1": {...}, "G2": {...}, "G3": {...}}`
- All gates: `status=pending, reviewed_by=blank, reviewed_at=blank`
- Includes `input_sha256` hashes for integrity tracking after human edits
- **Preservation:** If exists, NOT overwritten

### review_summary.json
- Statistics: `total_images, by_source, quality_flagged, duplicate_groups, review_status`
- **Preservation:** If exists, NOT overwritten

### HANDOFF.md
- Instructions for next steps after human review
- Exact command to run `python -m plant_health split` after human decisions
- **Preservation:** If exists, NOT overwritten

## Schema Assumptions & Design Decisions

### Image ID Format
24-character SHA256 prefix of `"source:original_path"` — matches inventory.py generation

### Quality Flags (from quality.py)
Semicolon-separated: `blur|dark|overexposed|small|possible_crop|grayscale`  
- **blur:** Laplacian variance < 80
- **dark:** Mean brightness < 35  
- **overexposed:** ≥35% pixels intensity > 250
- **small:** Minimum dimension < 128
- **possible_crop:** Aspect ratio > 3
- **grayscale:** Color channels ≤ 2

### Duplicate Group Matching
- **Exact:** SHA256 match (always grouped)
- **Near-exact:** perceptual hash Hamming distance ≤ 6 (configurable via `quality --phash-distance`)

### PlantVillage Leaf-Map Matching
- Loads `leaf-map.json` as `{"<leaf_key>": ["<label>:::sequence_id", ...], ...}`
- Matches leaf_key as substring in image path (heuristic)
- Marks `group_status=grouped` only for confirmed matches
- **No invented IDs:** Empty `plant_group_id` if no match found

### PlantDoc Handling
- No metadata leaf grouping available from source
- All rows: `group_status=review, plant_group_id=blank, evidence="PlantDoc leaf grouping metadata unavailable"`
- Do NOT invent IDs; defer to human reviewer

### License Review
- Extracts `observed_license` and `license_uncertainty` from acquisition.json
- Initial `approval_status=pending` for all sources
- Human updates to "approved" or "rejected" with evidence

## Integration Notes

### Prerequisites
- Python 3.11+
- plant_health package available (from src/)
- Pipeline stages completed: inventory → propose-labels → quality
- Generated files must exist in expected locations

### After Human Review
1. Update reviewed files in `data/templates/` and `data/manifests/review/`
2. Recompute hashes and update `configs/approvals.json`
3. Run approved split command per HANDOFF.md instructions
4. Hand off to Engineer 2 (preprocessing) with approved manifests

### Error Handling
- Missing input files: Raises ValueError with file path
- Malformed CSV: Raises ValueError with row number and field info
- JSON parse errors: Silently returns empty dict (graceful degradation)
- File preservation: Logs "Preserving existing {filename}" for each skipped output

## Testing & Validation
- No test suite added (per user request)
- Validated with Pylance: 0 errors
- 245 lines (under 250 pragmatic target)
- Uses stdlib + imported plant_health utilities only

## Documentation Pointers
- Schema details: See BUILD_REVIEW_PACKET_SCHEMA.md
- Command workflow: Run script → review → update approvals → run split
- Quality metrics: See quality.py inspect_image() and duplicate_components()
- Registry/approval gates: See splitting.py require_approvals()
