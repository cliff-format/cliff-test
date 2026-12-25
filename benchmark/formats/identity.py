"""Match native resources by canonical ID and flat resources by unambiguous aliases."""

from __future__ import annotations

from collections import Counter
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from cliff_format import CliffDocument

NATIVE = {"cliff", "json-cliff", "yaml-cliff"}


def key_map(reference: CliffDocument, returned: CliffDocument, fmt: str) -> dict[int, str]:
    if reference.spec_version != "1.2":
        return {id(e): e.id for _, e in returned.entries()}
    if fmt in NATIVE:
        if returned.spec_version != "1.2":
            raise ValueError("translation changed the declared version")
        return {id(e): returned.canonical_id(g, e) for g, e in returned.entries()}
    # External formats can lose the file namespace or the entire group path.
    pairs = reference.entries()
    counts = Counter(e.id for _, e in pairs)
    aliases = {e.id: reference.canonical_id(g, e) for g, e in pairs if counts[e.id] == 1}
    paths = {(g.path, e.id): reference.canonical_id(g, e) for g, e in pairs}
    return {
        id(e): paths.get((g.path, e.id), aliases.get(e.id, e.id)) for g, e in returned.entries()
    }
