"""Build auditable release candidates without granting human approval gates."""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

from plant_health.common import Components, MANIFEST_FIELDS, filesystem_root, output_path, read_csv, relative, sha256, unique_rows, write_csv, write_json
from plant_health.registry import REGISTRY_FIELDS, load_registry
from plant_health.splitting import PUBLIC_SPLITS, allocate, join_related, permitted_splits
from plant_health.templates import DECISION_FIELDS, GROUP_FIELDS, MAPPING_FIELDS

POLICY = "conservative_handoff_v1"


def collect_references(root: Path) -> None:
    from download_official_datasets import transfer, utc
    destination = output_path(root, Path("reports/source_references"))
    marker = destination / "references.json"
    if marker.exists():
        previous = json.loads(marker.read_text(encoding="utf-8"))
        for item in previous["files"]:
            path = output_path(root, root / item["path"])
            if not path.is_relative_to(destination) or sha256(path) != item["sha256"]:
                raise ValueError("Retained source reference changed; preserve review evidence")
        print("Verified retained source papers and reference pages.")
        return
    references = [
        dict(source="plantvillage", arxiv="1511.08060v2", title="An open access repository of images on plant health to enable the development of mobile disease diagnostics",
             authors=["David P. Hughes", "Marcel Salathe"], year=2015, dataset="https://huggingface.co/datasets/mohanty/PlantVillage"),
        dict(source="plantdoc", arxiv="1911.10317v1", title="PlantDoc: A Dataset for Visual Plant Disease Detection",
             authors=["Davinder Singh", "Naman Jain", "Pranjali Jain", "Pratik Kayal", "Sudhakar Kumawat", "Nipun Batra"], year=2019, dataset="https://github.com/pratikkayal/PlantDoc-Dataset"),
        dict(source="plantwild_v2", arxiv="2408.03120", title="Benchmarking In-the-Wild Multimodal Plant Disease Recognition and A Versatile Baseline",
             authors=["Tianqi Wei", "Zhi Chen", "Zi Huang", "Xin Yu"], year=2024, dataset="https://tqwei05.github.io/PlantWild/"),
    ]
    (destination / "provenance").mkdir(parents=True, exist_ok=True)
    files = []
    for reference in references:
        for kind, prefix, extension in (("paper", "pdf", "pdf"), ("reference", "abs", "html")):
            url = f"https://arxiv.org/{prefix}/{reference['arxiv']}"
            path = destination / reference["source"] / f"{kind}.{extension}"
            transfer(destination, url, path)
            if kind == "paper":
                with path.open("rb") as stream:
                    if stream.read(5) != b"%PDF-":
                        raise ValueError(f"Reference download is not a PDF: {url}")
            files.append(dict(source=reference["source"], kind=kind, source_url=url, path=relative(root, path), sha256=sha256(path), bytes=path.stat().st_size))
    write_json(root, marker, dict(references=references, files=files, collected_at=utc(),
               license_status="Paper licenses and dataset licenses are distinct; retained references do not grant image-use approval",
               notes="PlantWild paper introduces the original dataset; publisher page separately describes expert-refined v2"))
    print("Retained and checksummed all three source papers and reference pages; use approvals unchanged.")


def prepare(root: Path, destination: Path, seed: int) -> None:
    paths = {
        "registry": root / "data/manifests/dataset_registry.csv",
        "inventory": root / "data/manifests/image_inventory.csv",
        "quality": root / "data/manifests/quality_report.csv",
        "duplicates": root / "data/manifests/duplicate_groups.csv",
        "mappings": root / "data/manifests/review/mapping_review.csv",
        "groups": root / "data/manifests/review/groups.csv",
        "decisions": root / "data/manifests/review/quality_decisions.csv",
        "resolution": root / "data/manifests/resolution/resolution_report.json",
        "resolved_decisions": root / "data/manifests/resolution/quality_decisions_resolved.csv",
        "quality_metadata": root / "data/manifests/quality_report.meta.json",
    }
    destination = output_path(root, destination)
    if any(path.is_relative_to(destination) for path in paths.values()):
        raise ValueError("Candidate output directory must not contain pipeline inputs")
    digests = {name: sha256(path) for name, path in paths.items()}
    configuration = dict(policy=POLICY, seed=seed, fractions=[0.7, 0.15, 0.15])
    marker = destination / "handoff_report.json"
    if marker.exists():
        previous = json.loads(marker.read_text(encoding="utf-8"))
        if previous["input_sha256"] != digests or previous["configuration"] != configuration:
            raise ValueError("Inputs changed; use a new versioned handoff destination")
        for name, checksum in previous["output_sha256"].items():
            path = output_path(root, destination / name)
            if not path.is_relative_to(destination) or sha256(path) != checksum:
                raise ValueError("Candidate artifact changed; preserve review work and use a new destination")
        print(f"Verified unchanged handoff candidate: {previous['selected_images']:,} images; human approvals pending.")
        return
    if destination.exists() and any(destination.iterdir()):
        raise ValueError("Refusing a nonempty or partially generated handoff directory")
    registry = load_registry(root, paths["registry"], allow_pending=True)
    quality_meta = json.loads(paths["quality_metadata"].read_text(encoding="utf-8"))
    for name in ("inventory", "quality", "duplicates"):
        if quality_meta[f"{name}_sha256"] != digests[name]:
            raise ValueError(f"Stale quality binding: {name}")
    resolution = json.loads(paths["resolution"].read_text(encoding="utf-8"))
    for name, checksum in resolution["input_sha256"].items():
        if checksum != digests[name]:
            raise ValueError(f"Stale conflict resolution: {name}")
    if resolution["output_sha256"]["quality_decisions_resolved.csv"] != digests["resolved_decisions"]:
        raise ValueError("Conflict decisions changed since their recorded audit")
    inventory = {key[0]: row for key, row in unique_rows(read_csv(paths["inventory"], MANIFEST_FIELDS), ("image_id",), "inventory").items()}
    quality = {key[0]: row for key, row in unique_rows(read_csv(paths["quality"], MANIFEST_FIELDS), ("image_id",), "quality").items()}
    groups = {key[0]: row for key, row in unique_rows(read_csv(paths["groups"], GROUP_FIELDS), ("image_id",), "groups").items()}
    resolved = {key[0]: row for key, row in unique_rows(read_csv(paths["resolved_decisions"], DECISION_FIELDS), ("image_id",), "decisions").items()}
    if set(inventory) != set(quality) or set(inventory) != set(groups) or set(inventory) != set(resolved):
        raise ValueError("Inventory, quality, groups, and decisions must cover the same image identities")
    mappings = read_csv(paths["mappings"], MAPPING_FIELDS)
    mapping_lookup = unique_rows(mappings, ("source", "original_label"), "mappings")
    if set(mapping_lookup) != {(row["source"], row["original_label"]) for row in inventory.values()}:
        raise ValueError("Mapping proposals must cover all public source labels")
    label_sources = defaultdict(set)
    for row in mappings:
        if row["standard_label"] and row["label_status"] != "excluded":
            label_sources[row["standard_label"]].add(row["source"])
    shared = {label for label, sources in label_sources.items() if sources == {"plantvillage", "plantdoc"}}
    selections = {}
    reasons = {}
    proposed_groups = []
    memberships = []
    for identifier, original in inventory.items():
        if original["source"] not in {"plantvillage", "plantdoc"}:
            raise ValueError("External evaluation data must never enter this public handoff")
        if any(original[field] != quality[identifier][field] for field in MANIFEST_FIELDS if field not in {"readable", "phash", "quality_flags"}):
            raise ValueError(f"Inventory differs from quality provenance: {identifier}")
        group = dict(groups[identifier])
        if group["source"] != original["source"]:
            raise ValueError(f"Grouping source mismatch: {identifier}")
        if original["source"] == "plantdoc" and not group["plant_group_id"]:
            token = hashlib.sha256(original["original_label"].encode()).hexdigest()[:20]
            group.update(plant_group_id="conservative-class-" + token, group_status="grouped",
                         reviewed_by="", evidence="Proposed conservative source/class cohort, not a biological leaf ID; all views in this source class stay together")
        proposed_groups.append(group)
        if group["plant_group_id"]:
            memberships.append((identifier, f"{group['source']}:group:{group['plant_group_id']}"))
        mapping = mapping_lookup[(original["source"], original["original_label"])]
        if resolved[identifier]["decision"] == "exclude":
            reasons[identifier] = "Existing reviewed/authorized exclusion: " + resolved[identifier]["reason"]
        elif mapping["standard_label"] not in shared or mapping["label_status"] == "excluded":
            reasons[identifier] = "No clear proposed shared class in both public sources; ambiguous/source-only label excluded by candidate policy"
        elif original["readable"] != "true" or quality[identifier]["readable"] != "true":
            reasons[identifier] = "Unreadable original"
        elif quality[identifier]["quality_flags"]:
            reasons[identifier] = "Conservative candidate exclusion for quality flags: " + quality[identifier]["quality_flags"]
        elif not group["plant_group_id"]:
            reasons[identifier] = "Publisher leaf grouping unavailable; no singleton inferred"
        elif original["source"] == "plantvillage" and not group["evidence"]:
            reasons[identifier] = "Missing publisher grouping evidence"
        else:
            row = dict(quality[identifier])
            row.update(standard_label=mapping["standard_label"], label_status="review",
                       plant_group_id=f"{group['source']}:group:{group['plant_group_id']}", eligibility="candidate_not_approved")
            selections[identifier] = row
    components = Components(list(inventory))
    duplicates = read_csv(paths["duplicates"], ["image_id", "duplicate_group_id", "sha256", "phash"])
    unique_rows(duplicates, ("image_id",), "duplicate memberships")
    for row in duplicates:
        if row["image_id"] not in quality or any(row[field] != quality[row["image_id"]][field] for field in ("sha256", "phash")):
            raise ValueError("Invalid or stale duplicate membership")
    join_related(components, [(row["image_id"], row["duplicate_group_id"]) for row in duplicates])
    join_related(components, memberships)
    for members in components.groups():
        kept = [identifier for identifier in members if identifier in selections]
        if any(inventory[identifier]["source_split"].lower() in {"test", "testing"} for identifier in kept):
            for identifier in list(kept):
                if inventory[identifier]["source_split"].lower() in {"train", "training", "validation", "val", "valid"}:
                    reasons[identifier] = "Conservative group connects development image to original test image; original test protected"
                    del selections[identifier]
            kept = [identifier for identifier in kept if identifier in selections]
        if len({selections[identifier]["standard_label"] for identifier in kept}) > 1:
            for identifier in kept:
                reasons[identifier] = "Conservative component has incompatible proposed canonical labels; no diagnosis selected"
                del selections[identifier]
    cohorts = []
    class_choices = defaultdict(set)
    class_sources = defaultdict(set)
    for members in components.groups():
        kept = [identifier for identifier in members if identifier in selections]
        if kept:
            allowed = permitted_splits(kept, selections)
            label = selections[kept[0]]["standard_label"]
            class_choices[label].update(allowed)
            class_sources[label].update(selections[identifier]["source"] for identifier in kept)
            cohorts.append(kept)
    feasible = {label for label in class_choices if class_choices[label] == set(PUBLIC_SPLITS) and len(class_sources[label]) == 2}
    for identifier, row in list(selections.items()):
        if row["standard_label"] not in feasible:
            reasons[identifier] = "Class lacks two usable public sources or eligible train/validation/test groups after conservative exclusions"
            del selections[identifier]
    cohorts = [[identifier for identifier in members if identifier in selections] for members in cohorts]
    cohorts = [members for members in cohorts if members]
    allocation_error = ""
    counts = []
    warnings = []
    assignments = {}
    try:
        assignments, warnings, counts = allocate(cohorts, selections, (0.7, 0.15, 0.15), seed)
    except ValueError as error:
        allocation_error = str(error)
    outputs = []
    for members in components.groups():
        token = "component_" + hashlib.sha256("\n".join(members).encode()).hexdigest()[:24]
        for identifier in members:
            if identifier in selections:
                selections[identifier].update(component_id=token, project_split=assignments.get(identifier, ""))
    for split_name in PUBLIC_SPLITS:
        path = destination / f"{split_name}_candidates.csv"
        write_csv(root, path, MANIFEST_FIELDS + ["component_id", "eligibility"],
                  [row for identifier, row in sorted(selections.items()) if assignments.get(identifier) == split_name])
        outputs.append(path)
    decisions = [dict(image_id=identifier, decision="exclude" if identifier in reasons else "keep", reviewed_by="",
                      reason=reasons.get(identifier, "Candidate: shared source label, readable, no quality flags, conservative grouping; human review pending"))
                 for identifier in sorted(inventory)]
    for name, fields, rows in (("quality_decisions_proposed.csv", DECISION_FIELDS, decisions),
                               ("groups_proposed.csv", GROUP_FIELDS, proposed_groups),
                               ("mappings_proposed.csv", MAPPING_FIELDS, mappings),
                               ("registry_snapshot.csv", REGISTRY_FIELDS, registry)):
        path = destination / name
        write_csv(root, path, fields, rows)
        outputs.append(path)
    selected_counts = Counter((row["source"], row["standard_label"], row["project_split"]) for row in selections.values())
    report = dict(configuration=configuration, input_sha256=digests,
                  output_sha256={path.name: sha256(path) for path in outputs}, selected_images=len(selections),
                  excluded_images=len(reasons), proposed_classes=sorted({row["standard_label"] for row in selections.values()}),
                  exclusion_reasons=dict(Counter(reasons.values())),
                  split_counts=dict(Counter(assignments.values())), source_class_counts=counts,
                  allocation_error=allocation_error, warnings=warnings,
                  plantdoc_development_images=sum(count for (source, label, split_name), count in selected_counts.items() if source == "plantdoc" and split_name == "train"),
                  grouping_policy="Known PlantVillage leaf IDs only; missing PlantVillage groups excluded; missing PlantDoc IDs form conservative whole-source-class cohorts, not invented leaf IDs",
                  quality_policy="Candidate policy excludes every flagged image; flags are not independently confirmed defects",
                  approval_status={gate: "pending" for gate in ("G1", "G2", "G3", "G4")},
                  limitations=["Candidates only; do not train or feed to production preprocessing before actual approval and split execution",
                               "Publisher labels are inherited proposals, not independently verified diagnoses",
                               "Conservative grouping may remove most/all PlantDoc training images, limiting E2-E4 comparisons",
                               "Known duplicate/group isolation does not prove complete biological independence",
                               "External website data is excluded and remains separately reviewed for E5"])
    write_json(root, marker, report)
    print(f"Prepared {len(selections):,} public candidates; split counts {dict(Counter(assignments.values()))}; classes {len(report['proposed_classes'])}; PlantDoc training images {report['plantdoc_development_images']}. G1-G4 pending.")
    if allocation_error:
        print("Allocation blocked: " + allocation_error)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--output-dir", type=Path, default=Path("data/manifests/handoff_candidate"))
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--collect-references", action="store_true", help="Retain official source papers/reference pages with checksums; no license approval implied")
    args = parser.parse_args(argv)
    root = filesystem_root(args.root)
    if args.collect_references:
        collect_references(root)
    prepare(root, args.output_dir, args.seed)


if __name__ == "__main__":
    main()