"""CLIFF specification injection for prompts.

The only supported injection is the production CLIFF digest: ABNF plus the
writer-facing supplement. Helper functions here read the closed vocabularies
and the ABNF from the specification repository.
"""

from __future__ import annotations

import re
from functools import lru_cache

from ..paths import ABNF_FILE, REFERENCES_DIR
from ..util import read_text

_TABLE_TAG_RE = re.compile(r"^\|\s*`([a-z][a-z0-9-]*)`\s*\|")

FALLBACK_TYPES = (
    "noun verb adjective adverb pronoun numeral preposition conjunction particle "
    "interjection proper-noun noun-phrase verb-phrase adjective-phrase adverb-phrase "
    "fixed-phrase idiom sentence description narration dialogue monologue prompt label "
    "subtitle accessibility-cue"
).split()
FALLBACK_EMOTIONS = (
    "neutral objective mechanical joyful sad angry fearful surprised curious disgusted "
    "anxious calm playful serious urgent romantic hopeful grateful formal informal polite "
    "rude nostalgic"
).split()
STATUS_TAGS = ("initial", "translated", "reviewed", "final")


def _tags_from_reference(filename: str, fallback: tuple[str, ...] | list[str]) -> list[str]:
    path = REFERENCES_DIR / filename
    if not path.exists():
        return list(fallback)
    tags: list[str] = []
    for line in read_text(path).split("\n"):
        match = _TABLE_TAG_RE.match(line)
        if match:
            tag = match.group(1)
            if tag not in tags:
                tags.append(tag)
    return tags or list(fallback)


@lru_cache(maxsize=1)
def type_tags() -> tuple[str, ...]:
    """The closed set of CLIFF content types, read from the specification."""
    return tuple(_tags_from_reference("content-types.md", FALLBACK_TYPES))


@lru_cache(maxsize=1)
def emotion_tags() -> tuple[str, ...]:
    """The closed set of CLIFF emotion tags, read from the specification."""
    return tuple(_tags_from_reference("emotion-tags.md", FALLBACK_EMOTIONS))


def spec_supplement() -> str:
    """Render the same tag inventories as the validator."""
    return (
        f"Types: {', '.join(type_tags())}\n"
        f"Emotions: {', '.join(emotion_tags())}\n"
        f"Status: {', '.join(STATUS_TAGS)}"
    )


def build_grammar_plus() -> str:
    return read_text(ABNF_FILE).strip() + "\n\n--- SPEC SUPPLEMENT ---\n" + spec_supplement()
