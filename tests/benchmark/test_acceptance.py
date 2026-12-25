"""Falsification tests for the acceptance instrument, with no paid calls."""

from __future__ import annotations

import copy
import tempfile
from pathlib import Path

import pytest

from benchmark.acceptance import protocol, transport
from benchmark.acceptance.analysis import _exact_sign_test, analyze, contrast, holm, totals
from benchmark.acceptance.gate import edits, fixtures
from benchmark.acceptance.protocol import digest, encode, plan, read
from benchmark.acceptance.report import report
from benchmark.acceptance.review import export, packets
from benchmark.acceptance.scoring import delivery, score
from benchmark.formats.plain import _description, _parse_description
from benchmark.formats.registry import DEFAULT_FORMATS
from benchmark.formats.render import render
from benchmark.metrics.structure import evaluate_structure
from benchmark.paths import BENCHMARK_ROOT, CLIFF_TEST_ROOT

BUNDLE = BENCHMARK_ROOT / "offline-v1.2"


@pytest.fixture(scope="module")
def pilot():
    return plan("pilot")


@pytest.fixture(scope="module")
def english(pilot):
    return pilot[2]["ui-console"]


def test_each_task_is_paired_and_context_is_shared(pilot):
    manifest, prompts, docs = pilot
    assert len(manifest["tasks"]) == len(prompts) == 40
    assert manifest["spec_version"] == "1.2"
    assert manifest["corpus_sha256"] == read(BUNDLE / "summary.json")["corpus_sha256"]
    for name in ("ui-console", "lit-classical"):
        for fmt in DEFAULT_FORMATS:
            bare = prompts[f"{name}__{fmt}__bare__0"]
            context = prompts[f"{name}__{fmt}__context__0"]
            assert protocol.brief(docs[name]) in context
            assert bare.split("\nResource:\n")[1] == context.split("\nResource:\n")[1]
            assert all(g.reference not in context for g in docs[name].gold.values())


def test_full_design_and_failure_denominators():
    manifest, prompts, _ = plan("full")
    assert len(prompts) == 960
    rows = [
        {
            **task,
            "usage": {},
            "elapsed_ms": 10,
            "transport_error": "timeout",
            "delivery_errors": ["empty"],
            "rules_passed": 0,
            "rules_total": 1,
            "usable": False,
            "chrf_pp": 0,
            "file_chrf_pp": 0,
        }
        for task in manifest["tasks"]
    ]
    summary = analyze(rows, manifest)
    assert summary["overall"]["attempts"] == 960
    assert summary["overall"]["usable"] == 0
    assert summary["overall"]["usage"]["input_tokens"] is None
    assert len(summary["contrasts"]) == 36
    assert {c["documents"] for c in summary["contrasts"]} == {3, 13}
    for c in summary["contrasts"]:
        assert c["p_holm"] == (1 if c["documents"] == 13 else None)


def test_config_and_data_drift_block_collection(monkeypatch):
    monkeypatch.setattr(protocol, "inventory", lambda: {"ui/extra.json": "untracked"})
    with pytest.raises(ValueError, match="corpus lock mismatch"):
        plan("pilot")
    bad = {**read(protocol.CONFIG), "effort": "medium"}
    monkeypatch.setattr(protocol, "read", lambda _: bad)
    with pytest.raises(ValueError, match="unexpected comparison protocol"):
        plan("pilot")


def test_overlap_of_even_short_alternative_blocks_collection(english):
    f = copy.deepcopy(english)
    f.gold[next(key for key in f.gold if key.endswith(".billing"))].alternatives.append("UI")
    with pytest.raises(ValueError, match="overlap"):
        protocol.prompt(f, "cliff", "context")


@pytest.mark.parametrize("fmt", DEFAULT_FORMATS)
def test_gold_is_perfect_and_wrapped_or_truncated_files_fail(english, fmt):
    complete = render(english.document, fmt, arm="bare", blank=False)
    record = {"error": None, "answer": complete, "started": "", "elapsed_ms": 1, "usage": {}}
    row = score(english, {"format": fmt}, record)
    assert row["usable"] and row["chrf_pp"] == pytest.approx(100.0)
    assert row["rules_passed"] == row["rules_total"] == 28
    assert "nw:2" in row["metric"]
    assert delivery(english, fmt, complete[: len(complete) // 2])[1]
    assert delivery(english, fmt, "\x60\x60\x60\n" + complete + "\x60\x60\x60")[1]
    failed = score(english, {"format": fmt}, {**record, "error": "cli-error"})
    assert not failed["usable"] and failed["chrf_pp"] == failed["rules_passed"] == 0
    assert failed["file_chrf_pp"] == pytest.approx(100.0)


def test_duplicate_keys_and_structure_changes_are_not_silently_repaired(english):
    def answer(fmt):
        return render(english.document, fmt, arm="bare", blank=False)

    cases = {
        "json-plain": answer("json-plain").replace(
            '"billing": "计费"', '"billing":"x","billing":"计费"'
        ),
        "yaml-cliff": "header: {}\n" + answer("yaml-cliff"),
        "cliff": answer("cliff") + "\n" + answer("cliff"),
        "json-cliff": answer("json-cliff").replace('"Billing"', '"Billing  "'),
        "csv": answer("csv").replace("\n", ",\n", 1),
        "android": answer("android").replace('name="billing"', 'name="streaming"'),
        "po": answer("po").replace('msgctxt "nav.billing"', 'msgctxt "other.billing"'),
        "fluent": answer("fluent").replace("# cliff:source = Billing", "# changed"),
        "ios": answer("ios").replace('"billing"', '"streaming"'),
        "xliff-2.1": answer("xliff-2.1").replace('version="2.1"', 'version="2.2"'),
    }
    for fmt, changed in cases.items():
        assert delivery(english, fmt, changed)[1], fmt


def test_missing_bilingual_target_is_never_a_translation(english):
    task = render(english.document, "cliff", arm="bare")
    result, targets, _ = evaluate_structure(english.document, task, "cliff", bilingual=True)
    assert result.coverage == 0 and not targets
    assert delivery(english, "cliff", task)[1]


def test_no_tool_output_or_second_message_becomes_a_translation():
    msg = {"type": "item.completed", "item": {"type": "agent_message", "text": "file"}}
    usage = {"input_tokens": 4, "output_tokens": 2}
    done = {"type": "turn.completed", "usage": usage}
    tool = {"type": "item.started", "item": {"type": "command_execution"}}
    assert transport.decode([msg, done], 0) == ("file", usage, None)
    for events in (
        [tool, msg, done],
        [msg, msg, done],
        [msg],
        [done],
        [msg, done, done],
        [{"type": "error"}, msg, done],
        [msg, {"type": "turn.completed"}],
    ):
        assert transport.decode(events, 0)[2]
    assert transport.decode([msg, done], 1)[2]
    assert transport.ARGS[1:5] == ["--model", "gpt-5.6-luna", "--effort", "low"]


def test_collection_stops_before_auth_on_wrong_budget(monkeypatch):
    monkeypatch.setattr(transport, "login", lambda: pytest.fail("unexpected live invocation"))
    with pytest.raises(ValueError, match="--calls 40"):
        transport.collect(BUNDLE, "pilot", 41)
    with pytest.raises(ValueError, match="read-only"):
        transport.collect(BUNDLE, "pilot", 40)


def test_resume_is_bounded_and_never_replaces_a_failure(monkeypatch, pilot):
    from benchmark.acceptance import gate

    sent = []
    monkeypatch.setattr(transport, "plan", lambda profile: pilot)
    monkeypatch.setattr(transport, "login", lambda: ("mock", "test"))
    monkeypatch.setattr(gate, "fixtures", lambda: {})
    monkeypatch.setattr(gate, "edits", lambda: {})
    monkeypatch.setattr(gate, "comparison", lambda docs: {})

    def invoke(executable, text):
        sent.append(text)
        return {
            "answer": "",
            "usage": {},
            "returncode": 1,
            "error": "timeout",
            "events": [],
            "elapsed_ms": 10,
            "started": "2026-01-01T12:00:00+00:00",
        }

    monkeypatch.setattr(transport, "invoke", invoke)
    with tempfile.TemporaryDirectory(dir=CLIFF_TEST_ROOT) as folder:
        root = Path(folder) / "trial"
        for count in range(1, 3):
            assert transport.collect(root, "pilot", 40, limit=1) == 1
            assert len(list((root / "cells").glob("*.json"))) == count
        assert sent == list(pilot[1].values())[:2]
        slot = next((root / "cells").iterdir())
        slot.write_bytes(b"")
        with pytest.raises(ValueError):
            transport.collect(root, "pilot", 40, limit=1)
        assert len(sent) == 2


@pytest.fixture()
def evidence_dir(tmp_path, pilot):
    manifest, prompts, docs = pilot
    setup = {"manifest": manifest, "args": transport.ARGS, "cli": "fixture"}
    protocol.write(tmp_path / "plan.json", setup)
    binding = digest(encode(setup))
    (tmp_path / "cells").mkdir()
    for task in manifest["tasks"]:
        key = task["key"]
        answer = render(docs[task["document"]].document, task["format"], arm="bare", blank=False)
        record = dict(
            plan_hash=binding,
            key=key,
            prompt=prompts[key],
            answer=answer,
            error=None,
            elapsed_ms=5,
            started="2026-12-25T00:00:00+00:00",
            usage={"input_tokens": 1, "output_tokens": 1},
            returncode=0,
            events=["agent_message", "turn.completed"],
        )
        protocol.write(
            tmp_path / "cells" / f"{key}.json", {"record": record, "sha256": digest(encode(record))}
        )
    return tmp_path


def test_corrupted_evidence_and_missing_cells_block_replay(monkeypatch, evidence_dir):
    path = next((evidence_dir / "cells").glob("*.json"))
    original = read(path)
    record = original["record"]
    original["record"]["answer"] += " altered"
    monkeypatch.setattr(transport, "read", lambda _: original)
    with pytest.raises(ValueError, match="evidence mismatch"):
        transport.checked(path, record["plan_hash"], record["key"], record["prompt"])
    monkeypatch.setattr(transport, "read", read)
    original_iter = Path.iterdir
    monkeypatch.setattr(Path, "iterdir", lambda p: (x for x in original_iter(p) if x != path))
    with pytest.raises(ValueError, match="missing or unexpected"):
        transport.evidence(evidence_dir)


def test_review_and_report_cannot_write_to_the_package():
    with pytest.raises(ValueError, match="read-only"):
        export(BUNDLE, BENCHMARK_ROOT / "acceptance")
    with pytest.raises(ValueError, match="read-only"):
        report(BUNDLE, verify=False)


def test_mutated_report_is_rejected_without_rewriting(monkeypatch):
    from benchmark.acceptance import report as reports

    monkeypatch.setattr(reports, "artifacts", lambda _: {"report.md": "fabricated"})
    with pytest.raises(ValueError, match="differs from replay"):
        report(BUNDLE, verify=True)


def test_paired_statistics_do_not_treat_repeats_as_documents():
    rows = [{"document": "same", "repeat": i, "chrf_pp": i} for i in range(30)]
    assert contrast(rows, rows[::-1], pilot=False, seed=2)["p"] is None
    with pytest.raises(ValueError, match="unpaired"):
        contrast(rows, rows[:-1], pilot=False, seed=2)
    with pytest.raises(ValueError, match="duplicate"):
        contrast(rows, rows + rows, pilot=False, seed=2)
    assert _exact_sign_test([1.0] * 10) == 2 / 1024
    assert holm([0.03, 0.01, 0.08]) == pytest.approx([0.06, 0.03, 0.08])
    assert totals([{"usage": {}}])["output_tokens"] is None


def test_blind_export_hides_format_arm_and_gold(evidence_dir):
    cases, key = packets(evidence_dir)
    assert len(cases) == len(key) == 40
    assert {x["case"] for x in cases} == set(key)
    for case in cases:
        assert set(case) == {"case", "direction", "brief", "segments"}
        assert all(
            set(seg) == {"id", "source", "candidate", "errors", "reviewed"}
            for seg in case["segments"]
        )


def test_semantic_edit_oracle_and_fixture_counts():
    assert edits() == {"steps": 100, "unchanged": [8, 49, 94]}
    assert fixtures()["invalid"] >= 27


def test_plain_description_distinguishes_list_and_field_delimiters():
    for ctx in ("hello | world", "cliff:emotion: calm", "literal | cliff:field: value"):
        meta = {"context": ctx, "emotion": "calm|serious", "reference": "a|b"}
        assert _parse_description(_description(meta)) == meta
