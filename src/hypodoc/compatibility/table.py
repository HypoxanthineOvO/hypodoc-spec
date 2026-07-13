"""Narrow decoder for the evidenced legacy controlled-table YAML shape."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import json
import re
from typing import Any

from hypodoc.diagnostics import diagnostic
from hypodoc.frontend.align import AlignedSourceMap


_KEY_VALUE = re.compile(r"^(?P<key>[a-z][a-z0-9_-]*):(?P<value>.*)$")
_STABLE_IDENTIFIER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]*$")
_INTEGER = re.compile(r"^(?:0|[1-9][0-9]*)$")
_DECIMAL = re.compile(r"^(?:0|[1-9][0-9]*)(?:\.[0-9]+)?$")


@dataclass(frozen=True, slots=True)
class _ConfigFailure(ValueError):
    actual: Any
    expected: Any


def _blocks(blocks: list[dict[str, Any]], path: str = "/blocks"):
    for index, block in enumerate(blocks):
        block_path = f"{path}/{index}"
        yield block, block_path
        if block.get("t") == "Div":
            content = block.get("c")
            if (
                isinstance(content, list)
                and len(content) == 2
                and isinstance(content[1], list)
            ):
                yield from _blocks(content[1], f"{block_path}/c/1")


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


def _plain_scalar(raw: str) -> str:
    untrimmed = raw.lstrip()
    value = raw.strip()
    if not value:
        raise _ConfigFailure(raw, "non-empty scalar")
    if value.startswith('"'):
        try:
            decoded = json.loads(value)
        except json.JSONDecodeError as exc:
            raise _ConfigFailure(raw, "valid quoted string") from exc
        if not isinstance(decoded, str) or not decoded:
            raise _ConfigFailure(raw, "non-empty quoted string")
        return decoded
    if value.startswith("'"):
        if len(value) < 2 or not value.endswith("'"):
            raise _ConfigFailure(raw, "valid quoted string")
        decoded = value[1:-1].replace("''", "'")
        if not decoded:
            raise _ConfigFailure(raw, "non-empty quoted string")
        return decoded
    if (
        (
            untrimmed[0] in "-?:"
            and (len(untrimmed) == 1 or untrimmed[1] in " \t")
        )
        or value[0] in "#[]{}&*!|>@`,%"
        or value.startswith(("- ", "? ", ": "))
        or " #" in value
        or "\t" in value
    ):
        raise _ConfigFailure(raw, "plain or quoted scalar without YAML extensions")
    return value


def _pair(line: str, indentation: int) -> tuple[str, str]:
    prefix = " " * indentation
    if not line.startswith(prefix) or line.startswith(prefix + " "):
        raise _ConfigFailure(line, f"exactly {indentation} spaces of indentation")
    match = _KEY_VALUE.fullmatch(line[indentation:])
    if match is None:
        raise _ConfigFailure(line, "key: value")
    return match.group("key"), _plain_scalar(match.group("value"))


def _parse_columns(
    lines: list[str],
    start: int,
    field_contract: dict[str, Any],
) -> tuple[list[dict[str, str]], int]:
    columns: list[dict[str, str]] = []
    index = start
    item_fields = field_contract["fields"]
    while index < len(lines):
        line = lines[index]
        if not line.strip():
            index += 1
            continue
        if not line.startswith("  "):
            break
        if not line.startswith("  - "):
            raise _ConfigFailure(line, "two-space-indented column list item")
        first = line[4:]
        key, value = _pair(first, 0)
        column: dict[str, str] = {}
        if key not in item_fields:
            raise _ConfigFailure(
                {"column_key": key}, {"column_keys": sorted(item_fields)}
            )
        column[key] = _validated(value, item_fields[key])
        index += 1
        while index < len(lines):
            continuation = lines[index]
            if not continuation.strip():
                index += 1
                continue
            if continuation.startswith("  - ") or not continuation.startswith("  "):
                break
            key, value = _pair(continuation, 4)
            if key not in item_fields:
                raise _ConfigFailure(
                    {"column_key": key}, {"column_keys": sorted(item_fields)}
                )
            if key in column:
                raise _ConfigFailure({"duplicate_column_key": key}, "unique column keys")
            column[key] = _validated(value, item_fields[key])
            index += 1
        columns.append(column)
    if not columns:
        raise _ConfigFailure("columns", "one or more column items")
    return columns, index


def _parse_config(text: str, fields: dict[str, Any]) -> dict[str, Any]:
    if "\x00" in text or "\t" in text:
        raise _ConfigFailure("control character or tab", "bounded legacy table YAML")
    lines = text.splitlines()
    values: dict[str, Any] = {}
    index = 0
    while index < len(lines):
        line = lines[index]
        if not line.strip():
            index += 1
            continue
        key, value = _pair(line, 0) if not line.endswith(":") else (line[:-1], "")
        if key not in fields:
            raise _ConfigFailure({"key": key}, {"keys": sorted(fields)})
        if key in values:
            raise _ConfigFailure({"duplicate_key": key}, "unique configuration keys")
        contract = fields[key]
        if contract["type"] == "columns":
            if value:
                raise _ConfigFailure({key: value}, "an indented column list")
            columns, index = _parse_columns(lines, index + 1, contract)
            values[key] = columns
            continue
        if not value:
            raise _ConfigFailure({key: value}, "key: value")
        values[key] = _validated(value, contract)
        index += 1
    if not values:
        raise _ConfigFailure("empty configuration", "one or more registered table keys")
    return values


def _validated(value: str, contract: dict[str, Any]) -> str:
    value_type = contract["type"]
    if value_type == "string":
        return value
    if value_type == "stable_identifier":
        if _STABLE_IDENTIFIER.fullmatch(value):
            return value
        raise _ConfigFailure(value, "stable identifier")
    if value_type == "boolean":
        if value in {"true", "false"}:
            return value
        raise _ConfigFailure(value, ["false", "true"])
    if value_type == "enum":
        accepted = contract["values"]
        if value in accepted:
            return value
        raise _ConfigFailure(value, accepted)
    if value_type in {"positive_decimal", "positive_integer"}:
        pattern = _DECIMAL if value_type == "positive_decimal" else _INTEGER
        if pattern.fullmatch(value):
            try:
                if Decimal(value) > 0:
                    return value
            except InvalidOperation:
                pass
        raise _ConfigFailure(value, value_type)
    if value_type == "table_kind":
        accepted = contract["semantic_values"] + contract["renderer_values"]
        if value in accepted:
            return value
        raise _ConfigFailure(value, accepted)
    raise _ConfigFailure(value_type, "registered narrow table field type")


def _leading_yaml(children: list[dict[str, Any]], language: str) -> dict[str, Any] | None:
    if not children or children[0].get("t") != "CodeBlock":
        return None
    content = children[0].get("c")
    if not isinstance(content, list) or len(content) != 2:
        return None
    attr = content[0]
    if not isinstance(attr, list) or len(attr) != 3:
        return None
    identifier, classes, pairs = attr
    if identifier or classes != [language] or pairs:
        return None
    return children[0]


def _configuration_diagnostic(
    failure: _ConfigFailure,
    contract: dict[str, Any],
    rules: dict[str, dict[str, Any]],
    source_range: Any,
) -> dict[str, Any]:
    rule = rules[contract["rule_id"]]
    return diagnostic(
        rule["code"],
        rule["id"],
        failure.actual,
        failure.expected,
        "remove",
        "",
        source_range,
    )


def decode_leading_yaml_table(
    document: dict[str, Any],
    canonical_class: str,
    contract: dict[str, Any],
    rules: dict[str, dict[str, Any]],
    source_map: AlignedSourceMap | None,
    source_paths: dict[int, str],
    extensions: dict[str, dict[str, dict[str, str]]],
) -> list[dict[str, Any]]:
    """Decode only a first, unadorned ``yaml`` CodeBlock in a table Div."""

    diagnostics: list[dict[str, Any]] = []
    blocks = document.get("blocks")
    if not isinstance(blocks, list):
        return diagnostics

    for block, ast_path in list(_blocks(blocks)):
        if _directive(block) != canonical_class:
            continue
        attr, children = block["c"]
        code = _leading_yaml(children, contract["language"])
        if code is None:
            continue
        code_path = f"{ast_path}/c/1/0"
        original_code_path = source_paths.get(id(code), code_path)
        source_node = source_map.node(original_code_path) if source_map else None
        source_range = source_node.source_range if source_node else None

        # Once the exact legacy marker is recognized, consume it even on error
        # so malformed configuration produces one focused diagnostic.
        del children[0]
        try:
            values = _parse_config(str(code["c"][1]), contract["fields"])
            identifier, classes, pairs = attr
            if identifier or pairs or classes != [canonical_class]:
                raise _ConfigFailure(
                    {"identifier": identifier, "attributes": pairs, "classes": classes},
                    "legacy table configuration on an otherwise bare .table Div",
                )

            canonical_pairs: dict[str, str] = {}
            renderer_hints: dict[str, str] = {}
            for name, value in values.items():
                field = contract["fields"][name]
                target = field["target"]
                if field["type"] == "table_kind":
                    if value in field["semantic_values"]:
                        if value != field["default"]:
                            canonical_pairs[field["attribute"]] = value
                    else:
                        renderer_hints[field["sidecar_key"]] = value
                    continue
                if target == "identifier":
                    identifier = value
                elif target == "attribute":
                    canonical_pairs[field["attribute"]] = value
                elif field["type"] == "columns":
                    for column_index, column in enumerate(value):
                        for column_key in field["fields"]:
                            if column_key in column:
                                renderer_hints[
                                    f"columns.{column_index}.{column_key}"
                                ] = column[column_key]
                else:
                    renderer_hints[field["sidecar_key"]] = value

            attr[0] = identifier
            attr[2] = [
                [name, canonical_pairs[name]]
                for name in contract["canonical_attribute_order"]
                if name in canonical_pairs
            ]
            node_id = f"{canonical_class}@{ast_path}"
            extensions.setdefault(node_id, {}).setdefault(
                contract["provenance_namespace"], {}
            )["decoder"] = contract["id"]
            if renderer_hints:
                hint_sidecar = extensions.setdefault(node_id, {}).setdefault(
                    contract["renderer_namespace"], {}
                )
                for key in sorted(renderer_hints):
                    hint_sidecar[key] = renderer_hints[key]
        except _ConfigFailure as failure:
            diagnostics.append(
                _configuration_diagnostic(failure, contract, rules, source_range)
            )

    return diagnostics


__all__ = ["decode_leading_yaml_table"]
