"""CSE499B: web download/read and the dataset tools, against a local web server."""

from __future__ import annotations

import functools
import http.server
import threading
import time
from pathlib import Path

import pytest

from reflex.core.schemas import Plan, Step, StepRecord
from reflex.learning.compiler import compile_run
from reflex.llm.client import LLMResponse
from reflex.memory.skills import Skill
from reflex.tools import data as data_tools
from reflex.tools.registry import REGISTRY
from reflex.tools.web import full_address, safe_name


@pytest.fixture
def server(tmp_path_factory):
    root = tmp_path_factory.mktemp("web")
    rows = "".join(f"{i % 2}{i % 7},{i},{'yes' if i % 2 else 'no'}\n" for i in range(100))
    (root / "toy.csv").write_text("a,b,label\n" + rows, encoding="utf-8")
    (root / "page.html").write_text(
        "<title>Course</title><script>x()</script><p>Deadline: Friday</p>"
        "<a href='toy.csv'>data</a>", encoding="utf-8")

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

    httpd = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), functools.partial(Quiet, directory=str(root)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    (root / "big.bin").write_bytes(bytes(12 * 1024 * 1024))
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()


def run(agent, name, **args):
    tool = REGISTRY[name]
    parsed = tool.args.model_validate(args)
    result = tool.run(parsed, agent.ctx)
    assert result.ok, result.message
    assert tool.verify(parsed, result, agent.ctx)
    return result


def test_download_split_train_predict_and_undo(agent, server):
    pytest.importorskip("sklearn")
    plan = Plan(plan_id="t", rung="R1", steps=[
        Step(id="s1", tool="web.download", args={"url": f"{server}/toy.csv"}),
        Step(id="s2", tool="data.split", args={"path": "$s1.path", "stratify": "label"},
             after=["s1"]),
        Step(id="s3", tool="data.train", args={"path": "$s2.path", "target": "label"},
             after=["s2"]),
    ])
    out = agent.executor.run(plan, "download toy.csv, split it and train a model", 1)
    assert out.ok, out.message
    # each class is cut on its own, so val and test may differ by one each
    counts = out.outputs["s2"]["counts"]
    assert counts["train"] == 70 and sum(counts.values()) == 100
    assert 14 <= counts["val"] <= 16 and 14 <= counts["test"] <= 16
    assert out.outputs["s3"]["score"] >= 0.9  # label follows from column "a"
    model = out.outputs["s3"]["path"]
    test_csv = str(Path(out.outputs["s2"]["path"]) / "test.csv")
    assert run(agent, "data.predict", model=model, path=test_csv).output["rows"] == counts["test"]
    agent.journal.undo_episode(1, agent.ctx, REGISTRY)
    assert not Path(model).exists() and not Path(out.outputs["s1"]["path"]).exists()


def test_image_folder_split_and_no_overwrite(agent):
    pytest.importorskip("sklearn")
    pets = agent.ctx.home / "Downloads" / "pets"
    for label in ("cat", "dog"):
        (pets / label).mkdir(parents=True)
        for i in range(10):
            (pets / label / f"{i}.png").write_bytes(b"x")
    first = run(agent, "data.split", path=str(pets), train=0.6, val=0.2, test=0.2)
    assert first.output["counts"] == {"train": 12, "val": 4, "test": 4}
    assert run(agent, "data.split", path=str(pets)).output["path"] != first.output["path"]


def test_foreign_model_file_is_never_loaded(agent):
    fake = agent.ctx.home / "model.joblib"
    fake.write_bytes(b"not ours")
    tool = REGISTRY["data.predict"]
    result = tool.run(tool.args.model_validate({"model": str(fake), "path": str(fake)}),
                      agent.ctx)
    assert not result.ok and "trained by Reflex" in result.message


def test_read_page_and_cancel(agent, server):
    page = run(agent, "web.read", url=f"{server}/page.html").output
    assert page["title"] == "Course" and "Deadline: Friday" in page["text"]
    assert "x()" not in page["text"] and page["links"][0]["url"] == f"{server}/toy.csv"
    agent.killswitch.trigger()
    out = agent.executor.run(Plan(plan_id="t", rung="R1", steps=[
        Step(id="s1", tool="web.download", args={"url": f"{server}/toy.csv"})]), "download", 2)
    assert out.status == "stopped"


@pytest.mark.parametrize("raw, safe", [
    ("../../etc/passwd", "passwd"), ("a\\..\\b.txt", "b.txt"), ("CON.csv", "_CON.csv"),
    ("x:y?.zip", "x_y_.zip"), ("..", "download")])
def test_safe_name(raw, safe):
    assert safe_name(raw) == safe


def test_stop_during_a_split_leaves_nothing_behind(agent):
    pytest.importorskip("sklearn")
    pets = agent.ctx.home / "Downloads" / "pets"
    for label in ("cat", "dog"):
        (pets / label).mkdir(parents=True)
        (pets / label / "1.png").write_bytes(b"x")
    agent.on_event = lambda message: agent.killswitch.trigger()  # Stop at first progress
    out = agent.executor.run(Plan(plan_id="t", rung="R1", steps=[
        Step(id="s1", tool="data.split", args={"path": str(pets)})]), "split pets", 3)
    assert out.status == "stopped"
    assert not (pets.parent / "pets_split").exists()


def test_stop_during_a_download_leaves_no_file(agent, server):
    agent.on_event = lambda message: agent.killswitch.trigger()  # first progress = 5 MB in
    out = agent.executor.run(Plan(plan_id="t", rung="R1", steps=[
        Step(id="s1", tool="web.download", args={"url": f"{server}/big.bin"})]), "download", 4)
    assert out.status == "stopped"
    assert not list((agent.ctx.home / "Downloads").iterdir())


def test_stop_during_training_leaves_no_model(agent):
    pytest.importorskip("sklearn")
    data = agent.ctx.home / "Downloads" / "toy.csv"
    data.parent.mkdir(parents=True, exist_ok=True)
    data.write_text("a,label\n" + "".join(f"{i},{i % 2}\n" for i in range(200)), encoding="utf-8")
    agent.on_event = lambda message: agent.killswitch.trigger()  # "training ..." is first
    out = agent.executor.run(Plan(plan_id="t", rung="R1", steps=[
        Step(id="s1", tool="data.train", args={"path": str(data), "target": "label"})]),
        "train", 5)
    assert out.status == "stopped"
    assert list(data.parent.iterdir()) == [data]
    assert not (agent.ctx.config.data_dir / "models.json").exists()


def test_replayed_ai_step_counts_as_a_model_call(agent, monkeypatch):
    agent.skills.save(Skill("shout", ["shout hello"], {}, [
        {"id": "s1", "tool": "ai.ask", "args": {"instruction": "shout", "text": "hello"},
         "after": []}], ["windows", "linux"], "active"))
    agent.llm.provider = "fake"  # tests run offline, and then a tool gets no model
    monkeypatch.setattr(agent.llm, "complete", lambda *a, **k: LLMResponse(
        "HELLO", "fake", "fake", tokens_in=7, tokens_out=2))
    for _ in range(2):  # the count is per episode, not cumulative
        result = agent.handle("shout hello")
        assert (result.rung, result.model_calls, result.tokens_in) == ("R0", 1, 7)


def test_learned_skill_never_replays_old_values_on_a_different_request(agent):
    steps = [{"id": "s1", "tool": "data.split", "args": {"path": "~/sales.csv", "train": 0.8,
              "val": 0.1, "test": 0.1}, "after": []}]
    agent.skills.save(Skill("split", ["split sales.csv into 80/10/10"], {}, steps,
                            ["windows", "linux"], "active"))
    assert agent.skills.match("split sales.csv into 80/10/10", agent.ctx.os_name)[0]
    assert agent.skills.match("split sales.csv into 70/15/15", agent.ctx.os_name)[0] is None


def test_compiled_dataset_skill_swaps_the_name_and_keeps_references(agent):
    request = "Train a random forest on the wine dataset after splitting it 80/10/10"
    steps = [
        Step(id="s1", tool="data.fetch", args={"name": "wine"}),
        Step(id="s2", tool="data.split", args={"path": "$s1.path", "train": 0.8, "val": 0.1,
                                               "test": 0.1}, after=["s1"]),
        Step(id="s3", tool="data.train", args={"path": "$s2.path", "target": "$s1.target",
                                               "model": "random_forest"}, after=["s2"])]
    records = [StepRecord(step_id=s.id, tool=s.tool, args=s.args, rung="R1", ok=True,
                          verified=True) for s in steps]
    skill = compile_run(request, Plan(plan_id="t", rung="R1", steps=steps), records, agent.skills)

    match, _ = agent.skills.match(request.replace("wine", "iris"), agent.ctx.os_name)
    plan = match.skill.to_plan(match.values)
    assert plan.steps[0].args["name"] == "iris"
    assert plan.steps[2].args["target"] == "$s1.target"
    for changed in (("80/10/10", "70/15/15"), ("random forest", "knn")):
        assert agent.skills.match(request.replace(*changed), agent.ctx.os_name)[0] is None
    assert skill.name


def test_worker_is_reused_until_a_request_fails(agent):
    pytest.importorskip("sklearn")
    data = agent.ctx.home / "Downloads" / "toy.csv"
    data.parent.mkdir(parents=True, exist_ok=True)
    data.write_text("a,label\n1,0\n2,1\n", encoding="utf-8")
    run(agent, "data.info", path=str(data))
    first = data_tools._idle[-1][0]
    run(agent, "data.info", path=str(data))
    assert data_tools._idle[-1][0] is first
    bad = data.with_name("empty.csv")
    bad.write_text("a\n", encoding="utf-8")
    with pytest.raises(data_tools.WorkerError):
        REGISTRY["data.info"].run(REGISTRY["data.info"].args(path=str(bad)), agent.ctx)
    assert first.poll() is not None


def test_waiting_for_approval_is_not_counted_as_latency(make_agent):
    def slow_yes(step, decision):
        time.sleep(0.5)
        return True

    agent = make_agent(confirm=slow_yes)
    agent.skills.save(Skill("wifi", ["wifi off please"], {}, [
        {"id": "s1", "tool": "settings.set_wifi", "args": {"enabled": False}, "after": []}],
        ["windows", "linux"], "active"))
    result = agent.handle("wifi off please")
    assert result.success, result.message
    assert result.stage_ms["confirm_wait"] >= 450
    assert result.total_ms < 450 and result.stage_ms["act"] < 450


def test_a_request_word_inside_a_reference_does_not_become_a_slot(agent):
    request = "copy the battery percent with the word percent"
    steps = [Step(id="s1", tool="power.battery", args={}),
             Step(id="s2", tool="clipboard.copy", args={"text": "percent: $s1.percent"},
                  after=["s1"])]
    records = [StepRecord(step_id=s.id, tool=s.tool, args=s.args, rung="R1", ok=True,
                          verified=True) for s in steps]
    skill = compile_run(request, Plan(plan_id="t", rung="R1", steps=steps), records, agent.skills)
    assert skill.steps[1]["args"]["text"].endswith(": $s1.percent")
    assert "{" in skill.steps[1]["args"]["text"]  # the word outside the reference still is one


@pytest.mark.parametrize("typed, opened", [
    ("github.com", "https://github.com"),
    ("http://example.com/a", "http://example.com/a"),
    ("127.0.0.1:8123/library.html", "http://127.0.0.1:8123/library.html"),
    ("localhost:3000", "http://localhost:3000"),
    ("192.168.0.1", "http://192.168.0.1"),
    ("[::1]:8080/x", "http://[::1]:8080/x"),
])
def test_an_address_on_this_computer_is_opened_without_https(typed, opened):
    assert full_address(typed) == opened
