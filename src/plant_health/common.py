"""Shared CSV, path, checksum, and connected-component utilities."""

import csv
import hashlib
import json
import os
import tempfile
from pathlib import Path

MANIFEST_FIELDS = [
    "image_id", "source", "original_path", "original_label", "crop_original",
    "disease_original", "standard_label", "plant_group_id", "source_split",
    "project_split", "width", "height", "channels", "readable", "format",
    "file_size", "sha256", "phash", "quality_flags", "label_status", "license",
    "source_url",
]


def filesystem_root(path: Path) -> Path:
    resolved = path.resolve()
    text = str(resolved)
    if os.name == "nt" and not text.startswith("\\\\?\\"):
        return Path("\\\\?\\UNC\\" + text[2:] if text.startswith("\\\\") else "\\\\?\\" + text)
    return resolved


def resolve(root: Path, value: str | Path) -> Path:
    path = Path(value)
    return (path if path.is_absolute() else root / path).resolve()


def relative(root: Path, path: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError as error:
        raise ValueError(f"Path must be inside project root: {path}") from error


def output_path(root: Path, value: str | Path) -> Path:
    path = resolve(root, value)
    relative(root, path)
    if path.is_relative_to((root / "data/raw").resolve()):
        raise ValueError(f"Cannot write inside data/raw: {path}")
    return path


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def read_csv(path: Path, required: tuple[str, ...] | list[str] = ()) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        fields = reader.fieldnames or []
        missing = set(required) - set(fields)
        if missing or len(fields) != len(set(fields)):
            raise ValueError(f"{path}: missing columns {sorted(missing)} or duplicate headers")
        rows = []
        for number, row in enumerate(reader, 2):
            if None in row or any(value is None for value in row.values()):
                raise ValueError(f"{path}:{number}: malformed CSV row")
            rows.append({key: value.strip() for key, value in row.items()})
        return rows


def unique_rows(rows: list[dict[str, str]], keys: tuple[str, ...], name: str) -> dict[tuple[str, ...], dict[str, str]]:
    result = {}
    for row in rows:
        key = tuple(row[field] for field in keys)
        if not all(key) or key in result:
            raise ValueError(f"{name}: blank or duplicate key {key}")
        result[key] = row
    return result


def write_csv(root: Path, path: Path, fields: list[str], rows: list[dict[str, str]]) -> None:
    target = output_path(root, path)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="", dir=target.parent, delete=False) as stream:
            temporary = Path(stream.name)
            writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
        os.replace(temporary, target)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def write_json(root: Path, path: Path, content: dict) -> None:
    target = output_path(root, path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(content, indent=2, sort_keys=True) + "\n", encoding="utf-8")


class Components:
    def __init__(self, identifiers: list[str]) -> None:
        self.parent = dict.fromkeys(identifiers, "")
        self.parent.update({identifier: identifier for identifier in identifiers})
        self.sizes = dict.fromkeys(identifiers, 1)

    def find(self, identifier: str) -> str:
        while self.parent[identifier] != identifier:
            self.parent[identifier] = self.parent[self.parent[identifier]]
            identifier = self.parent[identifier]
        return identifier

    def union(self, left: str, right: str) -> None:
        left, right = self.find(left), self.find(right)
        if left == right:
            return
        if self.sizes[left] < self.sizes[right]:
            left, right = right, left
        self.parent[right] = left
        self.sizes[left] += self.sizes[right]

    def groups(self) -> list[list[str]]:
        groups: dict[str, list[str]] = {}
        for identifier in sorted(self.parent):
            groups.setdefault(self.find(identifier), []).append(identifier)
        return sorted(groups.values(), key=lambda members: members[0])