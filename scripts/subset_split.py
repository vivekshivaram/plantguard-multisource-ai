"""Step 2: build the leakage-safe split and write a data summary.

Usage (from the repository root)::

    python scripts/subset_split.py

Writes ``data/manifests/subset/splits.csv`` (ignored by Git) and the small,
committed summary ``results/data/split_summary.json``.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from plant_health import subset_split  # noqa: E402
from plant_health.common import sha256  # noqa: E402


def main() -> None:
    rows = subset_split.build_splits(ROOT)
    report = subset_split.leakage_report(rows)
    report["splits_sha256"] = sha256(ROOT / subset_split.SPLITS)
    output = ROOT / "results/data/split_summary.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    for key, value in report["counts"].items():
        print(key, value)
    print("exclusions:", report["exclusions"])
    print("fold sizes:", report["fold_sizes"])
    if report["violations"]:
        raise SystemExit(f"Leakage check FAILED: {report['violations'][:5]}")
    print("Leakage check passed: no group or file crosses dev/test or CV folds.")


if __name__ == "__main__":
    main()
