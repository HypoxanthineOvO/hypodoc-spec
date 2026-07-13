"""Strict alignment between bounded source tokens and Pandoc JSON blocks."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
from typing import Any, Literal

from hypodoc.frontend.source_index import (
    MetadataToken,
    SourceIndex,
    SourceRange,
    SourceToken,
)


@dataclass(frozen=True, slots=True)
class _AstToken:
    kind: Literal["Div", "CodeBlock"]
    path: str
    parent_path: str | None
    attr: tuple[str, tuple[str, ...], tuple[tuple[str, str], ...]]
    payload_digest: str | None


@dataclass(frozen=True, slots=True)
class AlignedSourceMap:
    nodes: dict[str, SourceToken]
    metadata: dict[str, MetadataToken]

    def node(self, ast_path: str) -> SourceToken | None:
        return self.nodes.get(ast_path)

    def attribute_range(
        self, ast_path: str, name: str, value: str | None = None
    ) -> SourceRange | None:
        node = self.nodes.get(ast_path)
        if node is None:
            return None
        matches = [
            item
            for item in node.attributes
            if item.name == name and (value is None or item.value == value)
        ]
        if len(matches) != 1:
            return None
        return matches[0].source_range

    def class_range(self, ast_path: str, name: str) -> SourceRange | None:
        node = self.nodes.get(ast_path)
        if node is None:
            return None
        matches = [item for item in node.class_tokens if item.name == name]
        return matches[0].source_range if len(matches) == 1 else None

    def metadata_range(self, key: str) -> SourceRange | None:
        token = self.metadata.get(key)
        return token.source_range if token is not None else None


class SourceAlignmentError(RuntimeError):
    def __init__(
        self,
        actual: object,
        expected: object,
        source_range: SourceRange | None = None,
        *,
        code: str = "SOURCE_INDEX_ALIGNMENT_FAILED",
        rule_id: str = "source.alignment.unique",
    ) -> None:
        super().__init__(f"{code}: expected {expected!r}, got {actual!r}")
        self.code = code
        self.actual = actual
        self.expected = expected
        self.source_range = source_range
        self.rule_id = rule_id


def _attr(value: Any) -> tuple[str, tuple[str, ...], tuple[tuple[str, str], ...]]:
    if not isinstance(value, list) or len(value) != 3:
        raise SourceAlignmentError(value, "Pandoc Attr triple")
    identifier, classes, attributes = value
    if not isinstance(identifier, str) or not isinstance(classes, list) or not isinstance(attributes, list):
        raise SourceAlignmentError(value, "Pandoc Attr triple")
    return (
        identifier,
        tuple(str(item) for item in classes),
        tuple((str(item[0]), str(item[1])) for item in attributes),
    )


def _ast_tokens(document: dict[str, Any]) -> list[_AstToken]:
    result: list[_AstToken] = []

    def visit(value: Any, path: str, parent_path: str | None, allowed: bool) -> None:
        if isinstance(value, dict):
            block_type = value.get("t")
            content = value.get("c")
            if block_type == "Div":
                if not allowed:
                    raise SourceAlignmentError(
                        path,
                        "semantic Div at document level or direct semantic-Div child",
                        code="SOURCE_INDEX_UNSUPPORTED_CONTAINER",
                        rule_id="source.container.supported",
                    )
                if not isinstance(content, list) or len(content) != 2:
                    raise SourceAlignmentError(content, "Pandoc Div content")
                result.append(_AstToken("Div", path, parent_path, _attr(content[0]), None))
                visit(content[1], f"{path}/c/1", path, True)
                return
            if block_type == "CodeBlock":
                if allowed:
                    if not isinstance(content, list) or len(content) != 2:
                        raise SourceAlignmentError(content, "Pandoc CodeBlock content")
                    text = str(content[1])
                    result.append(
                        _AstToken(
                            "CodeBlock",
                            path,
                            parent_path,
                            _attr(content[0]),
                            hashlib.sha256(text.encode("utf-8")).hexdigest(),
                        )
                    )
                return
            for key, child in value.items():
                visit(child, f"{path}/{key}", parent_path, False)
            return
        if isinstance(value, list):
            for index, child in enumerate(value):
                visit(child, f"{path}/{index}", parent_path, allowed)

    visit(document.get("blocks", []), "/blocks", None, True)
    return result


def _signature(token: SourceToken | _AstToken) -> tuple[object, ...]:
    if isinstance(token, SourceToken):
        return (token.kind, token.attr, token.payload_digest)
    return (token.kind, token.attr, token.payload_digest)


def align_source_index(
    source_index: SourceIndex,
    document: dict[str, Any],
    authoring_identifier_classes: frozenset[str] = frozenset(),
    semantic_children_classes: frozenset[str] = frozenset(),
) -> AlignedSourceMap:
    ast_tokens = _ast_tokens(document)
    source_by_parent: dict[int | None, list[SourceToken]] = {}
    for token in source_index.tokens:
        source_by_parent.setdefault(token.parent_id, []).append(token)
    for tokens in source_by_parent.values():
        tokens.sort(key=lambda item: item.source_range.start.byte_offset)
    source_by_id = {token.token_id: token for token in source_index.tokens}

    duplicate_ids: dict[str, list[SourceToken]] = {}
    for token in source_index.tokens:
        if token.identifier:
            duplicate_ids.setdefault(token.identifier, []).append(token)
    for identifier, tokens in duplicate_ids.items():
        if len(tokens) <= 1:
            continue
        if all(
            token.kind == "Div"
            and token.classes
            and token.classes[0] in authoring_identifier_classes
            for token in tokens
        ):
            continue
        raise SourceAlignmentError(
            {"identifier": identifier, "count": len(tokens)},
            "globally unique explicit ID",
            tokens[1].identifier_range,
        )

    ast_by_parent: dict[str | None, list[_AstToken]] = {}
    for token in ast_tokens:
        ast_by_parent.setdefault(token.parent_path, []).append(token)

    aligned: dict[str, SourceToken] = {}

    def align_children(source_parent: int | None, ast_parent: str | None) -> None:
        source_children = source_by_parent.get(source_parent, [])
        ast_children = ast_by_parent.get(ast_parent, [])
        parent_token = source_by_id.get(source_parent)
        allows_ordinary_blocks = bool(
            parent_token is not None
            and parent_token.classes
            and parent_token.classes[0] in semantic_children_classes
        )
        assignments: list[list[tuple[SourceToken, _AstToken]]] = []

        def search(
            source_index: int,
            ast_index: int,
            pairs: list[tuple[SourceToken, _AstToken]],
        ) -> None:
            if len(assignments) > 1:
                return
            if source_index == len(source_children):
                if allows_ordinary_blocks or all(
                    item.kind == "CodeBlock" for item in ast_children[ast_index:]
                ):
                    assignments.append(list(pairs))
                return
            if ast_index == len(ast_children):
                return
            source_token = source_children[source_index]
            ast_token = ast_children[ast_index]
            if _signature(source_token) == _signature(ast_token):
                pairs.append((source_token, ast_token))
                search(source_index + 1, ast_index + 1, pairs)
                pairs.pop()
            if ast_token.kind == "CodeBlock" or allows_ordinary_blocks:
                search(source_index, ast_index + 1, pairs)

        search(0, 0, [])
        if len(assignments) != 1:
            source_range = source_children[0].source_range if source_children else None
            raise SourceAlignmentError(
                {
                    "solutions": len(assignments),
                    "source_count": len(source_children),
                    "ast_count": len(ast_children),
                    "parent": ast_parent,
                },
                "one unique parent/order/Attr/payload alignment",
                source_range,
            )
        for source_token, ast_token in assignments[0]:
            aligned[ast_token.path] = source_token
            if source_token.kind == "Div":
                align_children(source_token.token_id, ast_token.path)

    align_children(None, None)
    if len(aligned) != len(source_index.tokens):
        raise SourceAlignmentError(
            {"aligned": len(aligned)},
            {"source": len(source_index.tokens)},
        )
    return AlignedSourceMap(
        aligned,
        {token.key: token for token in source_index.metadata},
    )
