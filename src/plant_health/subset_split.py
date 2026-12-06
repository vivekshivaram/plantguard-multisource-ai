"""Leakage-safe train / validation / test split and 3-fold CV for the subset.

Rules, applied in order (each excluded image records its reason):

1. PlantVillage images whose file has no unambiguous publisher leaf ID are
   excluded: without it, other photos of the same leaf cannot be identified.
2. Images are linked into connected *groups* by (a) the same PlantVillage leaf
   ID and (b) exact SHA-256 or near-duplicate pHash matches (Hamming <= 6),
   across both sources.
3. A group whose members carry different class labels is excluded entirely.
4. Original test partitions are kept as the public test set
   (``test_public``). Development images in a group that also contains a test
   image are excluded ("holdout-first"), so no group crosses train/test.
5. The remaining development groups are assigned to train (~85%) or
   validation (~15%) and to one of three cross-validation folds, stratified by
   source and class, so that every group stays in a single partition/fold.
"""

from __future__ import annotations

import random
from collections import Counter, defaultdict
from pathlib import Path

from .common import Components, read_csv, write_csv
from .quality import duplicate_components
from .subset_data import INVENTORY_FIELDS, load_inventory

SPLITS = Path("data/manifests/subset/splits.csv")
SPLIT_FIELDS = INVENTORY_FIELDS + ["group_id", "project_split", "cv_fold", "exclusion_reason"]
PHASH_RADIUS = 6
VALIDATION_FRACTION = 0.15
FOLDS = 3


def _assign_groups(groups: list[list[dict]], seed: int) -> None:
    """Assign validation membership and CV folds to whole groups.

    Groups are stratified by the (source, class) of their first member. Within
    a stratum, groups are shuffled with a fixed seed and then placed largest
    first into the fold that currently holds the fewest images, which keeps
    fold sizes balanced. Validation groups are chosen the same way until about
    15% of the stratum's images are reached.
    """
    strata: dict[tuple[str, str], list[list[dict]]] = defaultdict(list)
    for group in groups:
        strata[(group[0]["source"], group[0]["standard_label"])].append(group)
    generator = random.Random(seed)
    for key in sorted(strata):
        members = strata[key]
        generator.shuffle(members)
        members.sort(key=len, reverse=True)  # stable: equal sizes keep shuffled order
        fold_sizes = [0] * FOLDS
        for group in members:
            fold = min(range(FOLDS), key=lambda index: (fold_sizes[index], index))
            fold_sizes[fold] += len(group)
            for row in group:
                row["cv_fold"] = str(fold)
        total = sum(len(group) for group in members)
        target, taken = round(total * VALIDATION_FRACTION), 0
        for group in reversed(members):  # small groups first gives finer control
            split = "validation" if taken < target else "train"
            taken += len(group) if split == "validation" else 0
            for row in group:
                row["project_split"] = split


def build_splits(root: Path, seed: int = 42) -> list[dict]:
    """Create ``data/manifests/subset/splits.csv`` from the subset inventory."""
    rows = load_inventory(root)
    for row in rows:
        row.update(group_id="", project_split="", cv_fold="", exclusion_reason="")
    by_id = {row["image_id"]: row for row in rows}

    for row in rows:  # rule 1
        if row["source"] == "plantvillage" and not row["plant_group_id"]:
            row["exclusion_reason"] = "plantvillage_missing_leaf_id"
    kept = [row for row in rows if not row["exclusion_reason"]]

    components = duplicate_components(kept, PHASH_RADIUS)  # rule 2
    links = Components([row["image_id"] for row in kept])
    for group in components.groups():
        for other in group[1:]:
            links.union(group[0], other)
    first_by_leaf: dict[str, str] = {}
    for row in kept:
        if row["plant_group_id"]:
            first = first_by_leaf.setdefault(row["plant_group_id"], row["image_id"])
            links.union(first, row["image_id"])

    development = []
    for number, identifiers in enumerate(links.groups()):
        group = [by_id[identifier] for identifier in identifiers]
        for row in group:
            row["group_id"] = f"g{number:05d}"
        if len({row["standard_label"] for row in group}) > 1:  # rule 3
            for row in group:
                row["exclusion_reason"] = "duplicate_group_label_conflict"
            continue
        has_test = any(row["source_split"] == "test" for row in group)  # rule 4
        dev_rows = []
        for row in group:
            if row["source_split"] == "test":
                row["project_split"] = "test_public"
            elif has_test:
                row["exclusion_reason"] = "duplicate_of_test_image"
            else:
                dev_rows.append(row)
        if dev_rows:
            development.append(dev_rows)

    _assign_groups(development, seed)  # rule 5
    for row in rows:
        if row["exclusion_reason"]:
            row["project_split"], row["cv_fold"] = "excluded", ""
    write_csv(root, root / SPLITS, SPLIT_FIELDS, rows)
    return rows


def load_splits(root: Path) -> list[dict]:
    return read_csv(root / SPLITS, SPLIT_FIELDS)


def leakage_report(rows: list[dict]) -> dict:
    """Verify split invariants; returns counts and a list of violations."""
    violations = []
    group_partitions: dict[str, set] = defaultdict(set)
    group_folds: dict[str, set] = defaultdict(set)
    for row in rows:
        if row["project_split"] == "excluded":
            continue
        group_partitions[row["group_id"]].add("test" if row["project_split"] == "test_public" else "dev")
        if row["cv_fold"]:
            group_folds[row["group_id"]].add(row["cv_fold"])
        if row["project_split"] == "test_public" and row["source_split"] != "test":
            violations.append(f"{row['image_id']}: non-original-test image in test_public")
        if row["project_split"] in ("train", "validation") and row["source_split"] == "test":
            violations.append(f"{row['image_id']}: original test image in development")
    violations += [f"group {g} crosses dev/test" for g, parts in group_partitions.items() if len(parts) > 1]
    violations += [f"group {g} crosses CV folds" for g, folds in group_folds.items() if len(folds) > 1]
    hashes: dict[str, set] = defaultdict(set)
    for row in rows:
        if row["project_split"] != "excluded":
            hashes[row["sha256"]].add("test" if row["project_split"] == "test_public" else "dev")
    violations += [f"sha256 {h[:12]} in dev and test" for h, parts in hashes.items() if len(parts) > 1]
    counts = Counter((row["project_split"], row["source"], row["standard_label"]) for row in rows)
    return {
        "violations": violations,
        "counts": {"|".join(key): value for key, value in sorted(counts.items())},
        "exclusions": dict(Counter(row["exclusion_reason"] for row in rows if row["exclusion_reason"])),
        "fold_sizes": dict(sorted(Counter(row["cv_fold"] for row in rows if row["cv_fold"]).items())),
    }
