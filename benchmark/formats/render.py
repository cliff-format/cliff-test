"""Render one canonical CLIFF document into any competing format.

Rendering always goes through cliff-python (or, for the plain dialects, through
benchmark.formats.plain, which is written against the same data model). A
format's fixture is therefore never hand-authored, and the bare and context
arms of two different formats always describe the same content.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..paths import ensure_cliff_format
from .arms import Arm, ensure_required_fields, project
from .plain import render_json_plain, render_yaml_plain
from .registry import get_format

if TYPE_CHECKING:  # pragma: no cover - typing only
    from cliff_format import CliffDocument


class FormatUnavailableError(RuntimeError):
    """Raised when a format needs an optional dependency that is missing."""


def _require(spec_requires: tuple[str, ...]) -> None:
    for requirement in spec_requires:
        if requirement == "yaml":
            try:
                import yaml  # noqa: F401
            except ModuleNotFoundError as exc:  # pragma: no cover - env specific
                raise FormatUnavailableError(
                    "PyYAML is required for the YAML formats (pip install PyYAML)"
                ) from exc


def render_document(document: CliffDocument, format_id: str, *, arm: Arm | str) -> str:
    """Serialize an already projected document into one format."""
    ensure_cliff_format()
    import cliff_format

    spec = get_format(format_id)
    _require(spec.requires)
    with_context = Arm(arm) is Arm.CONTEXT

    if spec.id == "cliff":
        # Historical experiments intentionally include invalid ICU payloads.
        # Measure the original draft, then score it with the strict validator.
        return cliff_format.serialize(
            ensure_required_fields(document), legacy_draft=document.spec_version != "1.2"
        )
    if spec.id.startswith("xliff"):
        return cliff_format.to_xliff(document, version=spec.xliff_version or "2.1")
    if spec.id == "po":
        return cliff_format.to_po(document)
    if spec.id == "fluent":
        return cliff_format.to_fluent(document, preserve_patterns=False)
    if spec.id == "json-cliff":
        return cliff_format.to_json(document) + "\n"
    if spec.id == "yaml-cliff":
        return cliff_format.to_yaml(document)
    if spec.id == "json-plain":
        return render_json_plain(document, with_context=with_context)
    if spec.id == "yaml-plain":
        return render_yaml_plain(document, with_context=with_context)
    if spec.id == "csv":
        return cliff_format.to_csv(document)
    if spec.id == "android":
        return cliff_format.to_android_strings(document)
    if spec.id == "ios":
        return cliff_format.to_ios_strings(document)
    raise KeyError(f"no renderer for format '{format_id}'")


def render(
    document: CliffDocument,
    format_id: str,
    *,
    arm: Arm | str,
    blank: bool = True,
) -> str:
    """Project a corpus document into an arm and render it in one format."""
    projected = project(document, arm, blank=blank)
    return render_document(projected, format_id, arm=arm)
