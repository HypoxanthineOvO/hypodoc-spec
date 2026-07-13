"""Explicit compatibility decoder dispatch.

Compatibility decoders are deliberately few and named by the executable
registry. Generic semantic handling never guesses from block payloads.
"""

from __future__ import annotations

from typing import Any, Callable

from hypodoc.compatibility.table import decode_leading_yaml_table
from hypodoc.frontend.align import AlignedSourceMap


Decoder = Callable[
    [
        dict[str, Any],
        str,
        dict[str, Any],
        dict[str, dict[str, Any]],
        AlignedSourceMap | None,
        dict[int, str],
        dict[str, dict[str, dict[str, str]]],
    ],
    list[dict[str, Any]],
]


_DECODERS: dict[str, Decoder] = {
    "table-leading-yaml/v1": decode_leading_yaml_table,
}


def decode_registered(
    document: dict[str, Any],
    registry: dict[str, Any],
    mode: str,
    source_map: AlignedSourceMap | None,
    source_paths: dict[int, str],
    extensions: dict[str, dict[str, dict[str, str]]],
) -> list[dict[str, Any]]:
    """Run only decoders explicitly selected by implemented features."""

    if mode != "compatibility":
        return []

    rules = {rule["id"]: rule for rule in registry["rules"]}
    diagnostics: list[dict[str, Any]] = []
    for feature in registry["features"]:
        decoder_contract = feature.get("compatibility", {}).get("decoder")
        if feature.get("status") != "implemented" or decoder_contract is None:
            continue
        decoder_id = decoder_contract["id"]
        try:
            decoder = _DECODERS[decoder_id]
        except KeyError as exc:
            raise ValueError(
                f"registry selects unavailable compatibility decoder {decoder_id!r}"
            ) from exc
        diagnostics.extend(
            decoder(
                document,
                feature["syntax"]["canonical_class"],
                decoder_contract,
                rules,
                source_map,
                source_paths,
                extensions,
            )
        )
    return diagnostics


__all__ = ["decode_registered"]
