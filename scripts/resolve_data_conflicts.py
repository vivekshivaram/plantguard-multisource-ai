"""Apply an explicit holdout-first quarantine policy without granting approvals."""

import argparse
import json
from collections import Counter
from pathlib import Path

from plant_health.common import Components, MANIFEST_FIELDS, filesystem_root, output_path, read_csv, resolve, sha256, unique_rows, write_csv, write_json
from plant_health.splitting import join_related, permitted_splits
from plant_health.templates import DECISION_FIELDS, GROUP_FIELDS, MAPPING_FIELDS

POLICY = "holdout_first_v1"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--output-dir", type=Path, default=Path("data/manifests/resolution"))
    args = parser.parse_args(argv)
    root = filesystem_root(args.root)
    inputs = {name: root / "data/manifests" / filename for name, filename in {
        "inventory": "image_inventory.csv", "quality": "quality_report.csv", "duplicates": "duplicate_groups.csv",
        "groups": "review/groups.csv", "mappings": "review/mapping_review.csv", "decisions": "review/quality_decisions.csv",
    }.items()}
    destination = output_path(root, args.output_dir)
    targets = [destination / name for name in ("resolution.csv", "quality_decisions_resolved.csv", "resolution_report.json")]
    for target in targets:
        output_path(root, target)
    if set(targets) & set(inputs.values()):
        raise ValueError("Resolution outputs cannot replace original inputs")
    rows = read_csv(inputs["inventory"], MANIFEST_FIELDS)
    lookup = {key[0]: row for key, row in unique_rows(rows, ("image_id",), "inventory").items()}
    if not lookup:
        raise ValueError("Inventory is empty")
    quality = {key[0]: row for key, row in unique_rows(read_csv(inputs["quality"], MANIFEST_FIELDS), ("image_id",), "quality").items()}
    metadata = json.loads(inputs["quality"].with_suffix(".meta.json").read_text())
    for name in ("inventory", "quality", "duplicates"):
        if metadata.get(f"{name}_sha256") != sha256(inputs[name]):
            raise ValueError(f"Stale {name} quality provenance")
    if set(quality) != set(lookup):
        raise ValueError("Quality coverage differs from inventory")
    for identifier, row in lookup.items():
        if any(row[field] != quality[identifier][field] for field in MANIFEST_FIELDS if field not in {"readable", "phash", "quality_flags"}):
            raise ValueError(f"Quality provenance changed: {identifier}")
    groups = read_csv(inputs["groups"], GROUP_FIELDS)
    decisions = {key[0]: row for key, row in unique_rows(read_csv(inputs["decisions"], DECISION_FIELDS), ("image_id",), "decisions").items()}
    group_lookup = unique_rows(groups, ("image_id",), "groups")
    if set(decisions) != set(lookup) or set(group_lookup) != {(identifier,) for identifier in lookup}:
        raise ValueError("Grouping and quality decisions must cover the full inventory")
    mappings = unique_rows(read_csv(inputs["mappings"], MAPPING_FIELDS), ("source", "original_label"), "mappings")
    canonical = {identifier: mappings.get((row["source"], row["original_label"]), {}).get("standard_label", "")
                 for identifier, row in lookup.items()}
    components = Components(list(lookup))
    duplicates = read_csv(inputs["duplicates"], ["image_id", "duplicate_group_id", "sha256", "phash"])
    unique_rows(duplicates, ("image_id",), "duplicate memberships")
    for row in duplicates:
        if row["image_id"] not in quality or not row["duplicate_group_id"] or any(
            row[field] != quality[row["image_id"]][field] for field in ("sha256", "phash")
        ):
            raise ValueError("Invalid duplicate membership")
    join_related(components, [(row["image_id"], row["duplicate_group_id"]) for row in duplicates])
    memberships = []
    for row in groups:
        if row["source"] != lookup[row["image_id"]]["source"]:
            raise ValueError("Group source differs from inventory")
        if row["group_status"] == "grouped" and row["plant_group_id"]:
            memberships.append((row["image_id"], f"{row['source']}:{row['plant_group_id']}"))
    join_related(components, memberships)
    exclusions = {identifier: f"Existing exclusion preserved: {row['reason']}"
                  for identifier, row in decisions.items() if row["decision"] == "exclude"}
    baseline_conflicts = 0
    output = []
    for members in components.groups():
        try:
            permitted_splits(members, lookup)
        except ValueError:
            baseline_conflicts += 1
        retained = [identifier for identifier in members if identifier not in exclusions]
        has_private_holdout = any(lookup[identifier]["source"] == "smartphone" for identifier in retained)
        has_test = any(lookup[identifier]["source_split"].lower() in {"test", "testing"} for identifier in retained)
        for identifier in retained:
            row = lookup[identifier]
            if has_private_holdout and row["source"] != "smartphone":
                exclusions[identifier] = "Quarantine public overlap with existing private holdout"
            elif has_test and row["source"] != "smartphone" and row["source_split"].lower() not in {"test", "testing"}:
                exclusions[identifier] = "Quarantine development member of component containing original test image"
        retained = [identifier for identifier in retained if identifier not in exclusions]
        labels = {canonical[identifier] for identifier in retained if canonical[identifier]}
        if len(labels) > 1:
            for identifier in retained:
                exclusions[identifier] = "Quarantine component with incompatible proposed class labels; no diagnosis guessed"
            retained = []
        if retained:
            permitted_splits(retained, lookup)
        for identifier in members:
            row = lookup[identifier]
            output.append(dict(image_id=identifier, source=row["source"], source_split=row["source_split"],
                               original_path=row["original_path"], component_id=members[0],
                               action="exclude" if identifier in exclusions else "retain_candidate",
                               reason=exclusions.get(identifier, "No conflict under this policy; label, quality, and grouping review still required"), policy=POLICY))
    output.sort(key=lambda row: row["image_id"])
    resolved_decisions = []
    for identifier in sorted(lookup):
        row = decisions[identifier].copy()
        if identifier in exclusions and row["decision"] != "exclude":
            row.update(decision="exclude", reviewed_by=f"automated:{POLICY}", reason=exclusions[identifier])
        resolved_decisions.append(row)
    digests = {name: sha256(path) for name, path in inputs.items()}
    report = dict(policy=POLICY, input_sha256=digests, images=len(lookup), excluded_images=len(exclusions),
                  retained_candidates=len(lookup) - len(exclusions), original_boundary_conflict_components=baseline_conflicts,
                  retained_boundary_conflict_components=0, retained_incompatible_proposed_label_components=0,
                  excluded_by_source=dict(Counter(lookup[identifier]["source"] for identifier in exclusions)),
                  excluded_by_reason=dict(Counter(exclusions.values())),
                  approval_status="No license, label, quality, grouping, or G1-G4 approval granted",
                  limitations=["Original files and source partitions unchanged; exclusions only affect generated candidate manifests.",
                               "Missing leaf/plant grouping remains unresolved; absence is not singleton evidence.",
                               "Canonical labels are proposals; this policy does not verify disease diagnoses.",
                               "No final split or independently sourced evaluation set is certified."])
    if targets[2].exists():
        previous = json.loads(targets[2].read_text())
        if previous.get("input_sha256") != digests:
            raise ValueError("Resolution inputs changed; choose a fresh --output-dir to preserve earlier decisions")
        for name, checksum in previous.get("output_sha256", {}).items():
            if name not in {targets[0].name, targets[1].name} or sha256(destination / name) != checksum:
                raise ValueError("Generated resolution was edited; choose a fresh output directory")
    elif any(path.exists() for path in targets):
        raise ValueError("Partial resolution outputs exist; choose a fresh output directory")
    write_csv(root, targets[0], ["image_id", "source", "source_split", "original_path", "component_id", "action", "reason", "policy"], output)
    write_csv(root, targets[1], DECISION_FIELDS, resolved_decisions)
    report["output_sha256"] = {path.name: sha256(path) for path in targets[:2]}
    write_json(root, targets[2], report)
    print(f"Resolved {baseline_conflicts} original boundary-conflict components; quarantined {len(exclusions):,} images; {report['retained_candidates']:,} candidates remain. Approvals unchanged.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())