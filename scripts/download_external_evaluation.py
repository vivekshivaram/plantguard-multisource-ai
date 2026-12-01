"""Acquire publisher-linked PlantWild v2 originals for external evaluation, not training."""

import argparse
import hashlib
import io
import json
import os
import shutil
import zipfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

from download_official_datasets import digest, safe_parts, store, store_json, transfer, utc
from plant_health.common import Components, MANIFEST_FIELDS, filesystem_root, read_csv, relative, sha256, write_csv, write_json
from plant_health.quality import inspect_record

REVISION = "527a72eb8f00c95e41698bb09d982c7d4625dce3"
ARCHIVE_SIZE = 1640342849
ARCHIVE_SHA256 = "5c3fd0c6ecf9a346c9d2dd03ff47769c71e581eb1170a68477d718ab43cfee5b"
PUBLISHER = "https://tqwei05.github.io/PlantWild/"
SOURCE = "https://huggingface.co/datasets/uqtwei2/PlantWild"
CLASSES = {
    "apple scab": "Apple___Apple_scab", "grape black rot": "Grape___Black_rot",
    "potato early blight": "Potato___Early_blight", "potato late blight": "Potato___Late_blight",
    "tomato early blight": "Tomato___Early_blight", "tomato late blight": "Tomato___Late_blight",
}


def acquire(root: Path):
    base = root / "data/raw/external_test/plantwild_v2"
    (base / "provenance").mkdir(parents=True, exist_ok=True)
    archive = base / "archives/plantwild_v2.zip"
    if not archive.exists() and shutil.disk_usage(base).free < 4 * 1024 ** 3:
        raise OSError("At least 4 GiB free disk required for the external archive and sample")
    records = []
    for url, filename in (
        (PUBLISHER, "publisher.html"),
        (f"{SOURCE}/resolve/{REVISION}/README.md", "README.md"),
        (f"https://huggingface.co/api/datasets/uqtwei2/PlantWild/tree/{REVISION}?recursive=true&expand=false", "tree.json"),
        ("https://creativecommons.org/licenses/by-nc-nd/4.0/", "license.html"),
    ):
        records.append(transfer(base, url, base / "provenance" / filename))
    tree = json.loads((base / "provenance/tree.json").read_bytes())
    record = next(row for row in tree if row["path"] == "plantwild_v2.zip")
    if record["size"] != ARCHIVE_SIZE or record["lfs"]["oid"] != ARCHIVE_SHA256:
        raise ValueError("Pinned upstream archive metadata changed")
    records.append(transfer(base, f"{SOURCE}/resolve/{REVISION}/plantwild_v2.zip?download=true",
                            archive, ARCHIVE_SIZE, expected_sha256=ARCHIVE_SHA256))
    evidence = dict(source="plantwild_v2", source_url=SOURCE, publisher_url=PUBLISHER, revision=REVISION,
                    observed_license="CC-BY-NC-ND-4.0", license_status="pending_use_review",
                    constraints="Noncommercial, no derivatives; preserve originals; no training or redistribution of modified images.",
                    archive_sha256=digest(archive), archive_bytes=archive.stat().st_size, downloaded_at=utc(), downloads=records,
                    purpose="external_evaluation_candidate_not_original_smartphone_collection",
                    independence="Unproven until overlap and provenance checks; do not claim independent field collection")
    marker = base / "acquisition.json"
    if not marker.exists():
        store_json(marker, evidence)
    print(f"Verified external archive: {archive.stat().st_size:,} bytes", flush=True)
    return base, archive


def sample_and_audit(root: Path, base: Path, archive: Path, per_class: int, seed: int, workers: int, refresh_audit: bool = False):
    if per_class < 1 or workers < 1:
        raise ValueError("Per-class count and workers must be positive")
    public_path = root / "data/manifests/quality_report.csv"
    public = read_csv(public_path, MANIFEST_FIELDS)
    if not public:
        raise ValueError("Public quality analysis is required before external overlap screening")
    provenance = json.loads(public_path.with_suffix(".meta.json").read_text())
    if provenance.get("quality_sha256") != sha256(public_path):
        raise ValueError("Public quality report changed; rerun quality analysis")
    destination = root / "data/manifests/external"
    report_path = destination / "external_evaluation_report.json"
    configuration = dict(revision=REVISION, archive_sha256=ARCHIVE_SHA256, per_class=per_class, seed=seed,
                         classes=CLASSES, public_quality_sha256=sha256(public_path), phash_distance=6)
    if report_path.exists():
        report = json.loads(report_path.read_text())
        if report["configuration"] != configuration:
            raise ValueError("Existing external sample has different configuration; preserve its evaluation protocol")
        for name, checksum in report["output_sha256"].items():
            if name not in {"test_external_candidates.csv", "overlap_matches.csv"} or sha256(destination / name) != checksum:
                raise ValueError("External manifest was edited; reconcile the frozen sample explicitly")
        for row in read_csv(destination / "test_external_candidates.csv", MANIFEST_FIELDS):
            if sha256(root / row["original_path"]) != row["sha256"]:
                raise ValueError("External original image changed")
        print(f"Verified frozen sample: {report['sampled_images']} originals, {report['quarantined_images']} quarantined", flush=True)
        if not refresh_audit:
            return
    rows = []
    with zipfile.ZipFile(archive) as zipped:
        by_class = {label: [] for label in CLASSES}
        for member in zipped.infolist():
            parts = safe_parts(member.filename)
            if (not member.is_dir() and len(parts) == 3 and parts[0] == "plantwild_v2"
                    and parts[1] in CLASSES and Path(parts[2]).suffix.lower() in {".jpg", ".jpeg", ".png"}):
                if (member.external_attr >> 16) & 0o170000 == 0o120000 or member.file_size > 25 * 1024 ** 2:
                    raise ValueError("Unsupported external archive image")
                by_class[parts[1]].append(member)
        for label, entries in sorted(by_class.items()):
            if len(entries) < per_class:
                raise ValueError(f"Not enough images for the prespecified sample: {label}: {len(entries)}")
            selected = sorted(entries, key=lambda member: hashlib.sha256(f"{seed}:{member.filename}".encode()).hexdigest())[:per_class]
            for member in selected:
                payload = zipped.read(member)
                identifier = "plantwild-" + hashlib.sha256(f"{REVISION}:{member.filename}".encode()).hexdigest()[:24]
                path = base / "images" / f"{identifier}{Path(member.filename).suffix.lower()}"
                store(path, payload)
                with Image.open(io.BytesIO(payload)) as image:
                    dimensions = dict(width=str(image.width), height=str(image.height), channels=str(len(image.getbands())), format=image.format or "")
                row = dict.fromkeys(MANIFEST_FIELDS, "")
                row.update(dimensions)
                row.update(image_id=identifier, source="plantwild_v2", original_path=relative(root, path), original_label=label,
                           crop_original=label.split()[0], disease_original=" ".join(label.split()[1:]), standard_label=CLASSES[label],
                           source_split="external", project_split="test_external", file_size=str(len(payload)),
                           sha256=hashlib.sha256(payload).hexdigest(), label_status="review", license="CC-BY-NC-ND-4.0", source_url=SOURCE,
                           archive_member=member.filename, publisher_url=PUBLISHER, license_url="https://creativecommons.org/licenses/by-nc-nd/4.0/",
                           label_evidence="Publisher class-folder annotation; not independently verified diagnosis", eligibility="pending_review")
                rows.append(row)
    workers = min(workers, os.cpu_count() or 1, 61, len(rows))
    print(f"Screening {len(rows)} external originals using {workers} processes against {len(public):,} public images...", flush=True)
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for row, properties in zip(rows, pool.map(inspect_record, ((root, row) for row in rows), chunksize=8)):
            row.update(properties)
    valid_public = [row for row in public if row["phash"]]
    hashes = np.array([int(row["phash"], 16) for row in valid_public], dtype=np.uint64)
    public_exact = {}
    for row in public:
        public_exact.setdefault(row["sha256"], []).append(row["image_id"])
    popcount = np.array([value.bit_count() for value in range(256)], dtype=np.uint8)
    external_hashes = np.array([int(row["phash"], 16) if row["phash"] else 0 for row in rows], dtype=np.uint64)
    components = Components([row["image_id"] for row in rows])
    matches = []
    direct_overlap = set()
    for index, row in enumerate(rows):
        exact = set(public_exact.get(row["sha256"], []))
        nearby = {}
        if row["phash"]:
            distances = popcount[np.bitwise_xor(hashes, external_hashes[index]).view(np.uint8).reshape(-1, 8)].sum(axis=1)
            nearby = {valid_public[int(position)]["image_id"]: int(distances[position]) for position in np.flatnonzero(distances <= 6)}
        for identifier in sorted(exact | set(nearby)):
            matches.append(dict(external_image_id=row["image_id"], public_image_id=identifier,
                                match_type="exact_sha256" if identifier in exact else "near_phash", distance=nearby.get(identifier, "")))
            direct_overlap.add(row["image_id"])
        for other in rows[:index]:
            if row["sha256"] == other["sha256"] or (row["phash"] and other["phash"] and (int(row["phash"], 16) ^ int(other["phash"], 16)).bit_count() <= 6):
                components.union(row["image_id"], other["image_id"])
    lookup = {row["image_id"]: row for row in rows}
    for members in components.groups():
        contaminated = bool(set(members) & direct_overlap)
        incompatible = len({lookup[identifier]["standard_label"] for identifier in members}) > 1
        for identifier in members:
            row = lookup[identifier]
            row["component_id"] = "external-" + members[0]
            reasons = []
            if contaminated:
                reasons.append("connected to exact/perceptual public-data match")
            if incompatible:
                reasons.append("incompatible labels within external duplicate component")
            if row["readable"] != "true":
                reasons.append("unreadable original")
            row["overlap_status"] = "quarantine" if reasons else "no_detected_public_match"
            row["quarantine_reason"] = "; ".join(reasons)
            row["eligibility"] = "excluded_overlap_or_quality" if reasons else "pending_label_license_and_model_freeze_review"
    manifest = destination / "test_external_candidates.csv"
    fields = MANIFEST_FIELDS + ["archive_member", "publisher_url", "license_url", "label_evidence", "component_id", "overlap_status", "quarantine_reason", "eligibility"]
    if not refresh_audit and (manifest.exists() or (destination / "overlap_matches.csv").exists()):
        raise ValueError("Partial external manifests exist; reconcile them before writing a frozen sample")
    if refresh_audit and not report_path.exists() and (manifest.exists() or (destination / "overlap_matches.csv").exists()):
        raise ValueError("Cannot refresh unverified partial external artifacts")
    write_csv(root, manifest, fields, rows)
    overlap_path = destination / "overlap_matches.csv"
    write_csv(root, overlap_path, ["external_image_id", "public_image_id", "match_type", "distance"], matches)
    quarantined = sum(row["overlap_status"] == "quarantine" for row in rows)
    report = dict(configuration=configuration, sampled_images=len(rows), quarantined_images=quarantined,
                  no_detected_match_candidates=len(rows) - quarantined, overlap_matches=len(matches),
                  sampled_per_class=dict(Counter(row["standard_label"] for row in rows)),
                  no_detected_match_per_class=dict(Counter(row["standard_label"] for row in rows if row["overlap_status"] != "quarantine")),
                  purpose="Website-sourced external evaluation candidates replacing mandatory original smartphone collection",
                  approval_status="Pending license/use, class mapping, and frozen-model release review; no training use",
                  independence="Not established: web sources may share content; SHA256/pHash cannot prove provenance independence",
                  output_sha256={path.name: sha256(path) for path in (manifest, overlap_path)})
    write_json(root, report_path, report)
    print(f"Sampled {len(rows)} originals; quarantined {quarantined}; {len(rows)-quarantined} candidates have no detected public match. Labels/license release remain pending.", flush=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--per-class", type=int, default=50)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--workers", type=int, default=18)
    parser.add_argument("--refresh-audit", action="store_true", help="Rebuild only a checksum-verified unchanged sample/audit; edited manifests are never overwritten")
    args = parser.parse_args(argv)
    if args.per_class < 1 or args.workers < 1:
        parser.error("--per-class and --workers must be positive")
    root = filesystem_root(args.root)
    base, archive = acquire(root)
    sample_and_audit(root, base, archive, args.per_class, args.seed, args.workers, args.refresh_audit)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())