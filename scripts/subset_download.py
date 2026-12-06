"""Step 1: download the six-class subset and build its inventory.

Usage (from the repository root, inside the project virtual environment)::

    python scripts/subset_download.py            # download + inventory
    python scripts/subset_download.py --inventory-only

About 105 MB of PlantVillage and 578 PlantDoc images are fetched from the
same pinned upstream versions as the full official downloader.
"""

import argparse
import collections
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from plant_health import subset_data  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--inventory-only", action="store_true", help="Skip downloads; rebuild the inventory")
    parser.add_argument("--workers", type=int, default=8, help="Processes for image inspection")
    args = parser.parse_args()
    if not args.inventory_only:
        subset_data.download_plantvillage(ROOT)
        subset_data.download_plantdoc(ROOT)
    rows = subset_data.build_inventory(ROOT, args.workers)
    counts = collections.Counter((row["source"], row["source_split"], row["standard_label"]) for row in rows)
    for key, count in sorted(counts.items()):
        print(*key, count, sep="\t")
    print(f"Inventory: {len(rows)} images -> {subset_data.INVENTORY}")


if __name__ == "__main__":
    main()
