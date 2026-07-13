"""Typer adapter for the public validation and conformance APIs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer

from hypodoc import validate_path
from hypodoc.conformance import ConformanceContractError, run_manifest
from hypodoc.negotiation import NegotiationResult, negotiate_capabilities
from hypodoc.protocol import canonical_json, protocol_error
from hypodoc.protocol import atomic_write_json
from hypodoc.registry import RegistryError, check_registry_documents


app = typer.Typer(help="Validate HypoDoc Markdown contracts.", no_args_is_help=True)
registry_app = typer.Typer(help="Inspect the canonical feature registry.")
app.add_typer(registry_app, name="registry")


def _emit(value: dict, output_format: str) -> None:
    if output_format == "json":
        typer.echo(canonical_json(value))
        return
    valid = value.get("valid", False)
    typer.echo("valid" if valid else "invalid")
    for diagnostic in value.get("diagnostics", []):
        typer.echo(f"{diagnostic['code']}: {diagnostic['actual']}")


def _emit_negotiation(result: NegotiationResult, output_format: str) -> None:
    if output_format == "json":
        typer.echo(result.to_json())
    else:
        typer.echo("compatible" if result.compatible else f"incompatible: {result.code}")


@app.command("validate")
def validate_command(
    input_path: Annotated[Path, typer.Argument(help="HypoDoc Markdown input.")],
    mode: Annotated[
        str, typer.Option("--mode", help="canonical or compatibility")
    ] = "canonical",
    output_format: Annotated[
        str, typer.Option("--format", help="json or text")
    ] = "json",
    emit_ir: Annotated[
        Path | None, typer.Option("--emit-ir", help="Write canonical IR JSON.")
    ] = None,
) -> None:
    if output_format not in {"json", "text"}:
        result = protocol_error("CONTRACT_INVALID", output_format, ["json", "text"])
    else:
        result = validate_path(input_path, mode=mode)  # type: ignore[arg-type]
    if emit_ir is not None and result.ir is not None:
        emit_ir.write_text(f"{canonical_json(result.ir)}\n", encoding="utf-8")
    _emit(result.to_dict(), output_format if output_format in {"json", "text"} else "json")
    raise typer.Exit(code=result.exit_code)


@app.command("conformance")
def conformance_command(
    manifest: Annotated[Path, typer.Option("--manifest", help="Fixture manifest.")],
    select: Annotated[
        str | None,
        typer.Option("--select", help="Run only cases declaring this tag."),
    ] = None,
    output_format: Annotated[
        str, typer.Option("--format", help="json or text")
    ] = "json",
    report_path: Annotated[
        Path | None,
        typer.Option("--report", help="Atomically write the canonical JSON report."),
    ] = None,
) -> None:
    if output_format not in {"json", "text"}:
        result = protocol_error("CONTRACT_INVALID", output_format, ["json", "text"])
        if report_path is not None:
            try:
                atomic_write_json(report_path, result.to_dict())
            except OSError as write_exc:
                result = protocol_error(
                    "CONTRACT_INVALID", str(write_exc), "writable conformance report"
                )
        _emit(result.to_dict(), "json")
        raise typer.Exit(code=2)
    try:
        report, exit_code = run_manifest(manifest, select=select)
    except (
        ConformanceContractError,
        OSError,
        TypeError,
        UnicodeError,
        ValueError,
    ) as exc:
        result = protocol_error("CONTRACT_INVALID", str(exc), "valid conformance manifest")
        if report_path is not None:
            try:
                atomic_write_json(report_path, result.to_dict())
            except OSError as write_exc:
                result = protocol_error(
                    "CONTRACT_INVALID", str(write_exc), "writable conformance report"
                )
        _emit(result.to_dict(), "json")
        raise typer.Exit(code=2) from exc
    if report_path is not None:
        try:
            atomic_write_json(report_path, report)
        except OSError as exc:
            result = protocol_error(
                "CONTRACT_INVALID", str(exc), "writable conformance report"
            )
            _emit(result.to_dict(), "json")
            raise typer.Exit(code=2) from exc
    _emit(report, output_format)
    raise typer.Exit(code=exit_code)


@registry_app.command("check")
def registry_check_command(
    root: Annotated[
        Path, typer.Option("--root", help="Repository root containing candidate docs.")
    ] = Path("."),
    output_format: Annotated[
        str, typer.Option("--format", help="json or text")
    ] = "json",
) -> None:
    if output_format not in {"json", "text"}:
        result = protocol_error("CONTRACT_INVALID", output_format, ["json", "text"])
        _emit(result.to_dict(), "json")
        raise typer.Exit(code=2)
    try:
        report, exit_code = check_registry_documents(root)
    except (OSError, UnicodeError, RegistryError) as exc:
        result = protocol_error("CONTRACT_INVALID", str(exc), "valid feature registry")
        _emit(result.to_dict(), "json")
        raise typer.Exit(code=2) from exc
    _emit(report, output_format)
    raise typer.Exit(code=exit_code)


@app.command("negotiate")
def negotiate_command(
    input_ir: Annotated[Path, typer.Argument(help="Canonical HypoDoc IR JSON.")],
    manifest: Annotated[Path, typer.Option("--manifest", help="Renderer capability manifest.")],
    output_format: Annotated[str, typer.Option("--format", help="json or text")] = "json",
) -> None:
    if output_format not in {"json", "text"}:
        result = NegotiationResult(
            compatible=False,
            exit_code=2,
            stage="schema",
            code="CAPABILITY_SCHEMA_INVALID",
            renderer=None,
            actual=output_format,
            expected=["json", "text"],
        )
    else:
        try:
            ir = json.loads(input_ir.read_bytes().decode("utf-8"))
            capability = json.loads(manifest.read_bytes().decode("utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            result = NegotiationResult(
                compatible=False,
                exit_code=2,
                stage="schema",
                code="CAPABILITY_SCHEMA_INVALID",
                renderer=None,
                actual=str(exc),
                expected="readable JSON IR and capability manifest",
            )
        else:
            result = negotiate_capabilities(ir, capability)
    _emit_negotiation(result, output_format if output_format in {"json", "text"} else "json")
    raise typer.Exit(code=result.exit_code)


if __name__ == "__main__":
    app()
