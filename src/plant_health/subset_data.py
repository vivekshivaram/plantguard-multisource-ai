"""Download and inventory the six-class project subset.

The final course project trains on the six crop-disease classes that occur in
all three image sources: PlantVillage (controlled lab photos), PlantDoc
(real-world web photos) and the PlantWild v2 website evaluation sample.
Instead of downloading the full 4.3 GiB of public data, this module fetches
only those six classes from the same pinned upstream versions that
``scripts/download_official_datasets.py`` uses:

* PlantVillage: the official Hugging Face ``data.zip`` stores
  each class contiguously, so each class is fetched with one HTTP
  range request and every entry is CRC-checked while it is decompressed.
* PlantDoc: individual files are fetched from the pinned Git commit and each
  file is checked against its Git blob SHA-1.

Raw files are written once under ``data/raw/subset/`` and never modified.
"""

from __future__ import annotations

import hashlib
import json
import ssl
import struct
import urllib.parse
import urllib.request
import zlib
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

from .common import read_csv, relative, write_csv
from .quality import inspect_image

# Pinned upstream versions (identical to scripts/download_official_datasets.py).
PV_VERSION = "9e97599868962bd0079b8db4b7f1efa9185fa1e7"
PD_VERSION = "5467f6012d78d1c446145d5f582da6096f852ae8"
PV_RESOLVE = f"https://huggingface.co/datasets/mohanty/PlantVillage/resolve/{PV_VERSION}/"
PV_TREE = f"https://huggingface.co/api/datasets/mohanty/PlantVillage/tree/{PV_VERSION}?recursive=true&expand=false"
PD_TREE = f"https://api.github.com/repos/pratikkayal/PlantDoc-Dataset/git/trees/{PD_VERSION}?recursive=1"
PD_RAW = f"https://raw.githubusercontent.com/pratikkayal/PlantDoc-Dataset/{PD_VERSION}/"

# Project class order. Names follow the PlantVillage convention, which the
# PlantWild candidate manifest also uses for its proposed labels.
CLASSES = [
    "Apple___Apple_scab",
    "Grape___Black_rot",
    "Potato___Early_blight",
    "Potato___Late_blight",
    "Tomato___Early_blight",
    "Tomato___Late_blight",
]

# PlantDoc folder name -> project class (folder names verified in the pinned tree).
PLANTDOC_FOLDERS = {
    "Apple Scab Leaf": "Apple___Apple_scab",
    "grape leaf black rot": "Grape___Black_rot",
    "Potato leaf early blight": "Potato___Early_blight",
    "Potato leaf late blight": "Potato___Late_blight",
    "Tomato Early blight leaf": "Tomato___Early_blight",
    "Tomato leaf late blight": "Tomato___Late_blight",
}

LICENSES = {"plantvillage": "CC-BY-SA-3.0 (HF dataset card)", "plantdoc": "CC-BY-4.0"}
SUBSET_ROOT = Path("data/raw/subset")
INVENTORY = Path("data/manifests/subset/inventory.csv")
INVENTORY_FIELDS = [
    "image_id", "source", "original_path", "source_path", "original_label",
    "standard_label", "source_split", "leaf_key", "plant_group_id", "sha256",
    "width", "height", "phash", "quality_flags", "blur_score",
    "mean_brightness", "license",
]
_CONTEXT = None


def _ssl_context() -> ssl.SSLContext:
    """Return a TLS context backed by the operating system certificate store."""
    global _CONTEXT
    if _CONTEXT is None:
        import truststore  # optional dependency: pip install -e ".[download]"
        _CONTEXT = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    return _CONTEXT


def fetch(url: str, byte_range: tuple[int, int] | None = None, attempts: int = 3) -> bytes:
    """GET ``url`` (optionally an inclusive byte range) with simple retries."""
    headers = {"User-Agent": "plant-health-subset/1.0", "Accept-Encoding": "identity"}
    if byte_range:
        headers["Range"] = f"bytes={byte_range[0]}-{byte_range[1]}"
    error: Exception | None = None
    for _ in range(attempts):
        try:
            request = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(request, context=_ssl_context(), timeout=180) as response:
                payload = response.read()
            if byte_range and len(payload) != byte_range[1] - byte_range[0] + 1:
                raise OSError(f"Short range response from {url}")
            return payload
        except OSError as exc:  # network errors are retried; others propagate
            error = exc
    raise OSError(f"Download failed after {attempts} attempts: {url}: {error}")


def _write_once(path: Path, payload: bytes) -> None:
    """Write ``payload`` unless an identical file already exists."""
    if path.exists():
        if path.read_bytes() != payload:
            raise FileExistsError(f"Refusing to overwrite different file: {path}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".part")
    partial.write_bytes(payload)
    partial.rename(path)


def _git_blob_sha1(payload: bytes) -> str:
    return hashlib.sha1(f"blob {len(payload)}\0".encode() + payload).hexdigest()


def _central_directory(size: int) -> list[tuple[int, str, int, int, int]]:
    """Read the PlantVillage ZIP index: (offset, name, compressed, crc, method)."""
    tail = fetch(PV_RESOLVE + "data.zip", (size - 65536, size - 1))
    end = tail.rfind(b"PK\x05\x06")
    if end < 0:
        raise ValueError("PlantVillage ZIP end-of-central-directory record not found")
    central_size, central_offset = struct.unpack_from("<4s4H2LH", tail, end)[5:7]
    central = fetch(PV_RESOLVE + "data.zip", (central_offset, central_offset + central_size - 1))
    entries, position = [], 0
    while central[position:position + 4] == b"PK\x01\x02":
        header = struct.unpack_from("<4s6H3L5H2L", central, position)
        name = central[position + 46:position + 46 + header[10]].decode("utf-8")
        entries.append((header[16], name, header[8], header[7], header[4]))
        position += 46 + header[10] + header[11] + header[12]
    return sorted(entries)


def download_plantvillage(root: Path) -> None:
    """Fetch the six PlantVillage colour classes plus split and leaf-group files."""
    base = root / SUBSET_ROOT / "plantvillage"
    tree = {item["path"]: item for item in json.loads(fetch(PV_TREE))}
    for name in ("leaf_grouping/leaf-map.json", "splits/color_train.txt", "splits/color_test.txt", "README.md"):
        payload = fetch(PV_RESOLVE + name)
        if _git_blob_sha1(payload) != tree[name]["oid"]:
            raise ValueError(f"PlantVillage metadata does not match pinned revision: {name}")
        _write_once(base / "provenance" / name, payload)
    entries = _central_directory(tree["data.zip"]["size"])
    for class_name in CLASSES:
        indices = [i for i, entry in enumerate(entries)
                   if entry[1].startswith(f"raw/color/{class_name}/") and not entry[1].endswith("/")]
        if not indices or indices[-1] - indices[0] + 1 != len(indices):
            raise ValueError(f"Class entries are not contiguous in the ZIP: {class_name}")
        start, stop = entries[indices[0]][0], entries[indices[-1] + 1][0]
        block = fetch(PV_RESOLVE + "data.zip", (start, stop - 1))
        for index in indices:
            offset, name, compressed, crc, method = entries[index]
            local = offset - start
            name_length, extra_length = struct.unpack_from("<2H", block, local + 26)
            data_start = local + 30 + name_length + extra_length
            data = block[data_start:data_start + compressed]
            payload = zlib.decompress(data, -15) if method == 8 else data
            if zlib.crc32(payload) != crc:
                raise ValueError(f"CRC mismatch for {name}")
            _write_once(base / "images" / class_name / Path(name).name, payload)
        print(f"PlantVillage {class_name}: {len(indices)} images", flush=True)


def download_plantdoc(root: Path, workers: int = 16) -> None:
    """Fetch the six PlantDoc class folders (train and test) from the pinned commit."""
    base = root / SUBSET_ROOT / "plantdoc"
    tree = json.loads(fetch(PD_TREE))
    if tree.get("truncated"):
        raise ValueError("PlantDoc Git tree listing is truncated")
    wanted = [item for item in tree["tree"] if item["type"] == "blob"
              and len(item["path"].split("/")) == 3
              and item["path"].split("/")[0] in ("train", "test")
              and item["path"].split("/")[1] in PLANTDOC_FOLDERS]
    for name in ("README.md", "LICENSE.txt"):
        _write_once(base / "provenance" / name, fetch(PD_RAW + name))

    # Case-insensitive file systems (macOS, Windows) cannot hold two names that
    # differ only by case, so a colliding name gets a short source-path suffix.
    # The exact upstream path is kept in provenance/files.csv.
    targets, seen = {}, set()
    for item in sorted(wanted, key=lambda entry: entry["path"]):
        relative_path = Path(item["path"])
        if item["path"].casefold() in seen:
            suffix = hashlib.sha256(item["path"].encode()).hexdigest()[:8]
            relative_path = relative_path.with_name(f"{relative_path.stem}__{suffix}{relative_path.suffix}")
        seen.add(item["path"].casefold())
        targets[item["path"]] = relative_path

    def one(item: dict) -> None:
        target = base / "images" / targets[item["path"]]
        if target.exists() and _git_blob_sha1(target.read_bytes()) == item["sha"]:
            return
        payload = fetch(PD_RAW + urllib.parse.quote(item["path"]))
        if _git_blob_sha1(payload) != item["sha"]:
            raise ValueError(f"Git blob mismatch: {item['path']}")
        _write_once(target, payload)

    with ThreadPoolExecutor(workers) as pool:
        list(pool.map(one, wanted))
    lines = ["source_path,local_path,git_sha1"] + [
        f'"{item["path"]}","images/{targets[item["path"]].as_posix()}",{item["sha"]}'
        for item in sorted(wanted, key=lambda entry: entry["path"])]
    (base / "provenance").mkdir(parents=True, exist_ok=True)
    (base / "provenance/files.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"PlantDoc: {len(wanted)} images", flush=True)


def _leaf_key(filename: str) -> str:
    """PlantVillage leaf-map key: lower-cased text after '___' without extension."""
    stem = Path(filename).stem
    return stem.split("___", 1)[1].lower() if "___" in stem else ""


def _inspect(task: tuple[Path, dict]) -> dict:
    root, row = task
    path = root / row["original_path"]
    row = dict(row, sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    metrics = inspect_image(path)
    if metrics["readable"] != "true":
        raise ValueError(f"Unreadable image {path}: {metrics['error']}")
    from PIL import Image
    with Image.open(path) as image:
        row["width"], row["height"] = image.size
    row.update(phash=metrics["phash"], quality_flags=metrics["quality_flags"],
               blur_score=metrics["blur_score"], mean_brightness=metrics["mean_brightness"])
    return row


def build_inventory(root: Path, workers: int = 8) -> list[dict]:
    """Inventory every downloaded image with checksum, size, pHash and quality flags."""
    root = root.resolve()
    pv = root / SUBSET_ROOT / "plantvillage"
    leaf_map = json.loads((pv / "provenance/leaf_grouping/leaf-map.json").read_text())
    official = {}
    for split in ("train", "test"):
        for line in (pv / f"provenance/splits/color_{split}.txt").read_text().splitlines():
            if line.strip():
                official[line.strip()] = split
    rows = []
    for class_name in CLASSES:
        for path in sorted((pv / "images" / class_name).iterdir()):
            source_path = f"raw/color/{class_name}/{path.name}"
            key = _leaf_key(path.name)
            groups = [value for value in leaf_map.get(key, []) if value.startswith(class_name + ":::")]
            rows.append(dict(
                image_id="pv-" + hashlib.sha256(source_path.encode()).hexdigest()[:16],
                source="plantvillage", original_path=relative(root, path), source_path=source_path,
                original_label=class_name, standard_label=class_name,
                source_split=official.get(source_path, "unassigned"), leaf_key=key,
                plant_group_id=f"pv:{groups[0]}" if len(groups) == 1 else "",
                license=LICENSES["plantvillage"]))
    pd = root / SUBSET_ROOT / "plantdoc"
    for record in read_csv(pd / "provenance/files.csv", ("source_path", "local_path", "git_sha1")):
        split, folder, _ = record["source_path"].split("/")
        path = pd / record["local_path"]
        rows.append(dict(
            image_id="pd-" + hashlib.sha256(record["source_path"].encode()).hexdigest()[:16],
            source="plantdoc", original_path=relative(root, path), source_path=record["source_path"],
            original_label=folder, standard_label=PLANTDOC_FOLDERS[folder], source_split=split,
            leaf_key="", plant_group_id="", license=LICENSES["plantdoc"]))
    with ProcessPoolExecutor(workers) as pool:
        rows = list(pool.map(_inspect, [(root, row) for row in rows], chunksize=64))
    write_csv(root, root / INVENTORY, INVENTORY_FIELDS, rows)
    return rows


def load_inventory(root: Path) -> list[dict]:
    return read_csv(root / INVENTORY, INVENTORY_FIELDS)
