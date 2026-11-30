"""Download pinned datasets using system Python 3.11.5 (no virtual environment).

From the repository root:
    python -m pip install -e ".[download]"
    python scripts/download_official_datasets.py --source all
    python scripts/download_official_datasets.py --verify-only

Allow at least 8 GiB free before each new acquisition. Both datasets retain about
4.3 GiB of payloads, plus filesystem overhead. Archives and provenance are kept.
Completed acquisitions are fully verified offline on repeat runs, without writes.
Verification checks recorded decode success and file hashes, not a fresh decode.
Existing final files are never overwritten; tool-owned .part files may restart.
"""

import argparse
import csv
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import shutil
import ssl
import struct
import sys
from datetime import datetime, timezone
import urllib.error
import urllib.parse
import urllib.request
import zipfile

PV_VERSION = "9e97599868962bd0079b8db4b7f1efa9185fa1e7"
PV_GITHUB_VERSION = "7f7ecc7e1eaca78107e3affe7cb5abd9427e139a"
PD_VERSION = "5467f6012d78d1c446145d5f582da6096f852ae8"
PV_ARCHIVE_SHA256 = "5fbf4e15f819bc2adc95d547dac79e1e01323284fbef357c2da42d4e560753eb"
EXPECTED_COUNTS = {
    "plantvillage": (54305, 38, {"train": 43596, "test": 10709}),
    "plantdoc": (2578, 28, {"train": 2342, "test": 236}),
}
CONTEXT = None
BLOCK = 4 * 1024 * 1024


def download_context():
    global CONTEXT
    if CONTEXT is None:
        try:
            import truststore
        except ImportError as error:
            raise RuntimeError(
                'Download dependencies missing. From the repository root run: '
                'python -m pip install -e ".[download]"'
            ) from error
        CONTEXT = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    return CONTEXT


def utc():
    return datetime.now(timezone.utc).isoformat()


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def store(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_bytes() != content:
            raise FileExistsError(f"Refusing to overwrite {path}")
        return
    partial = path.with_name(path.name + ".part")
    if partial.is_symlink():
        raise ValueError(f"Refusing symbolic-link partial: {partial}")
    with partial.open("wb") as stream:
        stream.write(content)
    partial.rename(path)


def store_json(path, value):
    store(path, (json.dumps(value, indent=2, ensure_ascii=True) + "\n").encode())


def log(base, message):
    line = f"{utc()} {message}"
    print(line, flush=True)
    with (base / "provenance" / "download.log").open("a", encoding="utf-8") as stream:
        stream.write(line + "\n")


def transfer(base, url, target, expected_size=None, byte_range=None, expected_sha256=None):
    target = local_path(base, str(target.relative_to(base)))
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        partial = target.with_name(target.name + ".part")
        if partial.is_symlink():
            raise ValueError(f"Refusing symbolic-link partial: {partial}")
        for attempt in range(1, 4):
            have = partial.stat().st_size if partial.exists() else 0
            if expected_size is not None and have == expected_size:
                break
            if expected_size is not None and have > expected_size:
                raise ValueError(f"Oversized partial: {partial}")
            headers = {"User-Agent": "plant-health-acquisition/1.0", "Accept-Encoding": "identity"}
            request_url = url
            start = (byte_range[0] if byte_range else 0) + have
            if byte_range or have:
                end = str(byte_range[1]) if byte_range else ""
                headers["Range"] = f"bytes={start}-{end}"
                separator = "&" if "?" in url else "?"
                request_url += f"{separator}acquisition_range={start}-{end}"
            try:
                log(base, f"GET {url} attempt={attempt} resume_bytes={have} range={headers.get('Range')}")
                request = urllib.request.Request(request_url, headers=headers)
                with urllib.request.urlopen(request, context=download_context(), timeout=120) as response:
                    mode = "ab"
                    if have and byte_range is None and response.status == 200:
                        log(base, f"Server ignored resume; restarting tool-owned partial {partial.name}")
                        have = 0
                        mode = "wb"
                    if byte_range or have:
                        content_range = response.headers.get("Content-Range", "")
                        if response.status != 206 or not content_range.startswith(f"bytes {start}-"):
                            raise ValueError(f"Server did not honor range: {response.status} {content_range}")
                    response_length = response.headers.get("Content-Length")
                    received = 0
                    report_at = have + 128 * 1024 * 1024
                    with partial.open(mode) as stream:
                        while chunk := response.read(BLOCK):
                            stream.write(chunk)
                            received += len(chunk)
                            if have + received >= report_at:
                                log(base, f"{target.name}: {have + received:,} bytes")
                                report_at += 128 * 1024 * 1024
                    if response_length is not None and received != int(response_length):
                        raise IOError("Incomplete HTTP body")
                if expected_size is not None and partial.stat().st_size != expected_size:
                    raise IOError("Incomplete expected object")
                break
            except urllib.error.HTTPError as error:
                log(base, f"HTTP failure {error.code}; partial retained")
                if error.code == 429:
                    retry_after = error.headers.get("Retry-After", "not provided")
                    raise RuntimeError(
                        f"HTTP 429 rate limit for {url}; Retry-After: {retry_after}. "
                        "Retry manually after the indicated delay/date (or later if absent). "
                        "Partial download retained; no automatic retry."
                    ) from error
                if error.code in (401, 403, 404) or attempt == 3:
                    raise
            except (OSError, ValueError) as error:
                log(base, f"Transfer failure: {error}; partial retained")
                if attempt == 3:
                    raise
        if expected_size is not None and partial.stat().st_size != expected_size:
            raise IOError("Wrong object size")
        if expected_sha256 and digest(partial) != expected_sha256:
            raise ValueError("SHA256 mismatch; partial retained")
        partial.rename(target)
    if expected_size is not None and target.stat().st_size != expected_size:
        raise ValueError(f"Existing object size mismatch: {target}")
    checksum = digest(target)
    if expected_sha256 and checksum != expected_sha256:
        raise ValueError(f"Existing object checksum mismatch: {target}")
    record = {"url": url, "path": str(target.relative_to(base)), "bytes": target.stat().st_size,
              "sha256": checksum, "verified_at_utc": utc()}
    if byte_range:
        record["source_byte_range_inclusive"] = list(byte_range)
    return record


def fetch_json(base, url, name, records):
    target = base / "provenance" / name
    records.append(transfer(base, url, target))
    return json.loads(target.read_bytes())


def safe_parts(name):
    path = PurePosixPath(name)
    if (not path.parts or path.is_absolute() or ".." in path.parts
            or PureWindowsPath(name).drive or "\\" in name or "\x00" in name):
        raise ValueError(f"Unsafe archive path: {name}")
    return path.parts


def local_path(base, name):
    parts = safe_parts(name.replace("\\", "/"))
    if any(":" in part or part.endswith((".", " ")) for part in parts):
        raise ValueError(f"Non-canonical local path: {name}")
    root = base.resolve()
    target = root.joinpath(*parts).resolve()
    if target == root or not target.is_relative_to(root):
        raise ValueError(f"Path escapes dataset root: {name}")
    return target


def verify_file(base, name, checksum, size=None):
    target = local_path(base, name)
    if not target.is_file():
        raise FileNotFoundError(f"Required file missing: {target}. Restore it from a trusted acquisition.")
    if size is not None and target.stat().st_size != int(size):
        raise ValueError(f"File size mismatch: {target}; existing file preserved")
    if digest(target) != checksum:
        raise ValueError(f"SHA256 mismatch: {target}; existing file preserved")
    return target


def check_counts(source, validation):
    images, classes, splits = EXPECTED_COUNTS[source]
    if (validation["image_count"] != images or validation["class_count"] != classes
            or validation["split_counts"] != splits or validation["decode_failures"] != []):
        raise ValueError(f"Unexpected counts or decode failures for pinned {source}: {validation}")


def verify_acquisition(base, source):
    marker = local_path(base, "acquisition.json")
    if not marker.is_file():
        raise FileNotFoundError(
            f"Completed acquisition missing: {marker}. Run without --verify-only to acquire {source}."
        )
    result = json.loads(marker.read_bytes())
    version = PV_VERSION if source == "plantvillage" else PD_VERSION
    if (result["source"] != source or result["version"] != version
            or result["download_status"] != "complete"):
        raise ValueError(f"Not a completed acquisition of pinned {source}: {marker}")
    validation = result["validation"]
    check_counts(source, validation)
    archive = result["archive"]
    verify_file(base, archive["path"], archive["sha256"], archive["bytes"])
    if source == "plantvillage" and (
            archive["sha256"] != PV_ARCHIVE_SHA256
            or result["github_reference_version"] != PV_GITHUB_VERSION):
        raise ValueError("PlantVillage archive or GitHub reference differs from pinned source")
    verified_downloads = set()
    for record in result["downloads"]:
        target = verify_file(base, record["path"], record["sha256"], record["bytes"])
        verified_downloads.add(target)

    def metadata(name):
        target = local_path(base, "provenance/" + name)
        if target not in verified_downloads:
            raise ValueError(f"Missing download integrity record: {target}")
        return target

    git_files = {}
    split_map = {}
    if source == "plantdoc":
        commit = json.loads(metadata("github_commit.json").read_bytes())
        tree = json.loads(metadata("github_tree.json").read_bytes())
        if (commit["sha"] != PD_VERSION or tree.get("truncated") is not False
            or tree["sha"] not in {PD_VERSION, commit["commit"]["tree"]["sha"]}):
            raise ValueError("PlantDoc metadata does not match complete pinned Git tree")
        git_files = {item["path"]: item for item in tree["tree"] if item["type"] == "blob"}
        if len(git_files) != validation["source_tree_blobs_verified"]:
            raise ValueError("PlantDoc Git blob count mismatch")
    else:
        if json.loads(metadata("hf_revision.json").read_bytes())["sha"] != PV_VERSION:
            raise ValueError("PlantVillage metadata revision mismatch")
        tree = json.loads(metadata("hf_tree.json").read_bytes())
        by_path = {item["path"]: item for item in tree}
        for split in ("train", "test"):
            name = f"splits/color_{split}.txt"
            payload = metadata(name).read_bytes()
            if hashlib.sha1(f"blob {len(payload)}\0".encode() + payload).hexdigest() != by_path[name]["oid"]:
                raise ValueError(f"PlantVillage split Git object mismatch: {name}")
            for original in payload.decode().splitlines():
                if original.strip():
                    if original.strip() in split_map:
                        raise ValueError("Duplicate or overlapping official splits")
                    split_map[original.strip()] = split
    inventory = verify_file(base, "provenance/file_inventory.csv", validation["inventory_sha256"])
    class_counts = verify_file(base, "provenance/class_counts.csv", validation["class_counts_sha256"])
    counts = {}
    seen = set()
    source_paths = set()
    extracted_bytes = 0
    with inventory.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            target = verify_file(base, row["local_path"], row["sha256"], row["bytes"])
            normalized = str(target).casefold()
            original = row["source_path"]
            if normalized in seen or original in source_paths:
                raise ValueError(f"Duplicate inventory path: {original}")
            seen.add(normalized)
            source_paths.add(original)
            extracted_bytes += int(row["bytes"])
            parts = safe_parts(row["local_path"].replace("\\", "/"))
            if parts[0] == "images":
                if row["status"] != "valid" or row["source_split"] not in ("train", "test"):
                    raise ValueError(f"Invalid image status or split: {original}")
                key = (row["source_split"], row["folder_class"])
                counts[key] = counts.get(key, 0) + 1
            elif parts[:2] != ("provenance", "source") or row["status"] != "metadata":
                raise ValueError(f"Unexpected inventory location or status: {original}")
            if source == "plantdoc":
                expected = git_files.get(original)
                payload = target.read_bytes()
                git_sha = hashlib.sha1(f"blob {len(payload)}\0".encode() + payload).hexdigest()
                if expected is None or git_sha != expected["sha"] or len(payload) != expected["size"]:
                    raise ValueError(f"Git object mismatch: {original}")
            elif split_map.get(original) != row["source_split"]:
                raise ValueError(f"Official split mismatch: {original}")
    if source_paths != set(git_files if source == "plantdoc" else split_map):
        raise ValueError(f"Inventory differs from complete pinned {source} file list")
    recorded_counts = {}
    with class_counts.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            key = (row["source_split"], row["folder_class"])
            if key in recorded_counts:
                raise ValueError(f"Duplicate class count: {key}")
            recorded_counts[key] = int(row["image_count"])
    if counts != recorded_counts or extracted_bytes != validation["extracted_bytes"]:
        raise ValueError("Inventory class counts or extracted byte total mismatch")
    check_counts(source, {
        "image_count": sum(counts.values()), "class_count": len({key[1] for key in counts}),
        "split_counts": {split: sum(count for key, count in counts.items() if key[0] == split)
                         for split in ("train", "test")}, "decode_failures": [],
    })
    return result


def windows_component(component):
    result = "".join(f"%{ord(char):02X}" if char in '<>:"/\\|?*%' or ord(char) < 32 else char
                     for char in component)
    while result.endswith((".", " ")):
        result = result[:-1] + f"%{ord(result[-1]):02X}"
    reserved = {"CON", "PRN", "AUX", "NUL", *(f"COM{number}" for number in range(1, 10)),
                *(f"LPT{number}" for number in range(1, 10))}
    if result.split(".")[0].upper() in reserved:
        result = "%" + format(ord(result[0]), "02X") + result[1:]
    return result


def extract_and_inventory(base, archive, source, split_map=None, source_tree=None):
    try:
        from PIL import Image
    except ImportError as error:
        raise RuntimeError(
            'Pillow is missing. From the repository root run: '
            'python -m pip install -e ".[download]"'
        ) from error
    counts = {}
    rows = []
    issues = []
    seen = set()
    git_files = {item["path"]: item for item in (source_tree or {}).get("tree", [])
                 if item["type"] == "blob"}
    with zipfile.ZipFile(archive) as zipped:
        for entry in zipped.infolist():
            parts = safe_parts(entry.filename)
            if entry.is_dir():
                continue
            if (entry.external_attr >> 16) & 0o170000 == 0o120000:
                raise ValueError("Archive contains symbolic link")
            if source == "plantvillage":
                if parts[:2] != ("raw", "color"):
                    raise ValueError(f"Non-color file in color archive: {entry.filename}")
                relative_parts = parts[2:]
                if len(relative_parts) < 2:
                    raise ValueError(f"Missing color class or filename: {entry.filename}")
                original = entry.filename
                split = (split_map or {}).get(original, "unassigned")
                class_name = relative_parts[0]
                image_file = True
            else:
                if parts[0] != f"PlantDoc-Dataset-{PD_VERSION}":
                    raise ValueError(f"Unexpected PlantDoc archive root: {entry.filename}")
                relative_parts = parts[1:]
                original = "/".join(relative_parts)
                image_file = bool(relative_parts and relative_parts[0] in ("train", "test"))
                if image_file and len(relative_parts) < 3:
                    raise ValueError(f"Missing PlantDoc class or filename: {entry.filename}")
                split = relative_parts[0] if image_file else "metadata"
                class_name = relative_parts[1] if image_file else ""
            if not relative_parts:
                continue
            destination = base / ("images" if image_file else "provenance/source")
            destination = destination.joinpath(*(windows_component(part) for part in relative_parts))
            destination = local_path(base, str(destination.relative_to(base)))
            normalized = str(destination).casefold()
            if normalized in seen:
                suffix = hashlib.sha256(original.encode("utf-8")).hexdigest()[:16]
                destination = destination.with_name(f"{destination.stem}__source_{suffix}{destination.suffix}")
                destination = local_path(base, str(destination.relative_to(base.resolve())))
                normalized = str(destination).casefold()
                if normalized in seen:
                    raise ValueError(f"Duplicate archive filename: {original}")
            seen.add(normalized)
            payload = zipped.read(entry)
            if source == "plantdoc":
                expected = git_files[original]
                git_sha = hashlib.sha1(f"blob {len(payload)}\0".encode() + payload).hexdigest()
                if git_sha != expected["sha"] or len(payload) != expected["size"]:
                    raise ValueError(f"Git object mismatch: {original}")
            store(destination, payload)
            status = "metadata"
            width = height = ""
            if image_file:
                try:
                    with Image.open(io.BytesIO(payload)) as image:
                        image.verify()
                    with Image.open(io.BytesIO(payload)) as image:
                        image.load()
                        width, height = image.size
                    status = "valid"
                except Exception as error:
                    status = "decode_failed"
                    issues.append({"source_path": original, "error": str(error)})
                key = (split, class_name)
                counts[key] = counts.get(key, 0) + 1
            rows.append({"source_path": original, "local_path": str(destination.relative_to(base)),
                         "source_split": split, "folder_class": class_name, "bytes": len(payload),
                         "sha256": hashlib.sha256(payload).hexdigest(), "zip_crc32": f"{entry.CRC:08x}",
                         "status": status, "width": width, "height": height})
            if len(rows) % 5000 == 0:
                log(base, f"Extracted and checked {len(rows):,} entries")
    if source == "plantdoc" and {row["source_path"] for row in rows} != set(git_files):
        raise ValueError("Extracted files do not match complete pinned Git tree")
    if split_map and set(split_map) != {row["source_path"] for row in rows}:
        raise ValueError("Color images differ from union of official source splits")
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    store(base / "provenance" / "file_inventory.csv", output.getvalue().encode("utf-8"))
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["source_split", "folder_class", "image_count"])
    writer.writerows((split, folder, count) for (split, folder), count in sorted(counts.items()))
    store(base / "provenance" / "class_counts.csv", output.getvalue().encode())
    return {"image_count": sum(counts.values()), "class_count": len({key[1] for key in counts}),
            "split_counts": {split: sum(count for key, count in counts.items() if key[0] == split)
                             for split in sorted({key[0] for key in counts})},
            "extracted_bytes": sum(row["bytes"] for row in rows), "decode_failures": issues,
            "archive_crc": "all extracted files passed", "source_tree_blobs_verified": len(git_files),
            "inventory_sha256": digest(base / "provenance" / "file_inventory.csv"),
            "class_counts_sha256": digest(base / "provenance" / "class_counts.csv")}


def plantvillage(base, records):
    info = fetch_json(base, f"https://huggingface.co/api/datasets/mohanty/PlantVillage/revision/{PV_VERSION}",
                      "hf_revision.json", records)
    if info["sha"] != PV_VERSION:
        raise ValueError("PlantVillage revision differs from pinned source")
    tree = fetch_json(base, f"https://huggingface.co/api/datasets/mohanty/PlantVillage/tree/{PV_VERSION}?recursive=true&expand=false",
                      "hf_tree.json", records)
    by_path = {item["path"]: item for item in tree}
    resolve = f"https://huggingface.co/datasets/mohanty/PlantVillage/resolve/{PV_VERSION}/"
    for name in ("README.md", "plant_village.py", "leaf_grouping/leaf-map.json", "splits/color_train.txt", "splits/color_test.txt"):
        target = base / "provenance" / name
        records.append(transfer(base, resolve + name, target, by_path[name]["size"]))
        payload = target.read_bytes()
        if hashlib.sha1(f"blob {len(payload)}\0".encode() + payload).hexdigest() != by_path[name]["oid"]:
            raise ValueError(f"PlantVillage Git object mismatch: {name}")
    records.append(transfer(base, f"https://raw.githubusercontent.com/spMohanty/PlantVillage-Dataset/{PV_GITHUB_VERSION}/README.md",
                            base / "provenance" / "github_README.md"))
    size = by_path["data.zip"]["size"]
    url = resolve + "data.zip?download=true"
    tail_path = base / "provenance" / "source_zip_tail.bin"
    records.append(transfer(base, url, tail_path, 65536, (size - 65536, size - 1)))
    tail = tail_path.read_bytes()
    end = tail.rfind(b"PK\x05\x06")
    if end < 0 or end + 22 > len(tail):
        raise ValueError("Missing or incomplete source ZIP end record")
    fields = struct.unpack_from("<4s4H2LH", tail, end)
    central_size, central_offset = fields[5:7]
    central_path = base / "provenance" / "source_zip_central_directory.bin"
    records.append(transfer(base, url, central_path, central_size,
                            (central_offset, central_offset + central_size - 1)))
    central = central_path.read_bytes()
    position = 0
    selected = []
    other_offsets = []
    offsets = []
    while central[position:position + 4] == b"PK\x01\x02":
        header = struct.unpack_from("<4s6H3L5H2L", central, position)
        length = 46 + header[10] + header[11] + header[12]
        name = central[position + 46:position + 46 + header[10]].decode("utf-8")
        safe_parts(name)
        if name == "raw/" or name.startswith("raw/color/"):
            selected.append(central[position:position + length])
            offsets.append(header[16])
        else:
            other_offsets.append(header[16])
        position += length
    if position != len(central) or not offsets or min(offsets) != 0 or not other_offsets:
        raise ValueError("Unexpected source ZIP directory layout")
    color_end = min(other_offsets)
    if max(offsets) >= color_end or len(selected) >= 65535:
        raise ValueError("Color entries are not a supported contiguous ZIP range")
    color_data = base / "archives" / f"color-{PV_VERSION}.source-range.bin"
    records.append(transfer(base, url, color_data, color_end, (0, color_end - 1)))
    archive = local_path(base, f"archives/color-{PV_VERSION}.zip")
    if not archive.exists():
        partial = archive.with_name(archive.name + ".part")
        if partial.is_symlink():
            raise ValueError(f"Refusing symbolic-link partial: {partial}")
        with partial.open("wb") as output, color_data.open("rb") as source:
            shutil.copyfileobj(source, output, BLOCK)
            selected_central = b"".join(selected)
            output.write(selected_central)
            output.write(struct.pack("<4s4H2LH", b"PK\x05\x06", 0, 0, len(selected), len(selected),
                                     len(selected_central), color_end, 0))
        with zipfile.ZipFile(partial) as zipped:
            if len(zipped.infolist()) != len(selected):
                raise ValueError("Reconstructed color ZIP entry count mismatch")
        if digest(partial) != PV_ARCHIVE_SHA256:
            raise ValueError("Reconstructed color ZIP SHA256 differs from pinned archive; partial retained")
        partial.rename(archive)
    if digest(archive) != PV_ARCHIVE_SHA256:
        raise ValueError("Existing color ZIP SHA256 differs from pinned archive; existing file preserved")
    split_map = {}
    for split in ("train", "test"):
        for name in (base / "provenance" / "splits" / f"color_{split}.txt").read_text().splitlines():
            if name.strip():
                if name.strip() in split_map:
                    raise ValueError("Duplicate or overlapping official splits")
                split_map[name.strip()] = split
    validation = extract_and_inventory(base, archive, "plantvillage", split_map=split_map)
    return {"version": PV_VERSION, "github_reference_version": PV_GITHUB_VERSION,
            "observed_license": info["cardData"]["license"],
            "license_uncertainty": "HF card declares CC-BY-SA-3.0; loader labels this an assumption. Legal review pending.",
            "archive": {"path": str(archive.relative_to(base)), "bytes": archive.stat().st_size,
                        "sha256": digest(archive), "kind": "color-only ZIP reconstructed from unchanged official compressed entries"},
            "upstream_archive": {"url": url, "bytes": size, "advertised_sha256": by_path["data.zip"]["lfs"]["oid"],
                                 "full_upstream_sha256_verified": False,
                                 "reason": "Only color local records and ZIP index downloaded; grayscale and segmented payloads excluded"},
            "validation": validation, "count_note": "Actual pinned color count takes precedence over README headline 54,306."}


def plantdoc(base, records):
    commit = fetch_json(base, f"https://api.github.com/repos/pratikkayal/PlantDoc-Dataset/commits/{PD_VERSION}",
                        "github_commit.json", records)
    if commit["sha"] != PD_VERSION:
        raise ValueError("PlantDoc commit differs from pinned source")
    tree = fetch_json(base, f"https://api.github.com/repos/pratikkayal/PlantDoc-Dataset/git/trees/{PD_VERSION}?recursive=1",
                      "github_tree.json", records)
    if tree.get("truncated") is not False or tree["sha"] != commit["commit"]["tree"]["sha"]:
        raise ValueError("PlantDoc metadata does not match complete pinned Git tree")
    total_bytes = sum(item.get("size", 0) for item in tree["tree"] if item["type"] == "blob")
    log(base, f"Pinned source file bytes: {total_bytes:,}; free disk: {shutil.disk_usage(base).free:,}")
    archive = base / "archives" / f"PlantDoc-Dataset-{PD_VERSION}.zip"
    url = f"https://codeload.github.com/pratikkayal/PlantDoc-Dataset/zip/{PD_VERSION}"
    archive_record = transfer(base, url, archive)
    records.append(archive_record)
    validation = extract_and_inventory(base, archive, "plantdoc", source_tree=tree)
    readme = (base / "provenance" / "source" / "README.md").read_text(encoding="utf-8")
    if "Creative Commons Attribution 4.0 International" not in readme:
        raise ValueError("Expected PlantDoc license evidence missing from pinned README")
    return {"version": PD_VERSION, "observed_license": "CC-BY-4.0",
            "license_evidence": "provenance/source/README.md and provenance/source/LICENSE.txt",
            "license_uncertainty": "Source describes internet-scraped images; third-party rights review remains pending.",
            "archive": archive_record, "source_file_bytes": total_bytes, "validation": validation,
            "filename_policy": "Windows-forbidden characters, percent signs, and trailing dots/spaces are reversibly percent-encoded. Case-insensitive collisions receive a source-path SHA256 suffix. Exact source-to-local names retained in inventory.",
            "count_note": "Complete classification repository train/test files, not the object-detection dataset or abstract headline count."}


def main():
    parser = argparse.ArgumentParser(
        description="Acquire pinned official PlantVillage COLOR and complete PlantDoc classification data, with provenance and no approval changes.",
        epilog=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--source", choices=("all", "plantvillage", "plantdoc"), default="all")
    parser.add_argument("--verify-only", action="store_true",
                        help="Verify completed acquisitions offline without writing files; fail if missing or corrupt.")
    args = parser.parse_args()
    if sys.version_info[:3] != (3, 11, 5) or sys.prefix != sys.base_prefix:
        raise RuntimeError(
            "This downloader requires system Python 3.11.5 with no virtual environment. "
            "Deactivate any virtual environment and run with the Python 3.11.5 executable. "
            f"Current executable: {sys.executable}; version: {sys.version.split()[0]}"
        )
    root = args.root.resolve()
    if os.name == "nt" and not str(root).startswith("\\\\?\\"):
        root = Path("\\\\?\\" + str(root))
    for name, acquire in (("plantvillage", plantvillage), ("plantdoc", plantdoc)):
        if args.source not in ("all", name):
            continue
        base = local_path(root, f"data/raw/{name}")
        if args.verify_only or (base / "acquisition.json").exists():
            print(f"Verifying {name} offline (all retained artifacts and inventoried files)...", flush=True)
            result = verify_acquisition(base, name)
            print(f"VERIFIED {name}: {result['validation']['image_count']:,} images; acquisition preserved", flush=True)
            continue
        local_path(base, "provenance").mkdir(parents=True, exist_ok=True)
        free = shutil.disk_usage(base).free
        if free < 8 * 1024 ** 3:
            raise OSError(f"Need at least 8 GiB free before acquisition; available {free}")
        started = utc()
        records = []
        log(base, f"Starting {name}; free_disk_bytes={free}; verified TLS using Windows truststore")
        try:
            result = acquire(base, records)
            check_counts(name, result["validation"])
            result.update({"source": name, "started_at_utc": started, "completed_at_utc": utc(),
                           "download_status": "complete", "approval_status": "pending_human_review",
                           "integration_status": "not_registered", "disk_free_before_bytes": free,
                           "python_executable": sys.executable, "python_version": sys.version,
                           "tls_verification": "enabled; truststore Windows certificate store", "downloads": records})
            store_json(base / "acquisition.json", result)
            log(base, f"COMPLETE {name}: {json.dumps(result['validation'])}")
        except Exception as error:
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
            store_json(base / "provenance" / f"failure-{stamp}.json",
                       {"error": str(error), "at_utc": utc(), "downloads": records, "partial_files_retained": True})
            log(base, f"FAILED {name}: {error}")
            raise


if __name__ == "__main__":
    main()