"""Import completed official acquisitions into the dataset registry."""

import json
from datetime import datetime, timezone
from pathlib import Path

from .common import output_path, read_csv, relative, resolve, sha256, unique_rows, write_csv
from .registry import OFFICIAL_SOURCES, REGISTRY_FIELDS, evidence


def load_acquisition(source_dir: Path) -> dict:
    """Load and validate acquisition.json from a source directory."""
    acq_path = source_dir / "acquisition.json"
    if not acq_path.is_file():
        raise ValueError(f"acquisition.json not found in {source_dir}")
    
    with acq_path.open("r", encoding="utf-8") as stream:
        acq = json.load(stream)
    
    if acq.get("download_status") != "complete":
        raise ValueError(f"Acquisition download_status is {acq.get('download_status')}, not complete")
    
    if acq.get("source") != source_dir.name or not acq.get("version"):
        raise ValueError("Acquisition source/version does not match its directory")
    
    return acq


def extract_readme_and_license(root: Path, source: str, source_dir: Path, acq: dict) -> tuple[str, str, str, str]:
    """
    Extract README and license paths/checksums from provenance.
    
    Returns: (readme_path, readme_sha256, license_path, license_sha256)
    
    For plantvillage: README.md from HuggingFace contains license metadata
    For plantdoc: Separate README.md and LICENSE.txt files
    """
    provenance_dir = source_dir / "provenance"
    
    # Find README - plantvillage has README.md, plantdoc uses source/README.md
    readme_path_rel = None
    readme_sha256_val = ""
    
    if source == "plantvillage":
        readme_candidate = provenance_dir / "README.md"
        if readme_candidate.is_file():
            readme_path_rel = relative(root, readme_candidate)
            readme_sha256_val = sha256(readme_candidate)
    elif source == "plantdoc":
        readme_candidate = provenance_dir / "source" / "README.md"
        if readme_candidate.is_file():
            readme_path_rel = relative(root, readme_candidate)
            readme_sha256_val = sha256(readme_candidate)
    
    if not readme_path_rel:
        raise ValueError(f"Could not find README for {source} in {provenance_dir}")
    
    # Find license file
    license_path_rel = None
    license_sha256_val = ""
    
    if source == "plantvillage":
        # PlantVillage: README.md contains cc-by-sa-3.0 in YAML frontmatter
        license_candidate = provenance_dir / "README.md"
        if license_candidate.is_file():
            license_path_rel = relative(root, license_candidate)
            license_sha256_val = sha256(license_candidate)
    elif source == "plantdoc":
        # PlantDoc: Explicit LICENSE.txt file in provenance/source/
        license_candidate = provenance_dir / "source" / "LICENSE.txt"
        if license_candidate.is_file():
            license_path_rel = relative(root, license_candidate)
            license_sha256_val = sha256(license_candidate)
    
    if not license_path_rel:
        raise ValueError(f"Could not find license file for {source} in {provenance_dir}")
    
    return readme_path_rel, readme_sha256_val, license_path_rel, license_sha256_val


def build_registry_row(root: Path, source: str, source_dir: Path, acq: dict, 
                       readme_path: str, readme_sha256_val: str, 
                       license_path: str, license_sha256_val: str) -> dict[str, str]:
    """Build a registry row from acquisition data."""
    # Determine source URL - plantvillage uses HF, plantdoc uses GitHub
    if source == "plantvillage":
        source_url = "https://huggingface.co/datasets/mohanty/PlantVillage"
    elif source == "plantdoc":
        source_url = "https://github.com/pratikkayal/PlantDoc-Dataset"
    else:
        raise ValueError(f"Unknown source: {source}")
    
    if source_url not in OFFICIAL_SOURCES.get(source, []):
        raise ValueError(f"Source URL {source_url} not in OFFICIAL_SOURCES for {source}")
    
    raw_dir = relative(root, source_dir / "images")
    if not (source_dir / "images").is_dir():
        raise ValueError(f"Missing extracted images for {source}")
    
    # Extract archive info
    archive_data = acq.get("archive", {})
    archive_path = archive_data.get("path", "")
    archive_sha256_val = archive_data.get("sha256", "")
    
    if archive_path:
        archive_file = resolve(source_dir, archive_path.replace("\\", "/"))
        if not archive_file.is_relative_to(source_dir.resolve()):
            raise ValueError("Archive path escapes its source directory")
        archive_path, actual_checksum = evidence(root, archive_file)
        if actual_checksum != archive_sha256_val:
            raise ValueError(f"Archive checksum mismatch for {source}")
    else:
        raise ValueError(f"Archive evidence missing for {source}")
    log_path, log_checksum = evidence(root, source_dir / "acquisition.json")
    
    # Build row with all required fields
    row = dict.fromkeys(REGISTRY_FIELDS, "")
    row.update(
        source=source,
        source_url=source_url,
        raw_dir=raw_dir,
        license=acq.get("observed_license", ""),
        readme_path=readme_path,
        readme_sha256=readme_sha256_val,
        license_path=license_path,
        license_sha256=license_sha256_val,
        approval_status="pending",
        approved_by="",
        approved_at="",
        archive_path=archive_path,
        archive_sha256=archive_sha256_val,
        download_log_path=log_path,
        download_log_sha256=log_checksum,
        downloaded_at=acq.get("completed_at_utc", ""),
        registered_at=datetime.now(timezone.utc).isoformat(),
    )
    
    return row


def import_acquisitions(root: Path, registry_path: Path) -> None:
    """Import all completed acquisitions into the registry."""
    target = output_path(root, registry_path)
    raw_root = root / "data/raw"
    
    # Load existing registry
    rows = read_csv(target, REGISTRY_FIELDS) if target.exists() else []
    existing_sources = unique_rows(rows, ("source",), "registry")
    
    # Directories that are already registered
    registered_dirs = set()
    for row in rows:
        reg_dir = resolve(root, row["raw_dir"])
        registered_dirs.add(reg_dir)
    
    # Find acquisition directories (plantvillage, plantdoc)
    acquired_sources = []
    for source in ["plantvillage", "plantdoc"]:
        source_dir = raw_root / source
        if not source_dir.is_dir():
            continue
        
        acq_path = source_dir / "acquisition.json"
        if not acq_path.is_file():
            continue
        
        # Load and validate acquisition
        acq = load_acquisition(source_dir)
        
        # Extract readme and license
        readme_path, readme_sha256_val, license_path, license_sha256_val = extract_readme_and_license(
            root, source, source_dir, acq
        )
        
        # Build registry row
        row = build_registry_row(
            root, source, source_dir, acq,
            readme_path, readme_sha256_val,
            license_path, license_sha256_val
        )
        if (source,) in existing_sources:
            previous = existing_sources[(source,)]
            for field in ("raw_dir", "source_url", "archive_path", "archive_sha256"):
                if previous[field] != row[field]:
                    raise ValueError(f"Existing {source} registry {field} conflicts with acquisition")
            print(f"Source {source} already registered; existing decisions preserved")
            continue
        
        # Check for directory conflicts
        raw_dir = resolve(root, row["raw_dir"])
        if any(raw_dir.is_relative_to(other) or other.is_relative_to(raw_dir) for other in registered_dirs):
            raise ValueError(f"Source directory {raw_dir} conflicts with registered directories")
        
        rows.append(row)
        registered_dirs.add(raw_dir)
        acquired_sources.append((source, row))
        print(f"Imported {source}: {row['raw_dir']} (license: {row['license']}, status: pending)")
    
    if not acquired_sources:
        print("No new acquisitions to import")
        return
    
    # Write updated registry
    write_csv(root, target, REGISTRY_FIELDS, rows)
    
    # Append to checksums.sha256 and download_log.txt in manifests directory
    checksum_path = output_path(root, target.parent / "checksums.sha256")
    log_path = output_path(root, target.parent / "download_log.txt")
    
    for source, row in acquired_sources:
        if row["archive_path"]:
            with checksum_path.open("a", encoding="utf-8") as stream:
                stream.write(f"{row['archive_sha256']}  {row['archive_path']}\n")
        
        with log_path.open("a", encoding="utf-8") as stream:
            stream.write(
                f"{row['registered_at']} IMPORT_ACQUISITION source={source} "
                f"url={row['source_url']} archive_sha256={row['archive_sha256'] or 'not-supplied'} "
                f"download_log={row['download_log_path']}; pending human approval\n"
            )
    
    print(f"Registry updated with {len(acquired_sources)} source(s)")
