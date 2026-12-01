"""Approval-gated, source-stratified allocation of related-image components."""

import hashlib
import json
import platform
import random
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import PIL
import scipy
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix

from . import __version__
from .common import Components, MANIFEST_FIELDS, read_csv, relative, resolve, sha256, unique_rows, write_csv, write_json
from .inventory import image_properties
from .quality import DUPLICATE_FIELDS, duplicate_components
from .registry import load_registry
from .templates import DECISION_FIELDS, GROUP_FIELDS, MAPPING_FIELDS, SMARTPHONE_FIELDS

PUBLIC_SPLITS = ("train", "validation", "test_public")
SOURCE_BOUNDARIES = {"": None, "train": "development", "training": "development",
                     "validation": "validation", "val": "validation", "valid": "validation",
                     "test": "test_public", "testing": "test_public"}


def require_approvals(path: Path, inputs: dict[str, Path]) -> None:
    approvals = json.loads(path.read_text(encoding="utf-8"))
    for gate, names in {"G1": ("registry",), "G2": ("mappings",), "G3": ("quality", "decisions")}.items():
        approval = approvals.get(gate, {})
        if not isinstance(approval, dict) or approval.get("status") != "approved" or not all(
            isinstance(approval.get(field), str) and approval[field].strip()
            for field in ("reviewed_by", "reviewed_at", "evidence")
        ):
            raise ValueError(f"{gate}: explicit approved status, reviewed_by, reviewed_at, and evidence are required.")
        for name in names:
            if approval.get("input_sha256", {}).get(name) != sha256(inputs[name]):
                raise ValueError(f"{gate}: input_sha256.{name} does not match {inputs[name]}; review current input and renew approval.")


def join_related(components: Components, memberships: list[tuple[str, str]]) -> None:
    first: dict[str, str] = {}
    for identifier, group in memberships:
        if group in first:
            components.union(identifier, first[group])
        else:
            first[group] = identifier


def reviewed_group_id(group: dict[str, str], retained: bool) -> str | None:
    identifier = group["image_id"]
    if not retained:
        return f"{group['source']}:group:{group['plant_group_id']}" if group["plant_group_id"] else None
    if not group["reviewed_by"] or not group["evidence"] or group["group_status"] not in {"grouped", "singleton"}:
        raise ValueError(f"{identifier}: retained image grouping requires grouped/singleton, reviewed_by, and evidence.")
    if group["group_status"] == "singleton":
        if group["plant_group_id"]:
            raise ValueError(f"{identifier}: a reviewed singleton must leave plant_group_id blank.")
        return f"{group['source']}:singleton:{identifier}"
    if not group["plant_group_id"]:
        raise ValueError(f"{identifier}: grouped images require plant_group_id.")
    return f"{group['source']}:group:{group['plant_group_id']}"


def permitted_splits(members: list[str], inventory: dict[str, dict[str, str]]) -> set[str]:
    sources = {inventory[identifier]["source"] for identifier in members}
    if "smartphone" in sources:
        if len(sources) > 1:
            raise ValueError(f"Holdout leakage: component {members[:5]} connects smartphone and public data. "
                             "Quarantine all connected public images or remove the overlap from the holdout, then review again.")
        return {"test_smartphone"}
    allowed = set(PUBLIC_SPLITS)
    for identifier in members:
        boundary = SOURCE_BOUNDARIES[inventory[identifier]["source_split"].lower()]
        if boundary == "development":
            allowed &= {"train", "validation"}
        elif boundary:
            allowed &= {boundary}
    if not allowed:
        raise ValueError(f"Conflicting source train/test or validation boundaries in component {members[:5]}. "
                         "Review grouping and duplicates; exclude the conflicting images explicitly. Boundaries are never overridden.")
    return allowed


def allocate(groups: list[list[str]], lookup: dict[str, dict[str, str]], fractions: tuple[float, float, float],
             seed: int) -> tuple[dict[str, str], list[str], list[dict[str, object]]]:
    if any(not 0 < value < 1 for value in fractions) or abs(sum(fractions) - 1) > 1e-8:
        raise ValueError("Train, validation, and test fractions must be positive and sum to 1.")
    public = [members for members in groups if lookup[members[0]]["source"] != "smartphone"]
    allowed = [permitted_splits(members, lookup) for members in public]
    strata = sorted({(row["source"], row["standard_label"]) for row in lookup.values() if row["source"] != "smartphone"})
    stratum_index = {key: index for index, key in enumerate(strata)}
    counts = [Counter((lookup[identifier]["source"], lookup[identifier]["standard_label"]) for identifier in members)
              for members in public]
    totals = Counter(key for row in lookup.values() if row["source"] != "smartphone"
                     for key in [(row["source"], row["standard_label"])])
    variables = [(index, split) for index, choices in enumerate(allowed) for split in PUBLIC_SPLITS if split in choices]
    if not variables:
        raise ValueError("No usable public groups remain.")
    warnings = []
    required_strata = set()
    for key in strata:
        count = sum(key in values for values in counts)
        if count < 3:
            warnings.append(f"Small source/class stratum {key}: {count} independent groups; three source-specific splits not required.")
        elif all(any(key in counts[index] and split in choices for index, choices in enumerate(allowed)) for split in PUBLIC_SPLITS):
            required_strata.add(key)
        else:
            warnings.append(f"Source boundaries restrict {key}; missing source-specific partitions are reported, not moved across boundaries.")
    labels = sorted({key[1] for key in strata})
    label_index = {label: index for index, label in enumerate(labels)}
    group_count = len(public)
    stratum_offset = group_count
    class_offset = stratum_offset + len(strata) * 3
    balance_offset = class_offset + len(labels) * 3
    row_count = balance_offset + len(strata) * 3
    coordinates: list[int] = []
    columns: list[int] = []
    coefficients: list[float] = []

    def add(row: int, column: int, value: float) -> None:
        coordinates.append(row)
        columns.append(column)
        coefficients.append(value)

    for column, (index, split) in enumerate(variables):
        split_index = PUBLIC_SPLITS.index(split)
        add(index, column, 1)
        for key, count in counts[index].items():
            add(stratum_offset + stratum_index[key] * 3 + split_index, column, count)
            add(class_offset + label_index[key[1]] * 3 + split_index, column, count)
            add(balance_offset + stratum_index[key] * 3 + split_index, column, count)
    lower = np.full(row_count, -np.inf)
    upper = np.full(row_count, np.inf)
    lower[:group_count] = upper[:group_count] = 1
    lower[class_offset:balance_offset] = 1
    objective = [random.Random(f"{seed}:{index}:{split}").random() * 1e-7 / len(variables) for index, split in variables]
    for key in strata:
        for split_index, fraction in enumerate(fractions):
            offset = stratum_index[key] * 3 + split_index
            if key in required_strata:
                lower[stratum_offset + offset] = 1
            lower[balance_offset + offset] = upper[balance_offset + offset] = totals[key] * fraction
            for sign in (-1, 1):
                column = len(objective)
                add(balance_offset + offset, column, sign)
                objective.append(1.0 / totals[key])
    matrix = coo_matrix((coefficients, (coordinates, columns)), shape=(row_count, len(objective))).tocsc()
    integrality = np.zeros(len(objective))
    integrality[:len(variables)] = 1
    variable_upper = np.full(len(objective), np.inf)
    variable_upper[:len(variables)] = 1
    result = milp(c=np.asarray(objective), integrality=integrality,
                  bounds=Bounds(np.zeros(len(objective)), variable_upper),
                  constraints=LinearConstraint(matrix, lower, upper),
                  options={"time_limit": 60.0, "mip_rel_gap": 0.01})
    if result.status != 0 or result.x is None:
        raise ValueError(f"Cannot produce a complete balanced group split: {result.message}. "
                         "Each class needs independent eligible groups for train, validation, and public test. "
                         "Inspect source boundaries, large duplicate components, and small strata; no partial split was written.")
    assignments = {}
    for position, (index, split) in enumerate(variables):
        if result.x[position] > 0.5:
            for identifier in public[index]:
                assignments[identifier] = split
    for members in groups:
        if lookup[members[0]]["source"] == "smartphone":
            permitted_splits(members, lookup)
            assignments.update(dict.fromkeys(members, "test_smartphone"))
    if len(assignments) != len(lookup):
        raise ValueError("Allocation did not cover every selected image.")
    actual = Counter((lookup[identifier]["source"], lookup[identifier]["standard_label"], split)
                     for identifier, split in assignments.items())
    for label in labels:
        for split in PUBLIC_SPLITS:
            if not any(count and key[1:] == (label, split) for key, count in actual.items()):
                raise ValueError(f"Class {label} is missing required partition {split}; no split written.")
    report = []
    for key in strata:
        for split, fraction in zip(PUBLIC_SPLITS, fractions):
            report.append(dict(source=key[0], standard_label=key[1], project_split=split,
                               count=actual[(*key, split)], target=round(totals[key] * fraction, 3)))
    return assignments, warnings, report


def split(args) -> None:
    root = args.root
    inputs = {name: resolve(root, getattr(args, name)) for name in (
        "registry", "inventory", "mappings", "quality", "duplicates", "groups", "decisions", "approvals")}
    inputs["quality_metadata"] = resolve(root, args.quality_metadata) if args.quality_metadata else inputs["quality"].with_suffix(".meta.json")
    if args.smartphone_metadata:
        inputs["smartphone_metadata"] = resolve(root, args.smartphone_metadata)
    require_approvals(inputs["approvals"], inputs)
    registry = {row["source"]: row for row in load_registry(root, inputs["registry"])}
    inventory_rows = read_csv(inputs["inventory"], MANIFEST_FIELDS)
    inventory = {key[0]: row for key, row in unique_rows(inventory_rows, ("image_id",), "inventory").items()}
    if not inventory:
        raise ValueError("Inventory is empty.")
    qualities = {key[0]: row for key, row in unique_rows(read_csv(inputs["quality"], MANIFEST_FIELDS), ("image_id",), "quality").items()}
    decisions = {key[0]: row for key, row in unique_rows(read_csv(inputs["decisions"], DECISION_FIELDS), ("image_id",), "decisions").items()}
    if set(qualities) != set(inventory) or set(decisions) != set(inventory):
        raise ValueError("Quality and decision CSVs must each cover every inventory image exactly once, with no extra IDs.")
    metadata = json.loads(inputs["quality_metadata"].read_text(encoding="utf-8"))
    for name, field in (("inventory", "inventory_sha256"), ("quality", "quality_sha256"), ("duplicates", "duplicates_sha256")):
        if metadata.get(field) != sha256(inputs[name]):
            raise ValueError(f"Stale quality analysis: {field} mismatch. Rerun quality and renew G3.")
    for identifier, row in inventory.items():
        for field in MANIFEST_FIELDS:
            if field not in {"readable", "phash", "quality_flags"} and row[field] != qualities[identifier][field]:
                raise ValueError(f"{identifier}: inventory {field} differs from approved quality evidence; "
                                 "rebuild quality analysis and renew G3.")
        source = registry.get(row["source"])
        if source is None:
            raise ValueError(f"Unregistered source: {row['source']}")
        path = resolve(root, row["original_path"])
        if relative(root, path) != row["original_path"] or not path.is_relative_to(resolve(root, source["raw_dir"])):
            raise ValueError(f"{identifier}: original_path must be canonical project-relative and inside its registered source.")
        if row["license"] != source["license"] or row["source_url"] != source["source_url"]:
            raise ValueError(f"{identifier}: license/source fields disagree with approved registry; rebuild inventory.")
        if row["source_split"].lower() not in SOURCE_BOUNDARIES:
            raise ValueError(f"{identifier}: unknown source_split {row['source_split']!r}.")
        if qualities[identifier]["sha256"] != row["sha256"] or sha256(path) != row["sha256"]:
            raise ValueError(f"{identifier}: raw content changed; rebuild inventory and quality review.")
        decision = decisions[identifier]
        if decision["decision"] not in {"keep", "exclude"} or not decision["reviewed_by"] or not decision["reason"]:
            raise ValueError(f"{identifier}: decision must be keep/exclude with reviewed_by and reason.")
    mappings = unique_rows(read_csv(inputs["mappings"], MAPPING_FIELDS), ("source", "original_label"), "mappings")
    public_keys = {(row["source"], row["original_label"]) for row in inventory_rows if row["source"] != "smartphone"}
    if set(mappings) != public_keys:
        raise ValueError("Mapping CSV must cover exactly the public source/original_label pairs; smartphone must not appear.")
    for key, mapping in mappings.items():
        if mapping["label_status"] not in {"approved", "excluded"} or not mapping["reviewed_by"]:
            raise ValueError(f"Mapping {key}: explicit approved/excluded status and reviewed_by required.")
        if mapping["label_status"] == "approved" and not mapping["standard_label"]:
            raise ValueError(f"Mapping {key}: approved standard_label cannot be blank.")
    phone_rows = read_csv(inputs["smartphone_metadata"], SMARTPHONE_FIELDS) if "smartphone_metadata" in inputs else []
    phones = {key[0]: row for key, row in unique_rows(phone_rows, ("image_id",), "smartphone metadata").items()}
    for identifier in phones:
        if identifier not in inventory or inventory[identifier]["source"] != "smartphone":
            raise ValueError(f"Smartphone metadata has unknown/non-smartphone ID {identifier}.")
    selected = {}
    for identifier, original in inventory.items():
        if decisions[identifier]["decision"] == "exclude":
            continue
        row = original.copy()
        if original["readable"] != "true" or qualities[identifier]["readable"] != "true" or image_properties(resolve(root, row["original_path"]))["readable"] != "true":
            raise ValueError(f"Selected image {identifier} is unreadable. Explicitly exclude it and renew G3.")
        if row["source"] == "smartphone":
            phone = phones.get(identifier, {})
            if not all(phone.get(field) for field in SMARTPHONE_FIELDS if field != "notes"):
                raise ValueError(f"{identifier}: complete smartphone metadata is required (notes may be empty).")
            if phone["review_status"] != "approved" or phone["label_confidence"] != "high":
                raise ValueError(f"{identifier}: smartphone label requires approved review and high confidence, or explicit exclusion.")
            if phone["file_name"] != Path(row["original_path"]).name:
                raise ValueError(f"{identifier}: smartphone file_name does not match original image.")
            row.update(standard_label=phone["standard_label"], plant_group_id=phone["plant_group_id"])
        else:
            mapping = mappings[(row["source"], row["original_label"])]
            if mapping["label_status"] != "approved":
                raise ValueError(f"{identifier}: mapping is excluded but decision is keep. Resolve the conflict explicitly.")
            row["standard_label"] = mapping["standard_label"]
        row.update(label_status="approved", phash=qualities[identifier]["phash"], quality_flags=qualities[identifier]["quality_flags"])
        selected[identifier] = row
    if not selected:
        raise ValueError("No usable images remain after explicit decisions.")
    class_sources: dict[str, set[str]] = defaultdict(set)
    for row in selected.values():
        if row["source"] != "smartphone":
            class_sources[row["standard_label"]].add(row["source"])
    if not class_sources or any(len(sources) < 2 for sources in class_sources.values()):
        raise ValueError(f"Every kept public class must have usable images from at least two public sources: {dict(class_sources)}")
    for row in selected.values():
        if row["source"] == "smartphone" and row["standard_label"] not in class_sources:
            raise ValueError(f"Smartphone class {row['standard_label']} is outside the approved usable public class list.")
    grouping = unique_rows(read_csv(inputs["groups"], GROUP_FIELDS), ("image_id",), "groups")
    memberships = []
    for key, group in grouping.items():
        identifier = key[0]
        if identifier not in inventory or group["source"] != inventory[identifier]["source"] or group["source"] == "smartphone":
            raise ValueError(f"Group row {identifier}: unknown ID, wrong source, or smartphone (use smartphone metadata).")
        group_id = reviewed_group_id(group, identifier in selected)
        if group_id is not None:
            memberships.append((identifier, group_id))
        if identifier in selected:
            selected[identifier]["plant_group_id"] = group_id
    for identifier, row in selected.items():
        if row["source"] != "smartphone" and (identifier,) not in grouping:
            raise ValueError(f"{identifier}: missing grouping evidence. Import leaf metadata or explicitly review a singleton; "
                             "PlantVillage groups are never inferred from file names or source splits.")
    for identifier, phone in phones.items():
        if phone["plant_group_id"]:
            group_id = f"smartphone:group:{phone['plant_group_id']}"
            memberships.append((identifier, group_id))
            if identifier in selected:
                selected[identifier]["plant_group_id"] = group_id
    components = duplicate_components(list(qualities.values()), int(metadata["phash_distance"]))
    duplicates = read_csv(inputs["duplicates"], DUPLICATE_FIELDS)
    unique_rows(duplicates, ("image_id",), "duplicate memberships")
    duplicate_memberships = []
    for row in duplicates:
        identifier = row["image_id"]
        if identifier not in inventory or not row["duplicate_group_id"]:
            raise ValueError(f"Invalid duplicate membership: {identifier}")
        if any(row[field] != qualities[identifier][field] for field in ("sha256", "phash")):
            raise ValueError(f"Duplicate membership hashes disagree for {identifier}.")
        duplicate_memberships.append((identifier, row["duplicate_group_id"]))
    join_related(components, duplicate_memberships)
    join_related(components, memberships)
    groups = []
    group_ids = {}
    for members in components.groups():
        kept = [identifier for identifier in members if identifier in selected]
        if not kept:
            continue
        permitted_splits(kept, selected)
        if len({selected[identifier]["standard_label"] for identifier in kept}) > 1:
            raise ValueError(f"Related component {kept[:5]} has conflicting approved labels. Review mappings/groups/duplicates.")
        groups.append(kept)
        group_id = "component_" + hashlib.sha256("\n".join(members).encode()).hexdigest()[:24]
        group_ids.update(dict.fromkeys(kept, group_id))
    assignments, warnings, counts = allocate(groups, selected, (args.train_fraction, args.validation_fraction, args.test_fraction), args.seed)
    for identifier, row in selected.items():
        row.update(project_split=assignments[identifier], component_id=group_ids[identifier])
    destination = resolve(root, args.output_dir)
    output_files = {}
    for name in (*PUBLIC_SPLITS, "test_smartphone"):
        path = destination / f"{name}.csv"
        rows = [selected[identifier] for identifier in sorted(selected) if assignments[identifier] == name]
        write_csv(root, path, MANIFEST_FIELDS + ["component_id"], rows)
        output_files[path.name] = sha256(path)
    input_digests = {name: sha256(path) for name, path in inputs.items()}
    configuration = dict(seed=args.seed, fractions=[args.train_fraction, args.validation_fraction, args.test_fraction],
                         phash_distance=int(metadata["phash_distance"]))
    digest = hashlib.sha256(json.dumps(dict(inputs=input_digests, configuration=configuration), sort_keys=True).encode()).hexdigest()
    report = {
        "reproducibility_digest": digest, "inputs": input_digests, "configuration": configuration,
        "outputs": output_files, "selected_images": len(selected), "excluded_images": len(inventory) - len(selected),
        "components": len(groups), "source_class_counts": counts, "limitations": warnings,
        "versions": dict(plant_health=__version__, python=platform.python_version(), pillow=PIL.__version__, numpy=np.__version__, scipy=scipy.__version__),
        "approval_status": {"G1": "approved", "G2": "approved", "G3": "approved", "G4": "pending"},
        "smartphone_images": sum(row["source"] == "smartphone" for row in selected.values()),
        "boundary_policy": "Supplied train may become train/validation only; supplied validation and test stay fixed.",
        "allocation": "Seeded mixed-integer group allocation minimizing source/class count deviations; class coverage is mandatory.",
    }
    if not report["smartphone_images"]:
        report["limitations"].append("No approved smartphone images supplied; test_smartphone.csv is header-only, not a completed holdout.")
    write_json(root, destination / "split_report.json", report)
    print(f"Wrote {len(selected)} images in {len(groups)} isolated components. G4 split acceptance remains pending.")
    for warning in report["limitations"]:
        print(f"Warning: {warning}")