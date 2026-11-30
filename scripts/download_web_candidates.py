"""Acquire six license-checked Commons candidates outside the training pipeline."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1] / "data" / "raw" / "external_web"
ENDPOINT = "https://commons.wikimedia.org/w/api.php"
USER_AGENT = "PlantHealthScreeningDownloader/0.1 (user-initiated local dataset acquisition)"
CANDIDATES = {
    25221133: "tomato_early_blight",
    25221124: "tomato_late_blight",
    39933479: "tomato_late_blight",
    8533052: "grape_black_rot",
    54048556: "apple_scab",
    5077854: "tomato_healthy_unverified",
}
PURPOSE = "exploratory_not_independent_smartphone_test"
MAX_BYTES = 25 * 1024 * 1024


class AcquisitionError(Exception):
    pass


class AccessError(AcquisitionError):
    pass


class PlainText(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def clean_html(value: str) -> str:
    parser = PlainText()
    parser.feed(value)
    return " ".join(" ".join(parser.parts).split())


def utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")


def save_json(path: Path, value: object) -> None:
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    temporary.replace(path)


class CommonsRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, newurl):
        validate_url(newurl)
        return super().redirect_request(request, response, code, message, headers, newurl)


def validate_url(url: str) -> None:
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme != "https" or parsed.hostname not in {
        "commons.wikimedia.org", "upload.wikimedia.org"
    } or parsed.username or parsed.password or parsed.port not in (None, 443):
        raise AccessError(f"Refusing unexpected source or redirect: {url}")


def request_url(url: str, user_agent: str):
    import truststore

    validate_url(url)
    context = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    opener = urllib.request.build_opener(
        urllib.request.HTTPSHandler(context=context), CommonsRedirects()
    )
    request = urllib.request.Request(url, headers={"User-Agent": user_agent})
    try:
        return opener.open(request, timeout=90)
    except urllib.error.HTTPError as error:
        retry_after = error.headers.get("Retry-After", "not supplied")
        raise AccessError(
            f"HTTP {error.code}; Retry-After: {retry_after}. Batch stopped. "
            "Do not bypass access controls. For a transient limit, wait as directed "
            "before explicitly rerunning with --retry-failed."
        ) from error
    except urllib.error.URLError as error:
        raise AccessError(f"Network/TLS access failed; batch stopped: {error.reason}") from error


def metadata(user_agent: str, offline: bool) -> dict:
    cached = ROOT / "metadata.json"
    if cached.exists():
        return json.loads(cached.read_text(encoding="utf-8"))
    if offline:
        raise AcquisitionError("No cached metadata; offline verification cannot proceed.")
    parameters = {
        "action": "query", "format": "json", "formatversion": "2",
        "pageids": "|".join(str(page_id) for page_id in CANDIDATES),
        "prop": "imageinfo", "iiprop": "url|extmetadata|mime|size|sha1|timestamp",
        "iiextmetadatafilter": "Artist|ObjectName|Credit|LicenseShortName|LicenseUrl|AttributionRequired|Restrictions",
        "maxlag": "5",
    }
    with request_url(ENDPOINT + "?" + urllib.parse.urlencode(parameters), user_agent) as response:
        raw = response.read(4 * 1024 * 1024 + 1)
    snapshot = ROOT / "provenance" / f"commons-response-{stamp()}.json"
    with snapshot.open("xb") as output:
        output.write(raw)
    if len(raw) > 4 * 1024 * 1024:
        raise AcquisitionError("Metadata response exceeds 4 MiB; preserved for inspection.")
    payload = json.loads(raw)
    if "error" in payload:
        raise AccessError(f"Commons API error; stop and retry later: {payload['error']}")
    if not isinstance(payload.get("query", {}).get("pages"), list):
        raise AcquisitionError("Unexpected metadata response; inspect preserved snapshot.")
    with cached.open("xb") as output:
        output.write(raw)
    save_json(ROOT / "provenance" / "metadata-request.json", {
        "retrieved_utc": utc(), "endpoint": ENDPOINT, "parameters": parameters,
        "user_agent": user_agent, "raw_response": snapshot.relative_to(ROOT).as_posix(),
    })
    return payload


def make_record(page_id: int, page: dict) -> dict:
    info = (page.get("imageinfo") or [{}])[0]
    extra = info.get("extmetadata", {})

    def value(name: str) -> str:
        return str(extra.get(name, {}).get("value", ""))

    return {
        "page_id": page_id, "source": "external_web", "label_status": "review",
        "candidate_label": CANDIDATES[page_id], "purpose": PURPOSE,
        "diagnosis_verified": False, "status": "pending", "reason": "",
        "source_page": f"https://commons.wikimedia.org/?curid={page_id}",
        "title": page.get("title", ""), "original_url": info.get("url", ""),
        "description_url": info.get("descriptionurl", ""),
        "author_raw": value("Artist"), "author_clean": clean_html(value("Artist")),
        "object_name_raw": value("ObjectName"),
        "license_name": value("LicenseShortName"), "license_url": value("LicenseUrl"),
        "original_source_credit_raw": value("Credit"),
        "original_source_credit_clean": clean_html(value("Credit")),
        "attribution_required": value("AttributionRequired"),
        "license_restrictions": value("Restrictions"),
        "commons_sha1": info.get("sha1", ""), "commons_timestamp": info.get("timestamp", ""),
        "expected_bytes": info.get("size", 0), "mime": info.get("mime", ""),
        "extmetadata_raw": extra, "attempts": [],
    }


def license_problem(record: dict) -> str:
    url = record["license_url"]
    name = record["license_name"].upper()
    allowed_url = re.fullmatch(
        r"https?://creativecommons\.org/(?:publicdomain/zero/1\.0|licenses/(?:by|by-sa)/(?:1\.0|2\.0|2\.5|3\.0|4\.0)(?:/[a-z]{2})?)(?:/deed\.[a-zA-Z_-]+)?/?",
        url,
    )
    allowed_name = name == "CC0" or re.fullmatch(r"CC BY(?:-SA)? (?:1\.0|2\.0|2\.5|3\.0|4\.0)(?: [A-Z]{2})?", name)
    if not allowed_url or not allowed_name:
        return f"License is not explicitly allowed CC0/CC BY/CC BY-SA: {name!r}, {url!r}"
    if record["license_restrictions"].strip():
        return "License restrictions require manual review: " + record["license_restrictions"]
    if not record["author_raw"].strip():
        return "Missing author attribution; manual review required."
    return ""


def inspect_image(path: Path, record: dict) -> dict:
    from PIL import Image

    expected = int(record["expected_bytes"])
    if path.stat().st_size != expected or not 0 < expected <= MAX_BYTES:
        raise AcquisitionError(f"Size mismatch or limit exceeded: {path.name}")
    sha1 = hashlib.sha1()
    sha256 = hashlib.sha256()
    with path.open("rb") as image_file:
        while chunk := image_file.read(1024 * 1024):
            sha1.update(chunk)
            sha256.update(chunk)
    expected_hash = str(record["commons_sha1"]).lower()
    if re.fullmatch(r"[0-9a-f]{40}", expected_hash):
        expected_hex = expected_hash
    elif re.fullmatch(r"[0-9a-z]{1,31}", expected_hash):
        expected_hex = f"{int(expected_hash, 36):040x}"
    else:
        raise AcquisitionError("Missing or invalid Commons SHA1.")
    if sha1.hexdigest() != expected_hex:
        raise AcquisitionError("Commons SHA1 mismatch; preserve file and inspect pinned source version.")
    with Image.open(path) as image:
        image.verify()
    with Image.open(path) as image:
        image.load()
        dimensions = [image.width, image.height]
        image_format = image.format
    return {"sha1": sha1.hexdigest(), "sha256": sha256.hexdigest(),
            "bytes": expected, "dimensions": dimensions, "image_format": image_format}


def acquire(record: dict, records: list[dict], user_agent: str) -> None:
    suffix = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}.get(record["mime"])
    if not suffix:
        raise AcquisitionError(f"Unsupported original MIME: {record['mime']}")
    if not 0 < int(record["expected_bytes"]) <= MAX_BYTES:
        raise AcquisitionError("Original missing size or exceeds the 25 MiB size guard.")
    destination = ROOT / "images" / f"commons-{record['page_id']}-{stamp()}{suffix}"
    partial = destination.with_suffix(suffix + ".partial")
    attempt = {"started_utc": utc(), "partial_path": partial.relative_to(ROOT).as_posix()}
    record["attempts"].append(attempt)
    persist(records)
    with request_url(record["original_url"], user_agent) as response, partial.open("xb") as output:
        total = 0
        while chunk := response.read(1024 * 1024):
            total += len(chunk)
            if total > min(MAX_BYTES, int(record["expected_bytes"])):
                raise AcquisitionError("Stream exceeds declared size or size guard; partial preserved.")
            output.write(chunk)
    inspected = inspect_image(partial, record)
    duplicate = next((other for other in records if other is not record
                      and other.get("status") == "completed"
                      and other.get("sha256") == inspected["sha256"]), None)
    if duplicate:
        inspect_image(ROOT / duplicate["local_path"], duplicate)
        partial.unlink()
        record.update(status="duplicate", reason=f"Same SHA256 as page {duplicate['page_id']}",
                      local_path=duplicate["local_path"], **inspected)
    else:
        partial.rename(destination)
        record.update(status="completed", reason="", local_path=destination.relative_to(ROOT).as_posix(),
                      downloaded_utc=utc(), **inspected)
    attempt["finished_utc"] = utc()


def persist(records: list[dict]) -> None:
    save_json(ROOT / "manifest.json", records)
    fields = ["page_id", "source", "label_status", "candidate_label", "purpose", "diagnosis_verified",
              "status", "reason", "source_page", "title", "original_url", "description_url",
              "author_raw", "author_clean", "object_name_raw", "license_name", "license_url",
              "original_source_credit_raw", "original_source_credit_clean", "attribution_required",
              "license_restrictions", "commons_timestamp", "commons_sha1", "sha1", "sha256",
              "expected_bytes", "bytes", "local_path", "downloaded_utc"]
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(records)
    temporary = ROOT / "attribution.csv.tmp"
    temporary.write_text(buffer.getvalue(), encoding="utf-8", newline="")
    temporary.replace(ROOT / "attribution.csv")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, choices=range(1, 7), default=6)
    parser.add_argument("--verify-only", action="store_true", help="Verify cached completed files with no network.")
    parser.add_argument("--retry-failed", action="store_true", help="Explicitly permit one new attempt per failed file; partials are preserved.")
    parser.add_argument("--user-agent", default=USER_AGENT, help="Honest descriptive agent; optionally include your real contact.")
    args = parser.parse_args()
    if args.verify_only and args.retry_failed:
        parser.error("--verify-only and --retry-failed are mutually exclusive")
    ROOT.mkdir(parents=True, exist_ok=True)
    (ROOT / "images").mkdir(exist_ok=True)
    (ROOT / "provenance").mkdir(exist_ok=True)
    run = {"started_utc": utc(), "source": "external_web", "purpose": PURPOSE,
           "verify_only": args.verify_only, "new_downloads": 0, "verified": 0,
           "limit": args.limit, "max_bytes": MAX_BYTES, "user_agent": args.user_agent,
           "license_note": "Cached metadata pins the observed license, URL, timestamp and hash. "
           "Commons metadata/licenses may change; fresh clones observe current terms. "
           "Original URLs may change content: mismatched hashes are rejected. "
           "Candidate labels and plant health are unverified; never an independent smartphone test."}
    records: list[dict] = []
    try:
        payload = metadata(args.user_agent, args.verify_only)
        pages = {page["pageid"]: page for page in payload["query"]["pages"]}
        manifest_path = ROOT / "manifest.json"
        if manifest_path.exists():
            records = json.loads(manifest_path.read_text(encoding="utf-8"))
        else:
            records = [make_record(page_id, pages.get(page_id, {})) for page_id in CANDIDATES]
        for record in records[:args.limit]:
            problem = license_problem(record)
            if problem:
                record.update(status="skipped", reason=problem)
                continue
            if record["status"] == "skipped":
                record.update(status="pending", reason="Cached license accepted; acquisition pending.")
            if record["status"] in {"completed", "duplicate"}:
                try:
                    inspected = inspect_image(ROOT / record["local_path"], record)
                    if inspected["sha256"] != record["sha256"]:
                        raise AcquisitionError("Local SHA256 differs from completed manifest.")
                    run["verified"] += 1
                except Exception as error:
                    record.update(status="failed", reason=f"Local verification failed; original preserved: {error}")
                continue
            if args.verify_only or record["status"] == "skipped":
                continue
            if record["status"] == "failed" and not args.retry_failed:
                continue
            try:
                acquire(record, records, args.user_agent)
                run["new_downloads"] += int(record["status"] == "completed")
                print(f"{record['page_id']}: {record['status']}", flush=True)
            except Exception as error:
                record.update(status="failed", reason=str(error))
                if record["attempts"]:
                    record["attempts"][-1].update(error=str(error), finished_utc=utc())
                print(f"{record['page_id']}: failed: {error}", file=sys.stderr, flush=True)
                if isinstance(error, (AccessError, TimeoutError, ConnectionError)):
                    raise
            finally:
                persist(records)
    except Exception as error:
        run["error"] = str(error)
        print(str(error), file=sys.stderr, flush=True)
    finally:
        if records:
            try:
                persist(records)
            except OSError as error:
                run["error"] = f"Manifest write failed; close file viewers or allow sync to finish, then rerun: {error}"
        run["finished_utc"] = utc()
        run["counts"] = {status: sum(record["status"] == status for record in records)
                         for status in ("completed", "duplicate", "failed", "skipped", "pending")}
        save_json(ROOT / "provenance" / f"run-{stamp()}.json", run)
        save_json(ROOT / "acquisition.json", run)
        print(json.dumps(run, indent=2))
    return int(bool(run.get("error") or run["counts"]["failed"] or
                    (args.verify_only and run["counts"]["pending"])))


if __name__ == "__main__":
    raise SystemExit(main())