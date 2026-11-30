"""Register locally acquired data without downloading or changing it."""

from datetime import datetime, timezone
from pathlib import Path

from .common import output_path, read_csv, relative, resolve, sha256, unique_rows, write_csv

OFFICIAL_SOURCES = {
    "plantvillage": [
        "https://github.com/spMohanty/PlantVillage-Dataset",
        "https://huggingface.co/datasets/mohanty/PlantVillage",
    ],
    "plantdoc": ["https://github.com/pratikkayal/PlantDoc-Dataset"],
    "smartphone": ["team://collection"],
}
REGISTRY_FIELDS = [
    "source", "source_url", "raw_dir", "license", "readme_path", "readme_sha256",
    "license_path", "license_sha256", "approval_status", "approved_by", "approved_at",
    "archive_path", "archive_sha256", "download_log_path", "download_log_sha256",
    "downloaded_at", "registered_at",
]


def evidence(root: Path, value: str | Path) -> tuple[str, str]:
    path = resolve(root, value)
    if not path.is_file() or path.stat().st_size == 0:
        raise ValueError(f"Evidence must be an existing nonempty file: {path}")
    return relative(root, path), sha256(path)


def load_registry(root: Path, path: Path, allow_pending: bool = False) -> list[dict[str, str]]:
    rows = read_csv(path, REGISTRY_FIELDS)
    unique_rows(rows, ("source",), "registry")
    directories = []
    if not rows:
        raise ValueError("Registry is empty. Register approved local data first.")
    for row in rows:
        if row["source_url"] not in OFFICIAL_SOURCES.get(row["source"], []):
            raise ValueError(f"Unrecognized official URL for {row['source']}")
        
        # Check approval status
        if row["approval_status"] == "rejected":
            raise ValueError(f"Source {row['source']} has been rejected and cannot be used.")
        elif row["approval_status"] == "pending":
            if not allow_pending:
                raise ValueError(f"Source {row['source']} is pending; use --review-only to inspect pending sources.")
            # For pending: license and evidence must exist, but reviewer fields optional
            if not row["license"]:
                raise ValueError(f"Source {row['source']}: pending entry must have license specified.")
        elif row["approval_status"] == "approved":
            if not all(row[key] for key in ("license", "approved_by", "approved_at")):
                raise ValueError(f"Source {row['source']} needs explicit license/source approval.")
        else:
            raise ValueError(f"Source {row['source']}: unknown approval_status '{row['approval_status']}'")
        
        directory = resolve(root, row["raw_dir"])
        if not directory.is_dir() or not directory.is_relative_to((root / "data/raw").resolve()):
            raise ValueError(f"Source directory must exist under data/raw: {directory}")
        if any(directory.is_relative_to(other) or other.is_relative_to(directory) for other in directories):
            raise ValueError("Registered source directories must not overlap.")
        directories.append(directory)
        for prefix in ("readme", "license", "archive", "download_log"):
            if prefix in ("readme", "license") or row[f"{prefix}_path"]:
                _, checksum = evidence(root, row[f"{prefix}_path"])
                if checksum != row[f"{prefix}_sha256"]:
                    raise ValueError(f"{row['source']}: {prefix} evidence changed; re-register and renew approvals.")
        if row["archive_path"] and not all(row[key] for key in ("download_log_path", "downloaded_at")):
            raise ValueError("Archive registration requires a download log and downloaded_at.")
    return rows


def register(args) -> None:
    root = args.root
    target = output_path(root, args.registry)
    raw_dir = resolve(root, args.raw_dir)
    if not raw_dir.is_dir() or not raw_dir.is_relative_to((root / "data/raw").resolve()):
        raise ValueError("--raw-dir must be an existing directory under data/raw.")
    if args.source_url not in OFFICIAL_SOURCES[args.source]:
        raise ValueError(f"Use an official source URL: {OFFICIAL_SOURCES[args.source]}")
    if not all(value.strip() for value in (args.license, args.approved_by, args.approved_at)):
        raise ValueError("License, approved-by, and approved-at cannot be blank.")
    row = dict.fromkeys(REGISTRY_FIELDS, "")
    row.update(source=args.source, source_url=args.source_url, raw_dir=relative(root, raw_dir),
               license=args.license, approval_status=args.approval_status, approved_by=args.approved_by,
               approved_at=args.approved_at, registered_at=datetime.now(timezone.utc).isoformat())
    for prefix, value in (("readme", args.readme), ("license", args.license_evidence),
                          ("archive", args.archive), ("download_log", args.download_log)):
        if value:
            row[f"{prefix}_path"], row[f"{prefix}_sha256"] = evidence(root, value)
    if args.archive and not (args.download_log and args.downloaded_at):
        raise ValueError("--archive requires --download-log and --downloaded-at; no download history is inferred.")
    row["downloaded_at"] = args.downloaded_at or ""
    rows = read_csv(target, REGISTRY_FIELDS) if target.exists() else []
    for previous in rows:
        if previous["source"] == args.source:
            raise ValueError(f"{args.source} already registered. Review the registry explicitly before changing it.")
        other = resolve(root, previous["raw_dir"])
        if raw_dir.is_relative_to(other) or other.is_relative_to(raw_dir):
            raise ValueError("Registered source directories must not overlap.")
    write_csv(root, target, REGISTRY_FIELDS, rows + [row])
    checksum_path = output_path(root, target.parent / "checksums.sha256")
    log_path = output_path(root, target.parent / "download_log.txt")
    if row["archive_path"]:
        with checksum_path.open("a", encoding="utf-8") as stream:
            stream.write(f"{row['archive_sha256']}  {row['archive_path']}\n")
    else:
        checksum_path.touch(exist_ok=True)
    with log_path.open("a", encoding="utf-8") as stream:
        stream.write(f"{row['registered_at']} REGISTER_LOCAL source={args.source} url={args.source_url} "
                     f"archive_sha256={row['archive_sha256'] or 'not-supplied'} "
                     f"download_log={row['download_log_path'] or 'not-supplied'}; no download performed\n")
    print(f"Registered {args.source}: {row['raw_dir']}")