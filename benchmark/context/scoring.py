"""Combine blind judgments with local evidence without using format or frequency."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass

from .dataset import Case, manifest

Pair = tuple[dict, dict]


def norm(text: str) -> str:
    folded = unicodedata.normalize("NFKC", text).casefold()
    return " ".join(folded.split()).strip(" \t!?.,:。、「」“”\"'")


def agree(a: str, b: str) -> str:
    return a if a == b else "?"


def conjunction(bits: Iterable[str]) -> str:
    values = set(bits)
    return "0" if "0" in values else "?" if "?" in values else "1"


@dataclass(frozen=True)
class Sense:
    fit: str
    basis: str
    specific: str
    project_match: bool = False


class Evidence:
    def __init__(self, cases: dict[str, Case]):
        self.cases = cases
        rules = manifest("senses")
        self.patterns = {
            topic: {k: re.compile(v, re.I) for k, v in sub.items()}
            for topic, sub in rules["patterns"].items()
        }
        self.links = {(r["case"], r["language"]): r for r in rules["antecedents"]}

    def classify(self, topic: str, text: str) -> str:
        hits = {k for k, pattern in self.patterns[topic].items() if pattern.search(norm(text))}
        results = hits - {"neutral"}
        if len(results) > 1:
            return "?"
        return next(iter(results), "neutral" if hits else "?")

    def decide(self, cid: str, lang: str, text: str, reading: str | None = None) -> Sense:
        topic, scene = cid[:2], cid[-1]
        twin = self.cases.get(topic + ("a" if scene == "b" else "b"))
        ref = self.cases[cid].references.get(lang)
        other = twin.references.get(lang) if twin else None
        value = norm(text)
        cue = self.classify(topic, text)
        if ref and value == norm(ref):
            unique = (not other or norm(other) != value) and cue != "neutral"
            if topic == "G5" or (topic in ("G1", "G3") and cue != scene):
                unique = False
            return Sense("1", "exact-reference", "1" if unique else "?", True)
        if (
            other
            and ref
            and norm(other) != norm(ref)
            and value == norm(other)
            and topic in ("U1", "U3", "U4", "U5")
        ):
            if topic == "U5" and lang == "de-DE":
                return Sense("?", "ambiguous-command", "?")
            return Sense("0", "opposing-sense", "0")
        if cue == "?" and reading is not None:
            if reading not in self.patterns[topic] or (topic == "G5" and reading in ("a", "b")):
                raise ValueError("unsupported supplemental reading")
            cue = reading
        if cue == "?":
            return Sense("?", "unresolved", "?")
        if cue == "neutral":
            return Sense("1", "compatible", "?")
        fit = "1" if cue in ("match", scene) else "0"
        return Sense(fit, cue, fit)

    def _linked(self, cid: str, lang: str, text: str, pair: Pair) -> bool:
        link = self.links.get((cid, lang))
        if not link or self.cases[cid].references[lang] != text:
            return False
        # Only a note about the verified antecedent can clear this addition flag.
        notes = [r["note"] for r in pair if r["extra"] != "0"]
        return bool(notes) and all(
            re.search(link["note_pattern"], note, re.I)
            and not re.search(
                r"\bas well as\b|also adds|another|several|more than|omission|modality|"
                r"certainty|definitely|must|overstat|unrelated|\bbut\b",
                note,
                re.I,
            )
            for note in notes
        )

    def grade(self, cid: str, lang: str, text: str, pair: Pair, reading: str | None = None) -> dict:
        case = self.cases[cid]
        local = self.decide(cid, lang, text, reading)
        a, b = pair
        raw = "".join(agree(x, y) for x, y in zip(a["kept"], b["kept"], strict=True))
        if len(raw) != len(case.slices):
            raise ValueError("wrong number of semantic units")
        levels = {"ok": "1", "minor": "1", "major": "0", "?": "?"}
        form = agree(levels[a["form"]], levels[b["form"]])
        extra = agree(a["extra"], b["extra"])
        units = list(raw)
        if local.fit != "1":
            units[case.focus] = local.fit
        elif raw[case.focus] != "1":
            units[case.focus] = "1" if local.project_match else "?"
        linked = local.fit == "1" and extra != "0" and self._linked(cid, lang, text, pair)
        if linked:
            extra = "0"
        # A failed focus, major language defect or unsupported addition gates the whole text.
        gate = conjunction([units[case.focus], form, {"0": "1", "1": "0", "?": "?"}[extra]])
        quality = "".join(conjunction((v, gate)) for v in units)
        return dict(
            raw=raw,
            kept="".join(units),
            fit=local.fit,
            specific=local.specific,
            basis=local.basis,
            form=form,
            extra=extra,
            linked=linked,
            quality=quality,
            usable=conjunction(quality),
            disagreement=any(a[k] != b[k] for k in ("kept", "form", "extra")),
        )


def failed(case: Case) -> dict:
    """Keep attempted failures and blocked descendants in the planned denominator."""
    zeros = "0" * len(case.slices)
    return dict(
        raw=zeros,
        kept=zeros,
        fit="0",
        specific="0",
        basis="undelivered",
        form="0",
        extra="?",
        linked=False,
        quality=zeros,
        usable="0",
        disagreement=False,
    )
