"""Exercise the live boundary with an offline clock and stubbed CLI."""

from __future__ import annotations

import json
import subprocess
from types import SimpleNamespace

import pytest

from benchmark.acceptance import transport
from benchmark.acceptance.protocol import encode
from benchmark.cli import main
from benchmark.context import run, session
from benchmark.context.dataset import EN, Case, settings
from benchmark.context.inputs import Inputs
from benchmark.context.schedule import Task


def response(answer="Addition", error=None):
    return dict(
        started="2026-12-01T10:00:00+00:00",
        elapsed_ms=2500,
        returncode=0,
        events=["thread.started", "turn.started", "agent_message", "turn.completed"],
        usage=dict(input_tokens=30, cached_input_tokens=20, output_tokens=4),
        answer=answer,
        error=error,
    )


@pytest.fixture
def clock(monkeypatch):
    now = [100.0]

    def sleep(seconds):
        now[0] += seconds

    monkeypatch.setattr(session, "time", SimpleNamespace(time=lambda: now[0], sleep=sleep))
    monkeypatch.setattr(transport, "login", lambda: pytest.fail("unexpected login"))
    monkeypatch.setattr(transport, "invoke", lambda *a, **kw: pytest.fail("unexpected model call"))
    return now


@pytest.fixture
def example(tmp_path, clock):
    case = Case(
        "U1b", "Add", "Mix two clips.", "label", "ui", "ui", ("Add",), 0, {"de-DE": "Addition"}
    )
    tasks = [
        Task(f"p00{i}-G0", ("U1b",), "cliff", "N", EN, "de-DE", "de-DE", repeat=i, layout="G0")
        for i in range(1, 4)
    ]
    inputs = Inputs(
        settings(), {case.id: case}, SimpleNamespace(count=len), {"U1b/de-DE/G0": "translate"}, {}
    )
    return run.Run(tmp_path / "study", inputs, tasks, {"cli": "stub"})


def test_pacing_survives_restart_and_slow_exit(clock, tmp_path, monkeypatch):
    starts = []

    def invoke(exe, text, **options):
        starts.append((clock[0], options["command"][2]))
        elapsed = 32 if len(starts) == 2 else 5
        clock[0] += elapsed
        return {**response(), "elapsed_ms": elapsed * 1000}

    monkeypatch.setattr(transport, "invoke", invoke)
    for index, role in enumerate(("translation", "judge", "translation")):
        with session.exclusive(tmp_path / "slot") as f:
            client = session.Session(f, "stub", settings(), 1)
            with client.attempt(tmp_path / str(index), role, "sample") as (out, result):
                out.write(encode(result))
    assert starts == [(100, "gpt-5.6-luna"), (120, "gpt-6.3-astra"), (154, "gpt-5.6-luna")]


def test_interrupt_while_waiting_does_not_reserve_a_slot(tmp_path, clock, monkeypatch):
    def interrupt(_):
        raise KeyboardInterrupt

    monkeypatch.setattr(session.time, "sleep", interrupt)
    receipt = tmp_path / "receipt"
    with session.exclusive(tmp_path / "slot") as stream:
        client = session.Session(stream, "stub", settings(), 1)
        client.ready = clock[0] + 5
        with pytest.raises(KeyboardInterrupt):
            with client.attempt(receipt, "translation", "sample"):
                pytest.fail("unexpected dispatch")
        assert not receipt.exists() and client.remaining == 1


def test_same_checkout_has_one_slot(tmp_path):
    lock = tmp_path / "slot"
    with session.exclusive(lock):
        with pytest.raises(RuntimeError, match="collector"):
            with session.exclusive(lock):
                pytest.fail("overlapping run")


def test_no_login_for_wrong_budget(tmp_path, monkeypatch, clock):
    monkeypatch.setattr(run, "exclusive", lambda: session.exclusive(tmp_path / "slot"))
    with pytest.raises(ValueError, match="expected 1050"):
        run.collect(tmp_path / "run", tmp_path, "focused", 1, 1, None)


def test_pause_resume_and_replay(example, tmp_path, monkeypatch):
    answers = iter([response(error="limit-or-reconnect"), response(), response()])
    monkeypatch.setattr(transport, "invoke", lambda *a, **kw: next(answers))
    with session.exclusive(tmp_path / "slot") as f:
        first = session.Session(f, "stub", settings(), None)
        with pytest.raises(RuntimeError, match="paused"):
            run.translations(example, 1, first)
        assert first.paused
    folder = example.root / "wave-1" / "translations"
    (initial,) = list(folder.iterdir())
    before = initial.read_bytes()
    for n in [2, 3]:
        with session.exclusive(tmp_path / "slot") as f:
            part = run.translations(example, 1, session.Session(f, "stub", settings(), 1))
            assert len(part.translations) == n
    assert before == initial.read_bytes()
    batch = run.translations(example, 1)
    assert len(batch.candidates) == 2 and len(set(batch.candidates.values())) == 1
    assert len(batch.panels) == 2 and "Mix two clips." not in batch.panels[0].prompt
    initial.write_text("{}", encoding="utf8")
    with pytest.raises((KeyError, ValueError)):
        run.translations(example, 1)


def test_invalid_bare_text_stops_and_blocks_children(example, tmp_path, monkeypatch):
    example.tasks[1:] = [
        Task(
            "x2-test",
            ("U1b",),
            "cliff",
            "N",
            "de-DE",
            "ja-JP",
            "de-DE",
            stage="x2",
            parent=example.tasks[0].key,
        )
    ]
    monkeypatch.setattr(transport, "invoke", lambda *a, **kw: response("Mix two clips."))
    with session.exclusive(tmp_path / "slot") as f:
        with pytest.raises(RuntimeError, match="invalid-translation"):
            run.translations(example, 1, session.Session(f, "stub", settings(), None))
    batch = run.translations(example, 1)
    assert not batch.panels
    assert batch.translations["x2-test"]["error"] == "blocked-parent"


def test_empty_reservation_and_unknown_files_stop_before_dispatch(example, tmp_path):
    folder = example.root / "wave-1" / "translations"
    folder.mkdir(parents=True)
    (folder / "p001-G0.json").touch()
    with session.exclusive(tmp_path / "slot") as f:
        with pytest.raises(ValueError):
            run.translations(example, 1, session.Session(f, "stub", settings(), None))


@pytest.mark.parametrize(
    "warning", [b"HTTP 429", b"Reconnecting 1/5", b"rate_limit_exceeded", b"socket: reconnect"]
)
def test_stderr_stop_signal_survives_completed_turn(warning, monkeypatch):
    output = [
        dict(type="item.completed", item=dict(type="agent_message", text="OK")),
        dict(type="turn.completed", usage=response()["usage"]),
    ]

    def stub(*args, **kwargs):
        return subprocess.CompletedProcess([], 0, "\n".join(map(encode, output)).encode(), warning)

    monkeypatch.setattr(transport.subprocess, "run", stub)
    result = transport.invoke("stub", "prompt", watch_limits=True)
    assert result["error"] == "limit-or-reconnect"
    assert result["usage"] == response()["usage"] and result["answer"] == "OK"
    assert warning.decode() not in json.dumps(result)
    assert transport.invoke("stub", "prompt")["error"] is None


def test_offline_end_to_end_with_synthetic_delivery(tmp_path, clock, monkeypatch):
    profile = "add"
    cases = {}
    direct = {}
    for suffix, label in [("a", "create"), ("b", "sum")]:
        cid = "U1" + suffix
        cases[cid] = Case(
            cid,
            "Add",
            f"Use sense {suffix}.",
            "label",
            "ui",
            "ui",
            ("Add",),
            0,
            {lang: label for lang in ("zh-CN", "ja-JP", "de-DE")},
        )
    for task in run.schedule(profile):
        cid = task.cases[0]
        direct[f"{cid}/{task.first}/{task.layout}"] = f"{cid} {task.layout}"
    inputs = Inputs(settings(), cases, SimpleNamespace(count=len), direct, {})
    monkeypatch.setattr(run, "prepare", lambda *a, **kw: inputs)
    monkeypatch.setattr(run, "exclusive", lambda: session.exclusive(tmp_path / "slot"))
    monkeypatch.setattr(transport, "login", lambda: ("stub", "v1"))
    sent = []

    def invoke(exe, text, **kw):
        sent.append(kw["command"][2])
        if sent[-1] == "gpt-5.6-luna":
            cid, layout = text.split()
            return response("create" if (cid == "U1a") != (layout == "G0") else "sum")
        batch = json.loads(text.splitlines()[-1])
        return response(
            encode(
                [
                    dict(id=r["id"], kept="1", form="ok", extra=0, note="", gloss="plausible")
                    for r in batch
                ]
            )
        )

    monkeypatch.setattr(transport, "invoke", invoke)
    common = ["--run", str(tmp_path / "run")]

    def cli(action, *options):
        return main(["context", action, *common, *options])

    collect = ["--profile", "add", "--calls", "252"]
    assert cli("collect", *collect, "--limit", "2") == 0
    assert len(sent) == 2 and cli("blind") == 2
    assert cli("collect", *collect) == 0 and len(sent) == 252
    assert cli("blind", "--out", str(tmp_path / "blind")) == 0
    assert len(list((tmp_path / "blind").iterdir())) == 2
    assert cli("judge", "--calls", "4") == 2 and len(sent) == 252
    assert cli("judge", "--calls", "2") == 0
    assert sent[252:] == ["gpt-6.3-astra"] * 2
    monkeypatch.setattr(transport, "login", lambda: pytest.fail("unexpected login"))
    out = tmp_path / "scores"
    assert cli("report", "--out", str(out)) == 0
    summary = json.loads((out / "summary.json").read_text(encoding="utf8"))
    assert summary["usage"]["translation"]["calls"] == summary["positions"] == 252
    assert summary["usage"]["judge"]["calls"] == 2
    assert {v["calls"] for v in summary["translation_usage"].values()} == {36}
    direct_scores = summary["groups"]["all"]["direct"]
    assert direct_scores["paired"]["quality"]["placement"]["points"] == [100, 100]
    assert cli("verify", "--out", str(out)) == 0
    (out / "scores.jsonl").write_bytes(b"changed")
    assert cli("verify", "--out", str(out)) == 2
    assert (out / "scores.jsonl").read_bytes() == b"changed"
    (tmp_path / "run" / "preflight.json").write_text('{"changed":true}', encoding="utf8")
    assert cli("blind") == 2
    assert len(sent) == 254


def test_interrupted_focused_attempt_needs_explicit_replacement(example, tmp_path, monkeypatch):
    example.setup["plan"] = {"profile": "focused"}
    example.tasks = example.tasks[:1]
    replies = iter([response("interrupted", "limit-or-reconnect"), response("completed")])
    prompts = []

    def invoke(exe, text, **kw):
        prompts.append(text)
        return next(replies)

    monkeypatch.setattr(transport, "invoke", invoke)
    with session.exclusive(tmp_path / "test-lock") as stream:
        with pytest.raises(RuntimeError, match="paused"):
            run.translations(example, 1, session.Session(stream, "stub", settings(), 1))
    with pytest.raises(ValueError, match="retry-interrupted"):
        run.translations(example, 1)
    original = example.root / "wave-1/translations/p001-G0.json"
    saved = original.read_bytes()
    with session.exclusive(tmp_path / "test-lock") as stream:
        client = session.Session(stream, "stub", settings(), 1)
        batch = run.translations(example, 1, client, retry_interrupted=True)
        assert client.remaining == 0
    assert run.translations(example, 1).replaced == batch.replaced
    assert batch.replaced["p001-G0"]["answer"] == "interrupted"
    assert batch.translations["p001-G0"]["answer"] == "completed"
    assert prompts == ["translate", "translate"] and original.read_bytes() == saved
    with session.exclusive(tmp_path / "test-lock") as stream:
        client = session.Session(stream, "stub", settings(), 1)
        run.translations(example, 1, client, retry_interrupted=True)
        assert client.remaining == 1


def test_responded_cli_error_with_limit_signal_is_still_an_interruption(monkeypatch):
    event = {"type": "error", "message": "HTTP 429"}
    monkeypatch.setattr(
        transport.subprocess,
        "run",
        lambda *a, **kw: subprocess.CompletedProcess([], 1, encode(event).encode(), b""),
    )
    result = transport.invoke("stub", "sample", watch_limits=True)
    assert result["error"] == "limit-or-reconnect"
    assert transport.invoke("stub", "sample")["error"] == "cli-error"


def test_focused_pipeline_cannot_skip_scene_review(tmp_path, clock, monkeypatch):
    """Drive the full schedule with a synthetic PO win and no network access."""
    from benchmark.context.dataset import LANGUAGES, selections
    from benchmark.context.schedule import describe

    cases = {}
    direct = {}
    for cid, case in selections(True).items():
        source = "Example" + cid[:2]
        cases[cid] = Case(
            cid,
            source,
            case["scene"],
            "label",
            "ui",
            "ui",
            (source,),
            0,
            {tag: f"local-{cid}-{tag}" for tag in LANGUAGES},
        )
    for task in run.schedule("focused"):
        cid = task.cases[0]
        direct[f"{cid}/{task.first}/{task.layout}"] = f"{cid} {task.first} {task.layout}"
    inputs = Inputs(settings(), cases, SimpleNamespace(count=len), direct, {})
    monkeypatch.setattr(run, "prepare", lambda *a, **kw: inputs)
    monkeypatch.setattr(run, "exclusive", lambda: session.exclusive(tmp_path / "slot"))
    monkeypatch.setattr(transport, "login", lambda: ("stub", "v1"))
    starts = []
    stages = []

    def invoke(exe, text, **kw):
        starts.append(clock[0])
        assert kw["watch_limits"]
        if kw["command"][2] == "gpt-5.6-luna":
            cid, lang, arm = text.split()
            stages.append("translate")
            if cid == "U4a" and arm in ("G0", "E0"):
                return response("other reading")
            return response(cases[cid].references[lang])
        payload = json.loads(text.splitlines()[-1])
        if "scene" in payload[0]:
            stages.append("scene")
            return response(
                encode(
                    [
                        dict(
                            id=x["id"],
                            verdict="fit" if x["scene"] == cases["U1a"].scene else "miss",
                            reason="Scene decision.",
                        )
                        for x in payload
                    ]
                )
            )
        stages.append("bare")
        return response(
            encode(
                [
                    dict(id=x["id"], kept="1", form="ok", extra=0, note="", gloss="Plausible")
                    for x in payload
                ]
            )
        )

    monkeypatch.setattr(transport, "invoke", invoke)
    run_dir = tmp_path / "focused"
    out = tmp_path / "output"

    def cli(action, *options):
        return main(["context", action, "--run", str(run_dir), *options])

    n = describe("focused")["translations"]
    assert cli("collect", "--calls", str(n)) == 0
    assert cli("blind", "--scene") == 2
    assert cli("judge", "--calls", "6") == 0
    assert cli("blind", "--scene", "--out", str(tmp_path / "masked")) == 0
    assert cli("report", "--out", str(out)) == 2 and not out.exists()
    assert cli("judge", "--scene", "--calls", "4") == 2
    assert cli("judge", "--scene", "--calls", "2", "--limit", "1") == 0
    assert cli("report", "--out", str(out)) == 2 and not out.exists()
    assert cli("judge", "--scene", "--calls", "2") == 0
    assert stages == ["translate"] * 1050 + ["bare"] * 6 + ["scene"] * 2
    assert all(b - a >= 60 for a, b in zip(starts, starts[1:], strict=False))
    monkeypatch.setattr(transport, "login", lambda: pytest.fail("unexpected login"))
    assert cli("report", "--out", str(out), "--readings", "manual.json") == 2
    assert cli("report", "--out", str(out)) == 0
    assert cli("verify", "--out", str(out)) == 0
    public = json.loads((out / "aggregate.json").read_text(encoding="utf8"))
    assert public["review"]["distinct_scene"] == 3
    assert public["review"]["newly_failed"] == 18
    assert public["review"]["remaining"] == 0
    assert public["after"]["recommended"] == ["P0"]
    assert public["usage"]["translation"]["calls"] == 1050
    assert public["usage"]["scene"]["calls"] == 2
    assert "other reading" not in encode(public)
    (run_dir / "wave-1/scenes/reading-1.json").write_text("{}", encoding="utf8")
    assert cli("verify", "--out", str(out)) == 2
