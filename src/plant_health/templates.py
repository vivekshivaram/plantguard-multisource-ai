"""Non-overwriting project initialization and human-review schemas."""

from pathlib import Path

from .common import output_path, write_csv, write_json
from .registry import OFFICIAL_SOURCES, REGISTRY_FIELDS

MAPPING_FIELDS = ["source", "original_label", "standard_label", "label_status", "reviewed_by", "notes"]
GROUP_FIELDS = ["image_id", "source", "plant_group_id", "group_status", "reviewed_by", "evidence"]
DECISION_FIELDS = ["image_id", "decision", "reviewed_by", "reason"]
SMARTPHONE_FIELDS = [
    "image_id", "file_name", "standard_label", "crop", "disease", "healthy_or_diseased",
    "collector", "capture_date", "phone_model", "location_type", "plant_group_id",
    "label_confidence", "consent_source", "notes", "review_status",
]


def initialize(root: Path) -> None:
    for directory in ("data/raw/plantvillage", "data/raw/plantdoc", "data/raw/smartphone",
                      "data/manifests", "data/processed", "data/templates", "configs", "models", "reports"):
        (root / directory).mkdir(parents=True, exist_ok=True)
    schemas = {
        "data/manifests/dataset_registry.csv": REGISTRY_FIELDS,
        "data/templates/approved_mappings.csv": MAPPING_FIELDS,
        "data/templates/groups.csv": GROUP_FIELDS,
        "data/templates/quality_decisions.csv": DECISION_FIELDS,
        "data/templates/smartphone_metadata.csv": SMARTPHONE_FIELDS,
    }
    for name, fields in schemas.items():
        path = output_path(root, name)
        if not path.exists():
            write_csv(root, path, fields, [])
    configs = {
        "configs/official_sources.json": OFFICIAL_SOURCES,
        "configs/approvals.json": {
            gate: {"status": "pending", "reviewed_by": "", "reviewed_at": "", "evidence": "",
                   "input_sha256": dict.fromkeys(inputs, "")}
            for gate, inputs in {"G1": ["registry"], "G2": ["mappings"], "G3": ["quality", "decisions"]}.items()
        },
    }
    for name, content in configs.items():
        path = output_path(root, name)
        if not path.exists():
            write_json(root, path, content)
    print(f"Initialized directories and missing templates under {root}; existing files preserved.")