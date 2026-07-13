"""Manifest runner that exercises only the public HypoDoc API."""

from __future__ import annotations

import json
from importlib import resources
from importlib.resources.abc import Traversable
from pathlib import Path, PureWindowsPath
import posixpath
from typing import Any
from urllib.parse import unquote, urlsplit

from jsonschema.exceptions import SchemaError, ValidationError

from hypodoc.contracts import validate_contract
from hypodoc.protocol import canonical_json
from hypodoc.registry import RegistryError, registry_digest


class ConformanceContractError(ValueError):
    """Raised when a conformance manifest or referenced contract is malformed."""


def conformance_manifest_resource() -> Traversable:
    """Return the installed public conformance manifest package resource."""

    packaged = resources.files("hypodoc").joinpath(
        "resources", "conformance", "manifest.json"
    )
    if packaged.is_file():
        return packaged
    return Path(__file__).resolve().parents[3] / "fixtures" / "manifest.json"


def _json_pointer(document: Any, pointer: str) -> Any:
    current = document
    for encoded_token in pointer.removeprefix("/").split("/"):
        if "~" in encoded_token:
            index = 0
            while index < len(encoded_token):
                if encoded_token[index] == "~" and (
                    index + 1 == len(encoded_token)
                    or encoded_token[index + 1] not in "01"
                ):
                    raise ConformanceContractError(
                        f"invalid JSON Pointer token: {encoded_token!r}"
                    )
                index += 2 if encoded_token[index] == "~" else 1
        token = encoded_token.replace("~1", "/").replace("~0", "~")
        try:
            if isinstance(current, dict):
                current = current[token]
            elif isinstance(current, list):
                if token == "-" or (len(token) > 1 and token.startswith("0")):
                    raise KeyError(token)
                current = current[int(token)]
            else:
                raise KeyError(token)
        except (KeyError, IndexError, ValueError) as exc:
            raise ConformanceContractError(
                f"JSON Pointer does not select a value: {pointer!r}"
            ) from exc
    return current


def _expected_value(reference: str, manifest_root: Path) -> Any:
    parts = urlsplit(reference)
    if parts.scheme or parts.netloc or parts.query:
        raise ConformanceContractError(
            f"expected_result must be a relative JSON URI-reference: {reference!r}"
        )
    relative_path = unquote(parts.path)
    if (
        not relative_path
        or not relative_path.endswith(".json")
        or Path(relative_path).is_absolute()
        or PureWindowsPath(relative_path).is_absolute()
    ):
        raise ConformanceContractError(
            f"expected_result must name a relative JSON document: {reference!r}"
        )
    expected_path = (manifest_root / relative_path).resolve()
    if expected_path != manifest_root and manifest_root not in expected_path.parents:
        raise ConformanceContractError(
            f"expected result escapes the manifest directory: {reference!r}"
        )
    try:
        document = json.loads(expected_path.read_bytes().decode("utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ConformanceContractError(str(exc)) from exc

    fragment = unquote(parts.fragment)
    if not fragment:
        return document
    if fragment.startswith("/"):
        return _json_pointer(document, fragment)
    if "/" in fragment or not isinstance(document, dict) or fragment not in document:
        raise ConformanceContractError(
            f"expected-result anchor does not select a top-level key: {fragment!r}"
        )
    return document[fragment]


def _contains_matches(
    expected: Any, actual: Any, feature_ids: frozenset[str]
) -> bool:
    if isinstance(actual, dict):
        return isinstance(expected, dict) and _projection_matches(
            expected, actual, feature_ids
        )
    if isinstance(actual, list):
        expected_items = expected if isinstance(expected, list) else [expected]

        def assign(expected_index: int, used: frozenset[int]) -> bool:
            if expected_index == len(expected_items):
                return True
            return any(
                _projection_matches(
                    expected_items[expected_index], actual_item, feature_ids
                )
                and assign(expected_index + 1, used | {actual_index})
                for actual_index, actual_item in enumerate(actual)
                if actual_index not in used
            )

        return assign(0, frozenset())
    return type(expected) is type(actual) and expected == actual


def _projection_matches(
    expected: Any, actual: Any, feature_ids: frozenset[str]
) -> bool:
    if isinstance(expected, dict):
        if not isinstance(actual, dict):
            return False

        if (
            expected.get("protocol") == "hypodoc.ir/v1"
            and actual.get("protocol") == "hypodoc.validation/v1"
        ):
            ir = actual.get("ir")
            return isinstance(ir, dict) and _projection_matches(
                expected, ir, feature_ids
            )

        if (
            "code" in expected
            and "rule_id" in expected
            and actual.get("protocol") == "hypodoc.validation/v1"
        ):
            diagnostics = actual.get("diagnostics")
            if not isinstance(diagnostics, list):
                return False
            matches = [
                diagnostic
                for diagnostic in diagnostics
                if isinstance(diagnostic, dict)
                and diagnostic.get("code") == expected["code"]
                and diagnostic.get("rule_id") == expected["rule_id"]
            ]
            return len(matches) == 1 and _projection_matches(
                expected, matches[0], feature_ids
            )

        for key, value in expected.items():
            if key.endswith("_contains"):
                field = key.removesuffix("_contains")
                if field not in actual or not _contains_matches(
                    value, actual[field], feature_ids
                ):
                    return False
                continue
            if (
                key in feature_ids
                and actual.get("protocol") == "hypodoc.ir/v1"
            ):
                semantic_nodes = actual.get("semantic_nodes")
                if not isinstance(semantic_nodes, dict):
                    return False
                matches = [
                    node
                    for node in semantic_nodes.values()
                    if isinstance(node, dict) and node.get("feature_id") == key
                ]
                if len(matches) != 1 or not _projection_matches(
                    value, matches[0], feature_ids
                ):
                    return False
                continue
            if key not in actual or not _projection_matches(
                value, actual[key], feature_ids
            ):
                return False
        return True
    if isinstance(expected, list):
        return (
            isinstance(actual, list)
            and len(expected) == len(actual)
            and all(
                _projection_matches(expected_item, actual_item, feature_ids)
                for expected_item, actual_item in zip(expected, actual, strict=True)
            )
        )
    return type(expected) is type(actual) and expected == actual


def _coverage_error(category: str, public_id: str, detail: str) -> None:
    raise ConformanceContractError(
        f"coverage {category} {public_id!r}: {detail}"
    )


def _nested_rule_ids(value: Any) -> set[str]:
    found: set[str] = set()
    if isinstance(value, dict):
        for key, item in value.items():
            if key == "rule_id" and isinstance(item, str):
                found.add(item)
            else:
                found.update(_nested_rule_ids(item))
    elif isinstance(value, list):
        for item in value:
            found.update(_nested_rule_ids(item))
    return found


def _registry_diagnostics(rule: dict[str, Any]) -> set[str]:
    return {
        value
        for key, value in rule.items()
        if (key == "code" or key.endswith("_code")) and isinstance(value, str)
    }


def _resolved_artifacts(
    manifest_root: Path,
    category: str,
    roots: list[str],
    declared: dict[str, list[str]],
) -> dict[str, Path]:
    root_paths: list[Path] = []
    for root in roots:
        if (
            Path(root).is_absolute()
            or PureWindowsPath(root).is_absolute()
            or "\\" in root
            or posixpath.normpath(root) != root
        ):
            _coverage_error("artifact-root", root, "root must be canonical and relative")
        path = (manifest_root / root).resolve()
        if not path.is_dir():
            _coverage_error("artifact-root", root, "root directory is absent")
        if any(
            path == previous or path in previous.parents or previous in path.parents
            for previous in root_paths
        ):
            _coverage_error("artifact-root", root, "root aliases or overlaps another root")
        root_paths.append(path)

    resolved: dict[str, Path] = {}
    resolved_aliases: dict[Path, str] = {}
    for relative in sorted(declared):
        if (
            Path(relative).is_absolute()
            or PureWindowsPath(relative).is_absolute()
            or "\\" in relative
            or posixpath.normpath(relative) != relative
        ):
            _coverage_error("artifact", relative, "path must be canonical and relative")
        candidate = (manifest_root / relative).resolve()
        matching_roots = [root for root in root_paths if root in candidate.parents]
        if not matching_roots:
            _coverage_error(
                "artifact", relative, f"path is outside declared {category} roots"
            )
        if len(matching_roots) != 1:
            _coverage_error("artifact", relative, f"declared {category} root is ambiguous")
        if not candidate.is_file():
            _coverage_error("artifact", relative, f"declared {category} is absent")
        previous = resolved_aliases.get(candidate)
        if previous is not None:
            _coverage_error("artifact", relative, f"aliases declared path {previous}")
        resolved_aliases[candidate] = relative
        resolved[relative] = candidate

    return resolved


def _expected_diagnostics(
    case_id: str, case: dict[str, Any], manifest_root: Path
) -> tuple[tuple[str, str], ...]:
    if case["expected_exit_code"] not in {1, 2}:
        _coverage_error("case", case_id, "negative case exit class must be 1 or 2")
    reference = case.get("expected_result")
    if reference is None:
        _coverage_error("case", case_id, "negative case lacks expected diagnostic")
    expected = _expected_value(reference, manifest_root)
    matches: list[tuple[str, str]] = []

    def visit(value: Any) -> None:
        if isinstance(value, dict):
            code = value.get("code")
            rule_id = value.get("rule_id")
            if isinstance(code, str) and isinstance(rule_id, str):
                matches.append((code, rule_id))
            for item in value.values():
                visit(item)
        elif isinstance(value, list):
            for item in value:
                visit(item)

    visit(expected)
    if not matches:
        _coverage_error(
            "case", case_id, "expected result contains no diagnostic code/rule pair"
        )
    unique = tuple(sorted(set(matches)))
    if len(matches) != len(unique):
        duplicate = next(pair for pair in sorted(matches) if matches.count(pair) > 1)
        _coverage_error(
            "case",
            case_id,
            f"expected result duplicates diagnostic pair {duplicate[0]}/{duplicate[1]}",
        )
    return unique


def _physical_resources(manifest_root: Path) -> dict[str, list[str]]:
    relative_files = sorted(
        path.relative_to(manifest_root).as_posix()
        for path in manifest_root.rglob("*")
        if path.is_file() and path.name != "manifest.json"
    )
    goldens = [
        path
        for path in relative_files
        if path.startswith("expected/") or path.startswith("m1/expected/")
    ]
    fixtures = [path for path in relative_files if path not in set(goldens)]
    schema_root = manifest_root.parent / "schemas"
    schemas = (
        sorted(
            f"../schemas/{path.relative_to(schema_root).as_posix()}"
            for path in schema_root.rglob("*")
            if path.is_file()
        )
        if schema_root.is_dir()
        else []
    )
    return {"fixtures": fixtures, "goldens": goldens, "schemas": schemas}


def _exact_public_ids(
    category: str, actual: set[str], expected: set[str]
) -> None:
    missing = sorted(expected - actual)
    extra = sorted(actual - expected)
    if missing:
        _coverage_error(category, missing[0], "canonical authority item is missing")
    if extra:
        _coverage_error(category, extra[0], "item is not in canonical authority")


def _derived_handler_authority(registry: dict[str, Any]) -> dict[str, dict[str, Any]]:
    constraint_bindings: dict[str, set[str]] = {}
    for feature in registry["features"]:
        for constraint in feature["constraints"]:
            constraint_bindings.setdefault(constraint["kind"], set()).add(
                constraint["rule_id"]
            )
    additional = {
        "assessment_compatibility": {"compatibility.assessment.association"},
        "attribute_value": {"surface.attribute.value"},
        "document_compatibility": {
            "compatibility.metadata.profile",
            "compatibility.metadata.renderer",
        },
        "known_directive": {"surface.directive.known"},
        "node_compatibility": {
            "compatibility.figure.renderer",
            "compatibility.question.style",
        },
        "source_alignment": {"source.alignment.unique"},
        "source_index": {
            "source.container.supported",
            "source.fence.closed",
            "source.frontmatter.initial",
            "source.metadata.unique",
        },
        "table_compatibility_decoder": {"compatibility.table.yaml"},
    }
    records = {
        handler_id: {
            "id": handler_id,
            "category": "constraint",
            "rules": sorted(rule_ids),
        }
        for handler_id, rule_ids in {**constraint_bindings, **additional}.items()
    }
    records["conformance_manifest"] = {
        "id": "conformance_manifest",
        "category": "service",
        "rules": [],
    }
    records["capability_negotiation"] = {
        "id": "capability_negotiation",
        "category": "service",
        "rules": [],
    }
    return records


def _coverage_authority(registry: dict[str, Any]) -> tuple[
    dict[str, list[str]], dict[str, dict[str, Any]]
]:
    authority = registry["coverage"]
    resources = authority["resources"]
    combined: set[str] = set()
    for category in ("fixtures", "goldens", "schemas"):
        values = resources[category]
        if values != sorted(values) or len(values) != len(set(values)):
            _coverage_error("registry-resource", category, "paths are not sorted unique")
        overlap = combined & set(values)
        if overlap:
            _coverage_error(
                "registry-resource", sorted(overlap)[0], "resource categories overlap"
            )
        combined.update(values)

    records = authority["handlers"]
    ids = [record["id"] for record in records]
    if ids != sorted(ids):
        _coverage_error("registry-handler", "handlers", "IDs are not sorted")
    duplicates = sorted({item for item in ids if ids.count(item) > 1})
    if duplicates:
        _coverage_error("registry-handler", duplicates[0], "handler ID is duplicated")
    handlers = {record["id"]: record for record in records}
    expected_handlers = _derived_handler_authority(registry)
    _exact_public_ids("registry-handler", set(handlers), set(expected_handlers))
    for handler_id in sorted(handlers):
        if handlers[handler_id] != expected_handlers[handler_id]:
            _coverage_error(
                "registry-handler", handler_id, "category or rule binding has drifted"
            )
    return resources, handlers


def _validate_coverage(
    manifest: dict[str, Any], manifest_root: Path, registry: dict[str, Any]
) -> dict[str, tuple[tuple[str, str], ...]]:
    coverage = manifest["coverage"]
    features = coverage["features"]
    rules = coverage["rules"]
    handlers = coverage["handlers"]
    diagnostics = coverage["diagnostics"]
    case_ids = [case["id"] for case in manifest["cases"]]
    duplicates = sorted({case_id for case_id in case_ids if case_ids.count(case_id) > 1})
    if duplicates:
        _coverage_error("case", duplicates[0], "case ID is duplicated")
    cases = {case["id"]: case for case in manifest["cases"]}

    registry_features = {feature["id"]: feature for feature in registry["features"]}
    registry_rules = {rule["id"]: rule for rule in registry["rules"]}
    authority_resources, authority_handlers = _coverage_authority(registry)
    for category in ("fixtures", "goldens", "schemas"):
        declared_resources = coverage["resources"][category]
        if declared_resources != sorted(declared_resources):
            _coverage_error(
                "resource", category, "manifest resources are not sorted"
            )
        _exact_public_ids(
            f"resource-{category}",
            set(declared_resources),
            set(authority_resources[category]),
        )
        physical = _physical_resources(manifest_root)[category]
        _exact_public_ids(
            f"physical-{category}",
            set(physical),
            set(authority_resources[category]),
        )
        _exact_public_ids(
            f"artifact-{category}",
            set(coverage["artifacts"][category]),
            set(authority_resources[category]),
        )
    _exact_public_ids("handler", set(handlers), set(authority_handlers))
    for handler_id in sorted(handlers):
        if handlers[handler_id]["rules"] != authority_handlers[handler_id]["rules"]:
            _coverage_error(
                "handler", handler_id, "rule binding differs from canonical authority"
            )
    registry_diagnostics: dict[str, set[str]] = {}
    for rule_id, rule in registry_rules.items():
        for code in _registry_diagnostics(rule):
            registry_diagnostics.setdefault(code, set()).add(rule_id)
    negative_expectations: dict[str, tuple[tuple[str, str], ...]] = {}

    def expectations(case_id: str, case: dict[str, Any]) -> tuple[tuple[str, str], ...]:
        if case_id not in negative_expectations:
            pairs = _expected_diagnostics(case_id, case, manifest_root)
            for code, rule_id in pairs:
                if rule_id not in registry_rules:
                    _coverage_error(
                        "case", case_id, f"expected diagnostic rule {rule_id} is unknown"
                    )
                if code not in _registry_diagnostics(registry_rules[rule_id]):
                    _coverage_error(
                        "case",
                        case_id,
                        f"expected diagnostic pair {code}/{rule_id} is unowned",
                    )
            negative_expectations[case_id] = pairs
        return negative_expectations[case_id]

    for category, actual, expected in (
        ("feature", set(features), set(registry_features)),
        ("rule", set(rules), set(registry_rules)),
        ("diagnostic", set(diagnostics), set(registry_diagnostics)),
    ):
        missing = sorted(expected - actual)
        unknown = sorted(actual - expected)
        if missing:
            _coverage_error(category, missing[0], "canonical ID is missing")
        if unknown:
            _coverage_error(category, unknown[0], "ID is unknown")

    case_roles: dict[str, set[str]] = {case_id: set() for case_id in cases}
    for rule_id in sorted(rules):
        entry = rules[rule_id]
        expected_codes = _registry_diagnostics(registry_rules[rule_id])
        if set(entry["diagnostics"]) != expected_codes:
            _coverage_error(rule_id, "diagnostics", "does not match registry rule codes")
        for role in ("positive_cases", "negative_cases"):
            for case_id in entry[role]:
                case = cases.get(case_id)
                if case is None:
                    _coverage_error(rule_id, case_id, f"unknown {role} case")
                if role == "positive_cases" and case["expected_exit_code"] != 0:
                    _coverage_error(rule_id, case_id, f"incompatible {role} exit class")
                if role == "negative_cases":
                    pairs = expectations(case_id, case)
                    owned_pairs = [pair for pair in pairs if pair[1] == rule_id]
                    if not owned_pairs:
                        _coverage_error(
                            rule_id,
                            case_id,
                            "negative expected result lacks this rule owner",
                        )
                case_roles[case_id].add(role)
        for handler_id in entry["handlers"]:
            if handler_id not in handlers:
                _coverage_error(rule_id, handler_id, "unknown handler")
            if rule_id not in handlers[handler_id]["rules"]:
                _coverage_error(handler_id, rule_id, "missing reverse handler ownership")

    for handler_id in sorted(handlers):
        for rule_id in handlers[handler_id]["rules"]:
            if rule_id not in rules:
                _coverage_error(handler_id, rule_id, "unknown rule")
            if handler_id not in rules[rule_id]["handlers"]:
                _coverage_error(handler_id, rule_id, "missing forward rule ownership")

    for code in sorted(diagnostics):
        entry = diagnostics[code]
        if set(entry["rules"]) != registry_diagnostics[code]:
            _coverage_error(code, "rules", "does not match registry diagnostic ownership")
        for rule_id in entry["rules"]:
            if code not in rules[rule_id]["diagnostics"]:
                _coverage_error(code, rule_id, "missing forward diagnostic ownership")
        for case_id in entry["negative_cases"]:
            case = cases.get(case_id)
            if case is None:
                _coverage_error(code, case_id, "unknown negative case")
            if case["expected_exit_code"] not in {1, 2}:
                _coverage_error(code, case_id, "incompatible negative case exit class")
            pairs = expectations(case_id, case)
            owner_rules = [
                rule_id
                for rule_id in entry["rules"]
                if case_id in rules[rule_id]["negative_cases"]
            ]
            if not owner_rules:
                _coverage_error(code, case_id, "negative case has no owning rule")
            for rule_id in owner_rules:
                if (code, rule_id) not in pairs:
                    _coverage_error(
                        code,
                        case_id,
                        f"expected result lacks diagnostic owner pair {code}/{rule_id}",
                    )
            case_roles[case_id].add("negative_cases")

    for rule_id in sorted(rules):
        for case_id in rules[rule_id]["negative_cases"]:
            if not any(
                case_id in diagnostics[code]["negative_cases"]
                for code in rules[rule_id]["diagnostics"]
            ):
                _coverage_error(
                    rule_id, case_id, "negative case has no reverse diagnostic ownership"
                )

    for case_id, pairs in sorted(negative_expectations.items()):
        for code, rule_id in pairs:
            if (
                case_id not in rules[rule_id]["negative_cases"]
                or case_id not in diagnostics[code]["negative_cases"]
            ):
                _coverage_error(
                    "case",
                    case_id,
                    f"diagnostic pair {code}/{rule_id} lacks coverage ownership",
                )

    for feature_id in sorted(features):
        entry = features[feature_id]
        expected_rules = _nested_rule_ids(registry_features[feature_id])
        if set(entry["rules"]) != expected_rules:
            _coverage_error(feature_id, "rules", "does not match registry feature rules")
        expected_handlers = {
            handler_id
            for rule_id in entry["rules"]
            for handler_id in rules[rule_id]["handlers"]
        }
        if set(entry["handlers"]) != expected_handlers:
            _coverage_error(feature_id, "handlers", "does not match owned rule handlers")
        for role in ("positive_cases", "negative_cases"):
            owned = {
                case_id for rule_id in entry["rules"] for case_id in rules[rule_id][role]
            }
            for case_id in entry[role]:
                case = cases.get(case_id)
                if case is None:
                    _coverage_error(feature_id, case_id, f"unknown {role} case")
                if role == "positive_cases" and case["expected_exit_code"] != 0:
                    _coverage_error(feature_id, case_id, f"incompatible {role} exit class")
                if role == "negative_cases" and case["expected_exit_code"] not in {1, 2}:
                    _coverage_error(feature_id, case_id, f"incompatible {role} exit class")
                if case_id not in owned:
                    _coverage_error(feature_id, case_id, f"case has no owning feature rule")
                case_roles[case_id].add(role)

    for case_id in sorted(case_roles):
        roles = case_roles[case_id]
        if not roles:
            _coverage_error("case", case_id, "case is orphaned")
        if roles == {"positive_cases", "negative_cases"}:
            _coverage_error("case", case_id, "case has conflicting roles")

    valid_owners = {
        **{f"feature:{item}": None for item in features},
        **{f"rule:{item}": None for item in rules},
        **{f"diagnostic:{item}": None for item in diagnostics},
        **{f"handler:{item}": None for item in handlers},
    }
    observed_owners: set[str] = set()
    resolved_by_category: dict[str, dict[str, Path]] = {}
    for category in ("fixtures", "goldens", "schemas"):
        declared = coverage["artifacts"][category]
        for relative, owners in sorted(declared.items()):
            for owner in owners:
                if owner not in valid_owners:
                    _coverage_error("artifact-owner", owner, f"unknown owner for {relative}")
                observed_owners.add(owner)
        resolved_by_category[category] = _resolved_artifacts(
            manifest_root,
            category,
            coverage["artifact_roots"][category],
            declared,
        )
    non_handler_owners = {
        owner for owner in valid_owners if not owner.startswith("handler:")
    }
    orphaned = sorted(non_handler_owners - observed_owners)
    if orphaned:
        _coverage_error("artifact-owner", orphaned[0], "owner has no artifact")
    for handler_id in sorted(handlers):
        owner = f"handler:{handler_id}"
        if not handlers[handler_id]["rules"] and owner not in observed_owners:
            _coverage_error("handler", handler_id, "service handler has no artifact owner")

    fixture_paths = set(resolved_by_category["fixtures"].values())
    golden_paths = set(resolved_by_category["goldens"].values())
    for case_id, case in sorted(cases.items()):
        input_path = (manifest_root / case["input"]).resolve()
        if input_path not in fixture_paths:
            _coverage_error("case", case_id, "input is not a declared fixture artifact")
        expected_result = case.get("expected_result")
        if expected_result is not None:
            relative = unquote(urlsplit(expected_result).path)
            expected_path = (manifest_root / relative).resolve()
            if expected_path not in golden_paths:
                _coverage_error("case", case_id, "expected result is not a declared golden artifact")
    return negative_expectations


def run_manifest(
    path: str | Path, select: str | None = None
) -> tuple[dict[str, Any], int]:
    manifest_path = Path(path)
    try:
        manifest = json.loads(manifest_path.read_bytes().decode("utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ConformanceContractError(str(exc)) from exc
    try:
        validate_contract("manifest", manifest)
    except ValidationError as exc:
        location = "/".join(str(item) for item in exc.absolute_path) or "$"
        raise ConformanceContractError(
            f"manifest schema violation at {location}: {exc.message}"
        ) from exc
    except (SchemaError, OSError, UnicodeError) as exc:
        raise ConformanceContractError(str(exc)) from exc

    # Import from the package root so this runner cannot bypass the public API.
    from hypodoc import load_registry, validate_path

    try:
        registry = load_registry()
        runtime_digest = registry_digest(registry)
    except RegistryError as exc:
        raise ConformanceContractError(str(exc)) from exc
    declared_digest = manifest["registry_digest"]
    if declared_digest != runtime_digest:
        raise ConformanceContractError(
            f"manifest registry digest {declared_digest} does not match {runtime_digest}"
        )
    manifest_root = manifest_path.resolve().parent
    negative_expectations = _validate_coverage(manifest, manifest_root, registry)
    if select is not None and (not isinstance(select, str) or not select.strip()):
        raise ConformanceContractError("select must be a non-empty declared case tag")
    feature_ids = frozenset(feature["id"] for feature in registry["features"])

    case_results: list[dict[str, Any]] = []
    all_passed = True
    selected_cases = [
        case
        for case in manifest["cases"]
        if select is None or select in case.get("tags", [])
    ]
    for case in selected_cases:
        input_path = (manifest_root / case["input"]).resolve()
        if input_path != manifest_root and manifest_root not in input_path.parents:
            raise ConformanceContractError(
                f"case {case['id']!r} input escapes the manifest directory"
            )
        result = validate_path(input_path, mode=case["mode"])
        expected_exit = case["expected_exit_code"]
        passed = result.exit_code == expected_exit
        if expected_exit == 0:
            passed = passed and result.ir is not None
        else:
            passed = passed and result.ir is None
            for expected_code, expected_rule in negative_expectations[case["id"]]:
                matching_diagnostics = [
                    diagnostic
                    for diagnostic in result.diagnostics
                    if diagnostic.get("code") == expected_code
                    and diagnostic.get("rule_id") == expected_rule
                ]
                passed = passed and len(matching_diagnostics) == 1

        expected_result = case.get("expected_result")
        if expected_result is not None:
            expected = _expected_value(expected_result, manifest_root)
            passed = passed and _projection_matches(
                expected, result.to_dict(), feature_ids
            )
        all_passed = all_passed and passed
        case_results.append(
            {
                "id": case["id"],
                "passed": passed,
                "expected_exit_code": expected_exit,
                "actual_exit_code": result.exit_code,
                "result": result.to_dict(),
            }
        )

    report = {
        "protocol": "hypodoc.conformance/v1",
        "valid": all_passed,
        "exit_code": 0 if all_passed else 1,
        "registry_digest": runtime_digest,
        "cases": case_results,
    }
    # Exercise serialization here so non-JSON values fail as protocol errors at the CLI edge.
    canonical_json(report)
    return report, report["exit_code"]
