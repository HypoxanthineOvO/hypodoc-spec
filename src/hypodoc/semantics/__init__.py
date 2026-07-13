"""Registry-driven generic semantic and compatibility resolution."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from hypodoc.compatibility import decode_registered
from hypodoc.diagnostics import diagnostic, sort_diagnostics
from hypodoc.frontend.align import AlignedSourceMap
from hypodoc.registry import directive_index


def _walk_blocks(blocks: list[dict[str, Any]], path: str = "/blocks"):
    for index, block in enumerate(blocks):
        block_path = f"{path}/{index}"
        yield block, block_path
        if block.get("t") == "Div":
            content = block.get("c")
            if isinstance(content, list) and len(content) == 2 and isinstance(content[1], list):
                yield from _walk_blocks(content[1], f"{block_path}/c/1")


def _directive(block: dict[str, Any]) -> str | None:
    if block.get("t") != "Div":
        return None
    content = block.get("c")
    if not isinstance(content, list) or len(content) != 2:
        return None
    attr = content[0]
    if not isinstance(attr, list) or len(attr) != 3:
        return None
    classes = attr[1]
    if not isinstance(classes, list) or not classes:
        return None
    return str(classes[0])


def _source_path(
    block: dict[str, Any], ast_path: str, source_paths: dict[int, str]
) -> str:
    return source_paths.get(id(block), ast_path)


def _semantic_parent_path(ast_path: str) -> str | None:
    marker = "/c/1/"
    return ast_path.rsplit(marker, 1)[0] if marker in ast_path else None


def _allocate_legacy_assessment_ids(
    blocks: list[dict[str, Any]], legacy_normalizations: dict[int, str]
) -> None:
    reserved_identifiers = {
        str(block["c"][0][0])
        for block, _ast_path in _walk_blocks(blocks)
        if block.get("t") == "Div"
        and isinstance(block.get("c"), list)
        and len(block["c"]) == 2
        and isinstance(block["c"][0], list)
        and len(block["c"][0]) == 3
        and block["c"][0][0]
    }
    assessments = [
        block
        for block, _ast_path in _walk_blocks(blocks)
        if _directive(block) == "qa"
    ]
    for ordinal, block in enumerate(assessments, start=1):
        if id(block) not in legacy_normalizations or block["c"][0][0]:
            continue
        candidate_ordinal = ordinal
        candidate = f"legacy-qa-{candidate_ordinal}"
        if candidate in reserved_identifiers:
            candidate_ordinal = 1
            while f"legacy-qa-{candidate_ordinal}" in reserved_identifiers:
                candidate_ordinal += 1
            candidate = f"legacy-qa-{candidate_ordinal}"
        block["c"][0][0] = candidate
        reserved_identifiers.add(candidate)


def _normalize_legacy_assessments(
    normalized: dict[str, Any],
    mode: str,
    source_map: AlignedSourceMap | None,
    source_paths: dict[int, str],
    rules: dict[str, dict[str, Any]],
    legacy_normalizations: dict[int, str],
) -> list[dict[str, Any]]:
    """Normalize only deterministic legacy open-assessment shapes.

    Existing grouped open items can omit the M4 identifier and ``kind`` only in
    compatibility mode. The older ungrouped question followed by answer-bearing
    siblings is wrapped only when there is exactly one possible question.
    """

    if mode != "compatibility":
        return []

    diagnostics: list[dict[str, Any]] = []
    blocks = normalized.get("blocks")
    if not isinstance(blocks, list):
        return diagnostics

    for block, _ast_path in list(_walk_blocks(blocks)):
        if _directive(block) != "qa":
            continue
        attr, children = block["c"]
        child_directives = [
            directive
            for child in children
            if (directive := _directive(child)) is not None
        ]
        if "choices" in child_directives:
            continue
        identifier, _classes, pairs = attr
        attributes = {str(key): str(value) for key, value in pairs}
        normalized_legacy = False
        if not identifier:
            normalized_legacy = True
        if "kind" not in attributes:
            attr[2].append(["kind", "open"])
            normalized_legacy = True
        if normalized_legacy:
            legacy_normalizations[id(block)] = "grouped-open"

    top_level = [(index, _directive(block)) for index, block in enumerate(blocks)]
    support = {"hint", "answer", "solution"}
    question_indexes = [index for index, name in top_level if name == "question"]
    support_indexes = [index for index, name in top_level if name in support]
    if not support_indexes:
        _allocate_legacy_assessment_ids(blocks, legacy_normalizations)
        return diagnostics

    if not question_indexes:
        _allocate_legacy_assessment_ids(blocks, legacy_normalizations)
        return diagnostics

    if len(question_indexes) > 1:
        rule = rules["compatibility.assessment.association"]
        problem_index = question_indexes[1]
        problem_block = blocks[problem_index]
        original_path = _source_path(
            problem_block, f"/blocks/{problem_index}", source_paths
        )
        source_node = source_map.node(original_path) if source_map else None
        diagnostics.append(
            diagnostic(
                rule["code"],
                rule["id"],
                {
                    "questions": len(question_indexes),
                    "ungrouped_answer_blocks": len(support_indexes),
                },
                "one unambiguous question followed by its hint/answer/solution",
                "none",
                None,
                source_node.source_range if source_node else None,
            )
        )
        _allocate_legacy_assessment_ids(blocks, legacy_normalizations)
        return diagnostics

    question_index = question_indexes[0]
    end = question_index + 1
    while end < len(blocks) and _directive(blocks[end]) in support:
        end += 1
    associated = list(range(question_index + 1, end))
    if support_indexes != associated:
        rule = rules["compatibility.assessment.association"]
        problem_index = next(
            (index for index in support_indexes if index not in associated),
            support_indexes[0],
        )
        problem_block = blocks[problem_index]
        original_path = _source_path(
            problem_block, f"/blocks/{problem_index}", source_paths
        )
        source_node = source_map.node(original_path) if source_map else None
        diagnostics.append(
            diagnostic(
                rule["code"],
                rule["id"],
                {"association": "non-contiguous legacy assessment"},
                "a contiguous unambiguous question/hint/answer/solution sequence",
                "none",
                None,
                source_node.source_range if source_node else None,
            )
        )
        _allocate_legacy_assessment_ids(blocks, legacy_normalizations)
        return diagnostics

    question = blocks[question_index]
    original_path = _source_path(
        question, f"/blocks/{question_index}", source_paths
    )
    wrapper = {
        "t": "Div",
        "c": [
            [
                "",
                ["qa"],
                [["kind", "open"]],
            ],
            blocks[question_index:end],
        ],
    }
    source_paths[id(wrapper)] = original_path
    legacy_normalizations[id(wrapper)] = "ungrouped-open"
    blocks[question_index:end] = [wrapper]
    _allocate_legacy_assessment_ids(blocks, legacy_normalizations)
    return diagnostics


def _meta_text(value: Any) -> str | None:
    if not isinstance(value, dict):
        return None
    kind = value.get("t")
    content = value.get("c")
    if kind == "MetaString" and isinstance(content, str):
        return content
    if kind == "MetaBool" and isinstance(content, bool):
        return "true" if content else "false"
    if kind == "MetaInlines" and isinstance(content, list):
        pieces: list[str] = []
        for inline in content:
            if not isinstance(inline, dict):
                return None
            inline_kind = inline.get("t")
            if inline_kind == "Str" and isinstance(inline.get("c"), str):
                pieces.append(inline["c"])
            elif inline_kind in {"Space", "SoftBreak", "LineBreak"}:
                pieces.append(" ")
            else:
                return None
        return "".join(pieces)
    return None


def _meta_string(value: str) -> dict[str, Any]:
    words = value.split(" ")
    inlines: list[dict[str, Any]] = []
    for index, word in enumerate(words):
        if index:
            inlines.append({"t": "Space"})
        inlines.append({"t": "Str", "c": word})
    return {"t": "MetaInlines", "c": inlines}


def _accepted(contract: dict[str, Any], value: str) -> bool:
    return bool(contract.get("accept_any_string")) or value in contract.get(
        "accepted_values", []
    )


def _compatibility_diagnostic(
    contract: dict[str, Any],
    rules: dict[str, dict[str, Any]],
    mode: str,
    actual: dict[str, str],
    source_range: Any,
) -> dict[str, Any] | None:
    rule = rules[contract["rule_id"]]
    value = actual.get("value", list(actual.values())[-1])
    if mode == "canonical":
        replacement = ""
        if contract["kind"] == "alias":
            mapped = contract.get("value_map", {}).get(value, value)
            replacement = f"{contract['canonical_field']}: {mapped}"
        return diagnostic(
            rule["canonical_code"],
            contract["rule_id"],
            actual,
            {"canonical_action": contract["canonical_action"]},
            "replace" if replacement else "remove",
            replacement,
            source_range,
        )
    if not _accepted(contract, value):
        return diagnostic(
            rule["compatibility_code"],
            contract["rule_id"],
            actual,
            contract.get("accepted_values", ["string"]),
            "remove",
            "",
            source_range,
        )
    return None


def _resolve_document(
    normalized: dict[str, Any],
    registry: dict[str, Any],
    rules: dict[str, dict[str, Any]],
    mode: str,
    source_map: AlignedSourceMap | None,
    extensions: dict[str, dict[str, dict[str, str]]],
) -> tuple[str, set[str], list[dict[str, Any]]]:
    metadata = normalized["meta"]
    canonical = registry["document"]["metadata"]
    compatibility = registry["document"]["compatibility"]["metadata"]
    diagnostics: list[dict[str, Any]] = []
    used: set[str] = set()

    for key in sorted(list(metadata)):
        value = _meta_text(metadata[key])
        source_range = source_map.metadata_range(key) if source_map is not None else None
        if key in canonical:
            contract = canonical[key]
            if value is None:
                diagnostics.append(
                    diagnostic(
                        rules["surface.attribute.value"]["code"],
                        "surface.attribute.value",
                        {"metadata": key, "value": metadata[key]},
                        contract["type"],
                        "replace",
                        "",
                        source_range,
                    )
                )
            elif contract["type"] == "enum" and value not in contract["values"]:
                diagnostics.append(
                    diagnostic(
                        rules["surface.attribute.value"]["code"],
                        "surface.attribute.value",
                        {"metadata": key, "value": value},
                        contract["values"],
                        "replace",
                        contract.get("default", contract["values"][0]),
                        source_range,
                    )
                )
            continue
        legacy = compatibility.get(key)
        if legacy is None or value is None:
            diagnostics.append(
                diagnostic(
                    rules["surface.attribute.known"]["code"],
                    "surface.attribute.known",
                    {"metadata": key, "value": value},
                    sorted(canonical),
                    "remove",
                    "",
                    source_range,
                )
            )
            continue
        problem = _compatibility_diagnostic(
            legacy, rules, mode, {key: value}, source_range
        )
        if problem is not None:
            diagnostics.append(problem)
            continue
        namespace = legacy["namespace"]
        extensions.setdefault("document", {}).setdefault(namespace, {})[key] = value
        if legacy["kind"] == "renderer_hint":
            del metadata[key]
            continue
        canonical_field = legacy["canonical_field"]
        mapped = legacy.get("value_map", {}).get(value, value)
        if canonical_field in metadata:
            diagnostics.append(
                diagnostic(
                    rules["structure.cardinality.valid"]["code"],
                    "structure.cardinality.valid",
                    {"metadata": [canonical_field, key]},
                    "one profile declaration",
                    "remove",
                    "",
                    source_range,
                )
            )
            continue
        metadata[canonical_field] = _meta_string(mapped)
        del metadata[key]

    profile_contract = canonical["profile"]
    profile = _meta_text(metadata.get("profile")) if "profile" in metadata else None
    if profile is None:
        profile = profile_contract["default"]
    return profile, used, diagnostics


def _constraint(feature: dict[str, Any], kind: str) -> list[dict[str, Any]]:
    return [item for item in feature["constraints"] if item["kind"] == kind]


def resolve(
    document: dict[str, Any],
    registry: dict[str, Any],
    mode: str,
    source_map: AlignedSourceMap | None = None,
) -> tuple[
    dict[str, Any],
    dict[str, dict[str, Any]],
    dict[str, Any],
    list[dict[str, Any]],
    str,
    set[str],
]:
    memo: dict[int, Any] = {}
    normalized = deepcopy(document, memo)
    source_paths: dict[int, str] = {}
    for source_block, source_ast_path in _walk_blocks(document.get("blocks", [])):
        cloned = memo.get(id(source_block))
        if isinstance(cloned, dict):
            source_paths[id(cloned)] = source_ast_path
    known = directive_index(registry)
    rules = {rule["id"]: rule for rule in registry["rules"]}
    semantic_nodes: dict[str, dict[str, Any]] = {}
    diagnostics: list[dict[str, Any]] = []
    extensions: dict[str, dict[str, dict[str, str]]] = {}
    profile, document_features, document_diagnostics = _resolve_document(
        normalized, registry, rules, mode, source_map, extensions
    )
    diagnostics.extend(document_diagnostics)
    diagnostics.extend(
        decode_registered(
            normalized,
            registry,
            mode,
            source_map,
            source_paths,
            extensions,
        )
    )
    legacy_normalizations: dict[int, str] = {}
    legacy_diagnostics = _normalize_legacy_assessments(
        normalized,
        mode,
        source_map,
        source_paths,
        rules,
        legacy_normalizations,
    )
    diagnostics.extend(legacy_diagnostics)
    ambiguous_legacy_association = any(
        item["code"] == "AMBIGUOUS_LEGACY_ASSOCIATION"
        for item in legacy_diagnostics
    )
    blocks_by_path: dict[str, dict[str, Any]] = {}
    source_path_by_ast_path: dict[str, str] = {}
    source_path_by_node: dict[str, str] = {}

    for block, ast_path in _walk_blocks(normalized["blocks"]):
        source_path_by_ast_path[ast_path] = _source_path(
            block, ast_path, source_paths
        )
        if block.get("t") != "Div":
            continue
        blocks_by_path[ast_path] = block
        content = block.get("c", [])
        if not isinstance(content, list) or len(content) != 2:
            continue
        attr = content[0]
        if not isinstance(attr, list) or len(attr) != 3:
            continue
        identifier, classes, pairs = attr
        if not classes:
            continue
        directive = classes[0]
        original_path = _source_path(block, ast_path, source_paths)
        feature = known.get(directive)
        if feature is None:
            rule = rules["surface.directive.known"]
            diagnostics.append(
                diagnostic(
                    rule["code"], rule["id"], directive, sorted(known), "none", None,
                    source_map.class_range(original_path, directive) if source_map else None,
                )
            )
            continue

        attributes = {str(key): str(value) for key, value in pairs}
        canonical_attributes = feature["attributes"]
        compatibility = feature.get("compatibility", {}).get("attributes", {})
        node_id = f"{feature['id']}@{ast_path}"
        source_path_by_node[node_id] = original_path
        normalized_legacy = legacy_normalizations.get(id(block))
        if normalized_legacy is not None:
            normalization_contract = feature.get("compatibility", {}).get(
                "normalization", {}
            )
            if normalized_legacy in normalization_contract.get(
                "accepted_shapes", []
            ):
                namespace = normalization_contract["namespace"]
                extensions.setdefault(node_id, {}).setdefault(namespace, {})[
                    "normalization"
                ] = normalized_legacy
        attribute_rule = rules["surface.attribute.known"]
        allowed_classes = feature["syntax"]["additional_classes"]

        for extra_class in classes[1:]:
            if extra_class not in allowed_classes:
                diagnostics.append(
                    diagnostic(
                        attribute_rule["code"], attribute_rule["id"],
                        {"class": extra_class}, allowed_classes, "remove", "",
                        source_map.class_range(original_path, extra_class) if source_map else None,
                    )
                )
        if identifier and not feature["syntax"]["allow_identifier"]:
            source_node = source_map.node(original_path) if source_map else None
            diagnostics.append(
                diagnostic(
                    attribute_rule["code"], attribute_rule["id"],
                    {"identifier": identifier}, None, "remove", "",
                    source_node.identifier_range if source_node else None,
                )
            )
        for constraint in _constraint(feature, "required_identifier"):
            if not identifier:
                rule = rules[constraint["rule_id"]]
                source_node = source_map.node(original_path) if source_map else None
                diagnostics.append(
                    diagnostic(
                        rule["code"],
                        rule["id"],
                        {"feature": feature["id"], "identifier": None},
                        "explicit stable Pandoc identifier",
                        "replace",
                        constraint.get("replacement", f"#{feature['id']}-id"),
                        source_node.source_range if source_node else None,
                    )
                )

        for name in sorted(list(attributes)):
            value = attributes[name]
            source_range = source_map.attribute_range(original_path, name, value) if source_map else None
            if name in canonical_attributes:
                contract = canonical_attributes[name]
                if contract.get("type") == "enum" and value not in contract["values"]:
                    value_rule = rules["surface.attribute.value"]
                    diagnostics.append(
                        diagnostic(
                            value_rule["code"], value_rule["id"],
                            {"attribute": name, "value": value}, contract["values"],
                            "replace", contract.get("default", contract["values"][0]), source_range,
                        )
                    )
                continue
            legacy = compatibility.get(name)
            if legacy is None:
                diagnostics.append(
                    diagnostic(
                        attribute_rule["code"], attribute_rule["id"],
                        {"attribute": name, "value": value}, sorted(canonical_attributes),
                        "remove", "", source_range,
                    )
                )
                continue
            problem = _compatibility_diagnostic(
                legacy, rules, mode, {"attribute": name, "value": value}, source_range
            )
            if problem is not None:
                diagnostics.append(problem)
                continue
            namespace = legacy["namespace"]
            extensions.setdefault(node_id, {}).setdefault(namespace, {})[name] = value
            del attributes[name]
            attr[2] = [pair for pair in attr[2] if pair[0] != name]

        for constraint in _constraint(feature, "required_attributes"):
            for name in constraint["attributes"]:
                if name not in attributes:
                    rule = rules[constraint["rule_id"]]
                    source_node = source_map.node(original_path) if source_map else None
                    diagnostics.append(
                        diagnostic(
                            rule["code"], rule["id"], {"missing": name},
                            {"required": name}, "replace", f'{name}=""',
                            source_node.source_range if source_node else None,
                        )
                    )

        normalized_attributes: dict[str, Any] = {}
        for name, contract in canonical_attributes.items():
            if name in attributes:
                if contract.get("type") == "id_ref_list":
                    normalized_attributes[name] = attributes[name].split()
                else:
                    normalized_attributes[name] = attributes[name]
            elif "default" in contract:
                normalized_attributes[name] = contract["default"]
        semantic_node: dict[str, Any] = {
            "feature_id": feature["id"],
            "ast_path": ast_path,
            "attributes": dict(sorted(normalized_attributes.items())),
        }
        if identifier:
            semantic_node["source_id"] = identifier
        semantic_nodes[node_id] = semantic_node

    feature_by_id = {item["id"]: item for item in registry["features"]}
    node_by_path = {
        node["ast_path"]: (node_id, node) for node_id, node in semantic_nodes.items()
    }
    parent_by_node: dict[str, str | None] = {}
    for node_id, node in semantic_nodes.items():
        parent_path = _semantic_parent_path(node["ast_path"])
        parent_by_node[node_id] = (
            node_by_path[parent_path][0]
            if parent_path is not None and parent_path in node_by_path
            else None
        )

    def source_node(node_id: str):
        return (
            source_map.node(source_path_by_node[node_id])
            if source_map is not None
            else None
        )

    def block_source_node(ast_path: str):
        return (
            source_map.node(source_path_by_ast_path.get(ast_path, ast_path))
            if source_map is not None
            else None
        )

    def attribute_range(node_id: str, name: str, value: Any):
        if source_map is None:
            return None
        raw_value = " ".join(value) if isinstance(value, list) else str(value)
        return source_map.attribute_range(
            source_path_by_node[node_id], name, raw_value
        )

    def ancestor(node_id: str, feature_id: str) -> str | None:
        current: str | None = node_id
        while current is not None:
            if semantic_nodes[current]["feature_id"] == feature_id:
                return current
            current = parent_by_node[current]
        return None

    target_path_cache: dict[tuple[str, str], set[str]] = {}

    def target_path_features(target_feature: str, scope_feature: str) -> set[str]:
        """Return registry-declared features on a target-to-scope parent path."""

        key = (target_feature, scope_feature)
        if key in target_path_cache:
            return target_path_cache[key]

        paths: set[str] = set()

        def visit(current: str, path: tuple[str, ...]) -> None:
            if current == scope_feature:
                paths.update(path)
                return
            feature = feature_by_id.get(current)
            if feature is None:
                return
            for constraint in _constraint(feature, "parent"):
                for parent in constraint.get("allowed", []):
                    if parent == "document" or parent in path:
                        continue
                    visit(parent, (*path, parent))

        visit(target_feature, (target_feature,))
        target_path_cache[key] = paths
        return paths

    def misses_required_symbol_definition(
        node: dict[str, Any], feature: dict[str, Any]
    ) -> bool:
        required_attributes = {
            attribute
            for constraint in _constraint(feature, "required_attributes")
            for attribute in constraint.get("attributes", [])
        }
        identifier_required = bool(_constraint(feature, "required_identifier"))
        for definition in _constraint(feature, "symbol_definition"):
            field = definition.get("field")
            attribute = definition.get("attribute")
            if field is not None:
                required = field == "source_id" and identifier_required
                value = node.get(field)
            else:
                attribute_contract = feature.get("attributes", {}).get(attribute, {})
                required = bool(attribute_contract.get("required")) or (
                    attribute in required_attributes
                )
                value = node["attributes"].get(attribute)
            if required and (not isinstance(value, str) or not value):
                return True
        return False

    parent_invalid: set[str] = set()
    structurally_invalid: set[str] = set()

    for node_id, node in semantic_nodes.items():
        feature = feature_by_id[node["feature_id"]]
        block = blocks_by_path[node["ast_path"]]
        children = block["c"][1]
        child_features = [
            item["c"][0][1][0]
            for item in children
            if isinstance(item, dict)
            and item.get("t") == "Div"
            and item["c"][0][1]
        ]
        child_block_types = [
            str(item.get("t"))
            for item in children
            if isinstance(item, dict) and isinstance(item.get("t"), str)
        ]
        for constraint in _constraint(feature, "parent"):
            parent_id = parent_by_node[node_id]
            parent_feature = (
                semantic_nodes[parent_id]["feature_id"]
                if parent_id is not None
                else "document"
            )
            if (
                ambiguous_legacy_association
                and parent_feature == "document"
                and feature["id"] in {"answer", "solution"}
            ):
                continue
            if parent_feature not in constraint["allowed"]:
                rule = rules[constraint["rule_id"]]
                token = source_node(node_id)
                diagnostics.append(
                    diagnostic(
                        rule["code"],
                        rule["id"],
                        {"feature": feature["id"], "parent": parent_feature},
                        constraint["allowed"],
                        "none",
                        None,
                        token.source_range if token else None,
                    )
                )
                parent_invalid.add(node_id)

        for constraint in _constraint(feature, "content_model"):
            model = constraint["model"]
            invalid = model == "empty" and bool(children)
            if model == "semantic_children":
                invalid = len(child_features) != len(children) or any(
                    child not in constraint["allowed_children"]
                    for child in child_features
                )
            if model == "pandoc_blocks":
                allowed_blocks = constraint["allowed_blocks"]
                invalid = len(child_block_types) != len(children) or any(
                    block_type not in allowed_blocks
                    for block_type in child_block_types
                )
            if invalid:
                rule = rules[constraint["rule_id"]]
                token = source_node(node_id)
                invalid_child_index = next(
                    (
                        index
                        for index, item in enumerate(children)
                        if not isinstance(item, dict)
                        or not isinstance(item.get("t"), str)
                        or (
                            model == "pandoc_blocks"
                            and item["t"] not in constraint["allowed_blocks"]
                        )
                    ),
                    None,
                )
                child_token = (
                    block_source_node(
                        f"{node['ast_path']}/c/1/{invalid_child_index}"
                    )
                    if invalid_child_index is not None
                    else None
                )
                actual_children = (
                    child_block_types if model == "pandoc_blocks" else child_features
                )
                expected_children = (
                    constraint["allowed_blocks"]
                    if model == "pandoc_blocks"
                    else (
                        model
                        if model != "semantic_children"
                        else constraint["allowed_children"]
                    )
                )
                diagnostics.append(
                    diagnostic(
                        rule["code"],
                        rule["id"],
                        {"feature": feature["id"], "children": actual_children},
                        expected_children,
                        "remove" if child_token is not None else "none",
                        "" if child_token is not None else None,
                        (
                            child_token.source_range
                            if child_token is not None
                            else (token.source_range if token else None)
                        ),
                    )
                )
                structurally_invalid.add(node_id)

        cardinality_constraints = list(_constraint(feature, "child_cardinality"))
        for constraint in _constraint(feature, "conditional_child_cardinality"):
            discriminator = node["attributes"].get(constraint["attribute"])
            children_contract = constraint["cases"].get(discriminator)
            if children_contract is not None:
                cardinality_constraints.append(
                    {
                        "rule_id": constraint["rule_id"],
                        "children": children_contract,
                    }
                )
        for constraint in cardinality_constraints:
            for child, limits in constraint["children"].items():
                count = child_features.count(child)
                if count < limits.get("min", 0) or count > limits.get(
                    "max", 2**31
                ):
                    rule = rules[constraint["rule_id"]]
                    token = source_node(node_id)
                    diagnostics.append(
                        diagnostic(
                            rule["code"],
                            rule["id"],
                            {
                                "feature": feature["id"],
                                "child": child,
                                "count": count,
                            },
                            limits,
                            "none",
                            None,
                            token.source_range if token else None,
                        )
                    )
                    structurally_invalid.add(node_id)

        for constraint in _constraint(feature, "block_cardinality"):
            for block_type, limits in constraint["blocks"].items():
                count = child_block_types.count(block_type)
                if count < limits.get("min", 0) or count > limits.get(
                    "max", 2**31
                ):
                    rule = rules[constraint["rule_id"]]
                    token = source_node(node_id)
                    diagnostics.append(
                        diagnostic(
                            rule["code"],
                            rule["id"],
                            {
                                "feature": feature["id"],
                                "block": block_type,
                                "count": count,
                            },
                            limits,
                            "none",
                            None,
                            token.source_range if token else None,
                        )
                    )
                    structurally_invalid.add(node_id)

        for constraint in _constraint(
            feature, "ancestor_attribute_cardinality"
        ):
            ancestor_id = ancestor(node_id, constraint["ancestor_feature"])
            if ancestor_id is None or ancestor_id in structurally_invalid:
                continue
            discriminator = semantic_nodes[ancestor_id]["attributes"].get(
                constraint["ancestor_attribute"]
            )
            limits = constraint["cases"].get(discriminator)
            if limits is None:
                continue
            attribute_present = constraint["attribute"] in node["attributes"]
            value = node["attributes"].get(constraint["attribute"], [])
            count = len(value) if isinstance(value, list) else int(bool(value))
            if (
                limits.get("present") is False
                and attribute_present
            ) or count < limits.get("min", 0) or count > limits.get("max", 2**31):
                rule = rules[constraint["rule_id"]]
                token = source_node(node_id)
                diagnostics.append(
                    diagnostic(
                        rule["code"],
                        rule["id"],
                        {
                            "feature": feature["id"],
                            "attribute": constraint["attribute"],
                            "present": attribute_present,
                            "count": count,
                            "context": discriminator,
                        },
                        limits,
                        "none",
                        None,
                        attribute_range(
                            node_id, constraint["attribute"], value
                        )
                        or (token.source_range if token else None),
                    )
                )

    all_definitions: dict[str, list[tuple[str, dict[str, Any]]]] = {}
    reserved_symbols: set[str] = set()
    references: list[tuple[str, str, dict[str, Any]]] = []

    for node_id, node in semantic_nodes.items():
        feature = feature_by_id[node["feature_id"]]
        for constraint in _constraint(feature, "symbol_definition"):
            field = constraint.get("field")
            attribute = constraint.get("attribute")
            value = (
                node.get(field)
                if field is not None
                else node["attributes"].get(attribute)
            )
            if not isinstance(value, str) or not value:
                continue
            token = source_node(node_id)
            source_range = (
                token.identifier_range
                if field == "source_id" and token is not None
                else attribute_range(node_id, attribute, value)
            )
            if source_range is None and token is not None:
                source_range = token.source_range
            all_definitions.setdefault(value, []).append((node_id, node))
            if value in reserved_symbols:
                rule = rules[constraint["rule_id"]]
                suffix = 2
                replacement = f"{value}-{suffix}"
                while replacement in reserved_symbols:
                    suffix += 1
                    replacement = f"{value}-{suffix}"
                diagnostics.append(
                    diagnostic(
                        rule["code"],
                        rule["id"],
                        {"symbol": value, "node_id": node_id},
                        "unique symbol",
                        "replace",
                        replacement,
                        source_range,
                    )
                )
            else:
                reserved_symbols.add(value)

        for constraint in _constraint(feature, "symbol_reference"):
            attribute = constraint["attribute"]
            value = node["attributes"].get(attribute)
            values = value if isinstance(value, list) else [value]
            for target in values:
                if isinstance(target, str) and target:
                    references.append((target, node_id, constraint))

    invalid_reference_scope_cache: dict[tuple[str, str], set[str]] = {}

    def invalid_reference_scopes(
        scope_feature: str, target_feature: str
    ) -> set[str]:
        key = (scope_feature, target_feature)
        if key in invalid_reference_scope_cache:
            return invalid_reference_scope_cache[key]

        invalid_scopes: set[str] = set()
        target_contract = feature_by_id.get(target_feature)
        path_features = target_path_features(target_feature, scope_feature)
        if target_contract is None or not path_features:
            invalid_reference_scope_cache[key] = invalid_scopes
            return invalid_scopes

        for scope_id, scope_node in semantic_nodes.items():
            if scope_node["feature_id"] != scope_feature:
                continue
            if any(
                semantic_nodes[invalid_id]["feature_id"] in path_features
                and ancestor(invalid_id, scope_feature) == scope_id
                for invalid_id in structurally_invalid
            ):
                invalid_scopes.add(scope_id)
                continue
            if any(
                candidate["feature_id"] == target_feature
                and ancestor(candidate_id, scope_feature) == scope_id
                and misses_required_symbol_definition(candidate, target_contract)
                for candidate_id, candidate in semantic_nodes.items()
            ):
                invalid_scopes.add(scope_id)

        invalid_reference_scope_cache[key] = invalid_scopes
        return invalid_scopes

    for value, node_id, constraint in references:
        if node_id in parent_invalid:
            continue
        scope_feature = constraint.get("scope_ancestor")
        reference_scope = (
            ancestor(node_id, scope_feature) if scope_feature else None
        )
        targets = all_definitions.get(value, [])
        target_valid = any(
            (
                constraint.get("target_feature") is None
                or target[1]["feature_id"] == constraint["target_feature"]
            )
            and (
                not scope_feature
                or ancestor(target[0], scope_feature) == reference_scope
            )
            for target in targets
        )
        if target_valid:
            continue
        target_feature = constraint.get("target_feature")
        if (
            reference_scope is not None
            and scope_feature is not None
            and target_feature is not None
            and reference_scope
            in invalid_reference_scopes(scope_feature, target_feature)
        ):
            continue

        candidates = {
            symbol
            for symbol, definitions_for_symbol in all_definitions.items()
            if any(
                (
                    constraint.get("target_feature") is None
                    or candidate["feature_id"] == constraint["target_feature"]
                )
                and (
                    not scope_feature
                    or ancestor(candidate_id, scope_feature) == reference_scope
                )
                for candidate_id, candidate in definitions_for_symbol
            )
        }
        rule = rules[constraint["rule_id"]]
        node = semantic_nodes[node_id]
        original_value = node["attributes"].get(constraint["attribute"], value)
        source_range = attribute_range(
            node_id, constraint["attribute"], original_value
        )
        replacement = sorted(candidates)[0] if candidates else ""
        diagnostics.append(
            diagnostic(
                rule["code"],
                rule["id"],
                {"target": value, "node_id": node_id},
                sorted(candidates),
                "replace" if replacement else "remove",
                replacement,
                source_range,
            )
        )

    return (
        normalized,
        semantic_nodes,
        extensions,
        sort_diagnostics(diagnostics),
        profile,
        document_features,
    )
