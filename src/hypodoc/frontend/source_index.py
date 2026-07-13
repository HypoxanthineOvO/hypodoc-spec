"""Bounded lexical index for governed HypoDoc source tokens.

This module intentionally does not parse ordinary Markdown. It recognizes only
the initial YAML fence and top-level keys, fenced Div openers/closers, fenced
CodeBlocks, and Pandoc Attr tokens.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import re
from typing import Literal


_FRONTMATTER_DELIMITERS = {"---", "..."}
_METADATA_KEY = re.compile(r"^(?P<key>[A-Za-z_][A-Za-z0-9_-]*)(?P<suffix>\s*:)")
_DIV_FENCE = re.compile(r"^(?P<fence>:{3,})(?P<rest>.*)$")
_CODE_FENCE = re.compile(r"^(?P<indent> {0,3})(?P<fence>`{3,}|~{3,})(?P<rest>.*)$")
_UNSUPPORTED_PREFIX = re.compile(
    r"^(?: {0,3}>\s*| {0,3}(?:[-+*]|[0-9]+[.)])\s+)(?P<fence>:{3,})(?P<rest>.*)$"
)
_ATTR = re.compile(
    r"(?P<id>#[^\s.#{}=]+)|"
    r"(?P<class>\.[^\s.#{}=]+)|"
    r"(?P<attribute>[A-Za-z_:][A-Za-z0-9_.:-]*\s*=\s*"
    r"(?:\"(?:\\.|[^\"])*\"|'(?:\\.|[^'])*'|[^\s}]+))"
)


@dataclass(frozen=True, slots=True)
class SourcePosition:
    byte_offset: int
    line: int
    column: int

    def to_dict(self) -> dict[str, int]:
        return {
            "byte_offset": self.byte_offset,
            "line": self.line,
            "column": self.column,
        }


@dataclass(frozen=True, slots=True)
class SourceRange:
    start: SourcePosition
    end: SourcePosition

    def to_dict(self) -> dict[str, dict[str, int]]:
        return {"start": self.start.to_dict(), "end": self.end.to_dict()}


@dataclass(frozen=True, slots=True)
class AttributeToken:
    name: str
    value: str
    source_range: SourceRange


@dataclass(frozen=True, slots=True)
class ClassToken:
    name: str
    source_range: SourceRange


@dataclass(frozen=True, slots=True)
class SourceToken:
    token_id: int
    kind: Literal["Div", "CodeBlock"]
    parent_id: int | None
    source_range: SourceRange
    identifier: str
    identifier_range: SourceRange | None
    classes: tuple[str, ...]
    class_tokens: tuple[ClassToken, ...]
    attributes: tuple[AttributeToken, ...]
    payload_digest: str | None = None

    @property
    def attr(self) -> tuple[str, tuple[str, ...], tuple[tuple[str, str], ...]]:
        return (
            self.identifier,
            self.classes,
            tuple((item.name, item.value) for item in self.attributes),
        )


@dataclass(frozen=True, slots=True)
class MetadataToken:
    key: str
    source_range: SourceRange


@dataclass(frozen=True, slots=True)
class SourceIndex:
    source: str
    tokens: tuple[SourceToken, ...]
    metadata: tuple[MetadataToken, ...]


class SourceIndexError(RuntimeError):
    def __init__(
        self,
        code: str,
        actual: object,
        expected: object,
        source_range: SourceRange | None,
        rule_id: str,
    ) -> None:
        super().__init__(f"{code}: expected {expected!r}, got {actual!r}")
        self.code = code
        self.actual = actual
        self.expected = expected
        self.source_range = source_range
        self.rule_id = rule_id


@dataclass(frozen=True, slots=True)
class _Line:
    number: int
    content: str
    char_start: int
    byte_start: int
    bom_width: int

    @property
    def logical(self) -> str:
        return self.content[self.bom_width :]

    def source_range(self, start: int, end: int) -> SourceRange:
        raw_start = start + self.bom_width
        raw_end = end + self.bom_width
        start_position = SourcePosition(
            byte_offset=self.byte_start
            + len(self.content[:raw_start].encode("utf-8")),
            line=self.number,
            column=start + 1,
        )
        end_position = SourcePosition(
            byte_offset=self.byte_start + len(self.content[:raw_end].encode("utf-8")),
            line=self.number,
            column=end + 1,
        )
        return SourceRange(start_position, end_position)


@dataclass(slots=True)
class _OpenDiv:
    token: SourceToken
    fence_length: int


@dataclass(slots=True)
class _OpenCode:
    token_id: int
    parent_id: int | None
    source_range: SourceRange
    fence_character: str
    fence_length: int
    indentation: int
    identifier: str
    identifier_range: SourceRange | None
    classes: tuple[str, ...]
    class_tokens: tuple[ClassToken, ...]
    attributes: tuple[AttributeToken, ...]
    payload_lines: list[str]


def _lines(source: str) -> list[_Line]:
    result: list[_Line] = []
    char_offset = 0
    byte_offset = 0
    line_number = 1
    while char_offset < len(source):
        newline = source.find("\n", char_offset)
        if newline == -1:
            raw = source[char_offset:]
            next_char = len(source)
        else:
            raw = source[char_offset:newline]
            if raw.endswith("\r"):
                raw = raw[:-1]
            next_char = newline + 1
        bom_width = 1 if line_number == 1 and raw.startswith("\ufeff") else 0
        result.append(
            _Line(line_number, raw, char_offset, byte_offset, bom_width)
        )
        consumed = source[char_offset:next_char]
        byte_offset += len(consumed.encode("utf-8"))
        char_offset = next_char
        line_number += 1
    if not source:
        result.append(_Line(1, "", 0, 0, 0))
    return result


def range_at_line_column(source: str, line: int, column: int) -> SourceRange | None:
    records = _lines(source)
    if line < 1 or line > len(records):
        return None
    record = records[line - 1]
    logical_column = max(1, column)
    start = min(logical_column - 1, len(record.logical))
    end = min(start + 1, len(record.logical))
    return record.source_range(start, end)


def _unquote(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        quote = value[0]
        body = value[1:-1]
        return body.replace(f"\\{quote}", quote).replace("\\\\", "\\")
    return value


def _parse_attr(
    line: _Line, text: str, text_start: int, shorthand_class: bool = False
) -> tuple[
    str,
    SourceRange | None,
    tuple[str, ...],
    tuple[ClassToken, ...],
    tuple[AttributeToken, ...],
]:
    stripped_left = len(text) - len(text.lstrip())
    body = text.strip()
    body_start = text_start + stripped_left
    if body.startswith("{") and body.endswith("}"):
        body = body[1:-1]
        body_start += 1
    elif shorthand_class and body:
        name = body.split()[0]
        start = body_start
        end = start + len(name)
        token = ClassToken(name.removeprefix("."), line.source_range(start, end))
        return "", None, (token.name,), (token,), ()

    identifier = ""
    identifier_range: SourceRange | None = None
    classes: list[str] = []
    class_tokens: list[ClassToken] = []
    attributes: list[AttributeToken] = []
    for match in _ATTR.finditer(body):
        start = body_start + match.start()
        end = body_start + match.end()
        if match.group("id") is not None:
            identifier = match.group("id")[1:]
            identifier_range = line.source_range(start, end)
        elif match.group("class") is not None:
            name = match.group("class")[1:]
            classes.append(name)
            class_tokens.append(ClassToken(name, line.source_range(start, end)))
        else:
            raw = match.group("attribute")
            name, raw_value = raw.split("=", 1)
            attributes.append(
                AttributeToken(
                    name=name.strip(),
                    value=_unquote(raw_value.strip()),
                    source_range=line.source_range(start, end),
                )
            )
    return (
        identifier,
        identifier_range,
        tuple(classes),
        tuple(class_tokens),
        tuple(attributes),
    )


def _frontmatter(
    records: list[_Line],
) -> tuple[int, tuple[MetadataToken, ...]]:
    if not records or records[0].logical.strip() != "---":
        return 0, ()
    closing = next(
        (
            index
            for index, line in enumerate(records[1:], start=1)
            if line.logical.strip() in _FRONTMATTER_DELIMITERS
        ),
        None,
    )
    if closing is None:
        opener = records[0]
        raise SourceIndexError(
            "SOURCE_INDEX_UNCLOSED_FENCE",
            "frontmatter",
            "closing --- or ...",
            opener.source_range(0, len(opener.logical)),
            "source.frontmatter.closed",
        )
    metadata: list[MetadataToken] = []
    seen: set[str] = set()
    for line in records[1:closing]:
        match = _METADATA_KEY.match(line.logical)
        if match is None:
            continue
        key = match.group("key")
        token = MetadataToken(key, line.source_range(match.start("key"), match.end("key")))
        if key in seen:
            raise SourceIndexError(
                "DUPLICATE_METADATA_KEY",
                key,
                "unique top-level metadata key",
                token.source_range,
                "source.metadata.unique",
            )
        seen.add(key)
        metadata.append(token)
    return closing + 1, tuple(metadata)


def build_source_index(source: str) -> SourceIndex:
    records = _lines(source)
    start_line, metadata = _frontmatter(records)
    tokens: list[SourceToken] = []
    div_stack: list[_OpenDiv] = []
    open_code: _OpenCode | None = None
    next_id = 1

    for line_index in range(start_line, len(records)):
        line = records[line_index]
        logical = line.logical

        if open_code is not None:
            stripped = logical.lstrip(" ")
            indentation = len(logical) - len(stripped)
            closing = re.match(
                rf"^{re.escape(open_code.fence_character)}"
                rf"{{{open_code.fence_length},}}\s*$",
                stripped,
            )
            if indentation <= 3 and closing is not None:
                payload = "\n".join(open_code.payload_lines)
                tokens.append(
                    SourceToken(
                        token_id=open_code.token_id,
                        kind="CodeBlock",
                        parent_id=open_code.parent_id,
                        source_range=open_code.source_range,
                        identifier=open_code.identifier,
                        identifier_range=open_code.identifier_range,
                        classes=open_code.classes,
                        class_tokens=open_code.class_tokens,
                        attributes=open_code.attributes,
                        payload_digest=hashlib.sha256(payload.encode("utf-8")).hexdigest(),
                    )
                )
                open_code = None
                continue
            payload_line = logical
            removable = min(open_code.indentation, len(payload_line) - len(payload_line.lstrip(" ")))
            open_code.payload_lines.append(payload_line[removable:])
            continue

        unsupported = _UNSUPPORTED_PREFIX.match(logical)
        if unsupported is not None:
            start = unsupported.start("fence")
            raise SourceIndexError(
                "SOURCE_INDEX_UNSUPPORTED_CONTAINER",
                logical.strip(),
                "document-level or semantic-Div direct child",
                line.source_range(start, len(logical)),
                "source.container.supported",
            )

        code_match = _CODE_FENCE.match(logical)
        if code_match is not None:
            fence = code_match.group("fence")
            info = code_match.group("rest")
            info_start = code_match.start("rest")
            parsed = _parse_attr(line, info, info_start, shorthand_class=True)
            open_code = _OpenCode(
                token_id=next_id,
                parent_id=div_stack[-1].token.token_id if div_stack else None,
                source_range=line.source_range(
                    code_match.start("fence"), len(logical)
                ),
                fence_character=fence[0],
                fence_length=len(fence),
                indentation=len(code_match.group("indent")),
                identifier=parsed[0],
                identifier_range=parsed[1],
                classes=parsed[2],
                class_tokens=parsed[3],
                attributes=parsed[4],
                payload_lines=[],
            )
            next_id += 1
            continue

        div_match = _DIV_FENCE.match(logical)
        if div_match is not None:
            fence = div_match.group("fence")
            rest = div_match.group("rest")
            if not rest.strip():
                if div_stack and len(fence) >= div_stack[-1].fence_length:
                    div_stack.pop()
                continue
            parsed = _parse_attr(
                line, rest, div_match.start("rest"), shorthand_class=True
            )
            token = SourceToken(
                token_id=next_id,
                kind="Div",
                parent_id=div_stack[-1].token.token_id if div_stack else None,
                source_range=line.source_range(0, len(logical)),
                identifier=parsed[0],
                identifier_range=parsed[1],
                classes=parsed[2],
                class_tokens=parsed[3],
                attributes=parsed[4],
            )
            tokens.append(token)
            div_stack.append(_OpenDiv(token, len(fence)))
            next_id += 1
            continue

        if (
            not div_stack
            and logical.strip() == "---"
            and line_index + 1 < len(records)
            and _METADATA_KEY.match(records[line_index + 1].logical) is not None
        ):
            closing = next(
                (
                    candidate
                    for candidate in range(line_index + 2, len(records))
                    if records[candidate].logical.strip() in _FRONTMATTER_DELIMITERS
                ),
                None,
            )
            if closing is not None:
                raise SourceIndexError(
                    "SOURCE_INDEX_UNSUPPORTED_CONTAINER",
                    "later metadata block",
                    "frontmatter only at document start",
                    line.source_range(0, len(logical)),
                    "source.frontmatter.initial",
                )

    if open_code is not None:
        raise SourceIndexError(
            "SOURCE_INDEX_UNCLOSED_FENCE",
            "CodeBlock",
            "matching closing code fence",
            open_code.source_range,
            "source.fence.closed",
        )
    if div_stack:
        opener = div_stack[-1]
        raise SourceIndexError(
            "SOURCE_INDEX_UNCLOSED_FENCE",
            "Div",
            "matching closing Div fence",
            opener.token.source_range,
            "source.fence.closed",
        )
    return SourceIndex(source, tuple(tokens), metadata)
