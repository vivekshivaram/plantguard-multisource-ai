"""Conservative naming proposals; human review always required."""

import re
from collections import defaultdict
from pathlib import Path

from .common import read_csv, write_csv
from .templates import MAPPING_FIELDS


def normalize(label: str, source: str | None = None) -> str:
    """Normalize label to standard form; backward-compatible default behavior.
    
    Args:
        label: Original label text.
        source: Optional source name for source-specific normalization.
        
    Returns:
        Normalized label (e.g., "tomato___bacterial_spot") or empty string.
    """
    text = label.lower().strip()
    text = text.replace("bell_pepper", "pepper").replace("bell pepper", "pepper")
    text = text.replace("pepper,_bell", "pepper").replace("corn_(maize)", "corn")
    text = text.replace("cherry_(including_sour)", "cherry")
    text = re.sub(r"\b(leaves|leaf)\b", " ", text.replace("_", " "))
    text = re.sub(r"[^a-z0-9]+", "_", text).strip("_")
    crops = {"apple", "blueberry", "cherry", "corn", "grape", "orange", "peach", "pepper",
             "potato", "raspberry", "soybean", "squash", "strawberry", "tomato"}
    crop, _, disease = text.partition("_")
    if crop not in crops:
        return ""
    if not disease:
        return ""
    return f"{crop}___{disease}"


# Source-specific conservative mappings from plantdoc to plantvillage equivalents.
# Only includes mappings with clear semantic equivalence; ambiguous cases excluded.
_PLANTDOC_CONSERVATIVE = {
    # Clear disease-specific mappings (high confidence)
    "Apple Scab Leaf": "Apple___Apple_scab",
    "Corn Gray leaf spot": "Corn_(maize)___Cercospora_leaf_spot Gray_leaf_spot",
    "Potato leaf early blight": "Potato___Early_blight",
    "Potato leaf late blight": "Potato___Late_blight",
    "Squash Powdery mildew leaf": "Squash___Powdery_mildew",
    "Tomato Early blight leaf": "Tomato___Early_blight",
    "Tomato Septoria leaf spot": "Tomato___Septoria_leaf_spot",
    "Tomato leaf bacterial spot": "Tomato___Bacterial_spot",
    "Tomato leaf late blight": "Tomato___Late_blight",
    "Tomato leaf mosaic virus": "Tomato___Tomato_mosaic_virus",
    "Tomato mold leaf": "Tomato___Leaf_Mold",
    "Tomato two spotted spider mites leaf": "Tomato___Spider_mites Two-spotted_spider_mite",
    "grape leaf black rot": "Grape___Black_rot",
}

# Candidate mappings requiring human verification (ambiguous or uncertain disease type).
_PLANTDOC_CANDIDATES = {
    # Bare crop leaves: probably healthy but not explicitly stated
    "Apple leaf": {"candidates": ["Apple___healthy"], "note": "Bare 'Apple leaf' implies healthy but not explicitly stated; verify dataset intent."},
    "Bell_pepper leaf": {"candidates": ["Pepper,_bell___healthy"], "note": "Bare 'Bell_pepper leaf' likely healthy; confirm no disease is present."},
    "Blueberry leaf": {"candidates": ["Blueberry___healthy"], "note": "Bare 'Blueberry leaf' likely healthy; confirm no disease is present."},
    "Cherry leaf": {"candidates": ["Cherry_(including_sour)___healthy"], "note": "Bare 'Cherry leaf' likely healthy; confirm no disease is present."},
    "Peach leaf": {"candidates": ["Peach___healthy"], "note": "Bare 'Peach leaf' likely healthy; confirm no disease is present."},
    "Raspberry leaf": {"candidates": ["Raspberry___healthy"], "note": "Bare 'Raspberry leaf' likely healthy; confirm no disease is present."},
    "Soyabean leaf": {"candidates": ["Soybean___healthy"], "note": "Bare 'Soyabean leaf' likely healthy; confirm no disease is present. Note: plantdoc spells 'Soyabean' vs plantvillage 'Soybean'."},
    "Strawberry leaf": {"candidates": ["Strawberry___healthy"], "note": "Bare 'Strawberry leaf' likely healthy; confirm no disease is present."},
    "Tomato leaf": {"candidates": ["Tomato___healthy"], "note": "Bare 'Tomato leaf' likely healthy; confirm no disease is present."},
    "grape leaf": {"candidates": ["Grape___healthy"], "note": "Bare 'grape leaf' likely healthy; confirm no disease is present."},
    
    # Generic or ambiguous disease names
    "Apple rust leaf": {"candidates": ["Apple___Cedar_apple_rust"], "note": "Generic 'rust' could refer to Cedar apple rust; plantvillage has only Cedar_apple_rust, not generic rust."},
    "Bell_pepper leaf spot": {"candidates": ["Pepper,_bell___Bacterial_spot"], "note": "Generic 'leaf spot' likely refers to Bacterial_spot but other leaf spot diseases exist; verify."},
    "Corn leaf blight": {"candidates": ["Corn_(maize)___Northern_Leaf_Blight"], "note": "Generic 'leaf blight' could be Northern Leaf Blight (most common) or other blight types. Verify disease specificity."},
    "Corn rust leaf": {"candidates": ["Corn_(maize)___Common_rust_"], "note": "Likely Common rust; plantvillage has Common_rust_ (with trailing underscore). Confirm."},
    "Tomato leaf yellow virus": {"candidates": ["Tomato___Tomato_Yellow_Leaf_Curl_Virus"], "note": "Similar but distinct viruses exist. 'yellow virus' may refer to Yellow Leaf Curl or other yellowing viruses; verify exact pathogen."},
}


def propose(root: Path, inventory_path: Path, output: Path, unmatched: Path) -> None:
    """Generate conservative label mapping proposals from actual dataset labels.
    
    Reads inventory of original labels per source and proposes mappings to standard
    labels only where semantic equivalence is clear. Ambiguous or unmatched labels
    are flagged for human review. All proposals have label_status='review' and blank
    reviewed_by.
    
    Args:
        root: Project root path.
        inventory_path: Path to inventory CSV with columns [source, original_label].
        output: Output path for proposed mappings CSV.
        unmatched: Output path for unmatched/ambiguous labels CSV.
        
    Outputs:
        - output: label_mapping_proposed.csv with all public labels and proposed standards.
        - unmatched: unmatched_labels.csv with labels requiring human review.
    """
    inventory = read_csv(inventory_path, ["source", "original_label"])
    pairs = sorted({(row["source"], row["original_label"]) for row in inventory if row["source"] in {"plantvillage", "plantdoc"}})
    if not pairs:
        raise ValueError("No public labels available for mapping proposals.")
    
    rows = []
    unmatched_rows = []
    
    for source, label in pairs:
        row = {
            "source": source,
            "original_label": label,
            "standard_label": "",
            "label_status": "review",
            "reviewed_by": "",
            "notes": "",
        }
        
        if source == "plantvillage":
            # PlantVillage labels are already in standard form; pass through.
            row["standard_label"] = label
            row["notes"] = "PlantVillage official label; already in standard form."
            rows.append(row)
        elif source == "plantdoc":
            # PlantDoc: use conservative mapping or flag as candidate/unmatched.
            if label in _PLANTDOC_CONSERVATIVE:
                row["standard_label"] = _PLANTDOC_CONSERVATIVE[label]
                row["notes"] = "Clear semantic equivalence; verify class definition."
                rows.append(row)
            elif label in _PLANTDOC_CANDIDATES:
                info = _PLANTDOC_CANDIDATES[label]
                candidates = info.get("candidates", [])
                note = info.get("note", "Ambiguous mapping; review required.")
                row["notes"] = note + (f" Candidate(s): {'; '.join(candidates)}." if candidates else "")
                # Leave standard_label blank for genuinely ambiguous cases
                rows.append(row)
                unmatched_rows.append(row)
            else:
                # Unexpected label not in conservative or candidate lists
                row["notes"] = f"Unexpected label not in known plantdoc set; verify source or exclude."
                rows.append(row)
                unmatched_rows.append(row)
        else:
            # Other sources (e.g., external_web, smartphone) are excluded per request.
            continue
    
    shared_sources: dict[str, set[str]] = defaultdict(set)
    for row in rows:
        if row["standard_label"]:
            shared_sources[row["standard_label"]].add(row["source"])
    for row in rows:
        if row["standard_label"] and len(shared_sources[row["standard_label"]]) < 2:
            row["notes"] += " No confirmed naming equivalent in both public sources; review or exclude."
            if row not in unmatched_rows:
                unmatched_rows.append(row)
    write_csv(root, output, MAPPING_FIELDS, rows)
    write_csv(root, unmatched, MAPPING_FIELDS, unmatched_rows)
    
    mapped_count = len([r for r in rows if r["standard_label"]])
    unmatched_count = len(unmatched_rows)
    plantvillage_count = len([r for r in rows if r["source"] == "plantvillage"])
    plantdoc_clear = len([r for r in rows if r["source"] == "plantdoc" and r["standard_label"]])
    plantdoc_ambiguous = len([r for r in unmatched_rows if r["source"] == "plantdoc"])
    
    print(f"Label mapping proposals generated:")
    print(f"  PlantVillage (official): {plantvillage_count} labels")
    print(f"  PlantDoc clear mappings: {plantdoc_clear}")
    print(f"  PlantDoc ambiguous/unmatched: {plantdoc_ambiguous}")
    print(f"  Total mapped: {mapped_count}; uncertain (review required): {unmatched_count}")
    print(f"  All proposals have label_status='review' and reviewed_by='' (no auto-approval).")