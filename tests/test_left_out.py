"""Nothing left out: a plan that misses a part of the request is not run and never "done"."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from reflex.core.left_out import (
    apps_to_close,
    as_quoted,
    beside_the_files,
    keep_the_text,
    left_out,
    only_apps,
    open_the_folder,
    other_order,
)
from reflex.core.planner import (
    _ui_steps,
    close_what_is_named,
    name_the_copy,
    once_each,
    open_the_settings,
    take_only,
)
from reflex.core.schemas import Plan, Risk, Step
from reflex.core.unclear import point_at, question
from reflex.perception.pick import app_left_alone, changes_open_document
from reflex.tools.registry import REGISTRY


def _steps(*tools):
    return [Step(id=f"s{n}", tool=tool, args=args) for n, (tool, args) in enumerate(tools, 1)]


FIND = ("files.find", {"root": "~/Downloads", "pattern": "*.pdf"})
COPY = ("files.copy", {"sources": "~/Documents/essay.docx", "dest": "~/Documents"})


@pytest.mark.parametrize("request_, steps, missing", [
    ("Make a copy of essay.docx in Documents and call it essay-old.docx", [COPY], "essay-old.docx"),
    ("Close the terminal and start the calculator",
     [("apps.open", {"name": "calculator"})], "Close the terminal"),
    ("I need the browser and the settings, please open both",
     [("apps.open", {"name": "chrome"}), ("apps.open", {"name": "file explorer"})], "settings"),
    ("Download 127.0.0.1:8123/files/lab5.pdf",
     [("web.open_url", {"url": "http://127.0.0.1:8123/files/lab5.pdf"})], "Download"),
    ("Zip the PDF files in Downloads and open the Desktop folder",
     [FIND, ("files.zip", {"sources": "$s1.paths", "dest": "~/Desktop/a.zip"}),
      ("files.open", {"path": "~/Desktop/a.zip"})], "Desktop folder"),
    ('Write "Bring a pen" in a file called pen.txt',
     [("files.write_text", {"path": "~/pen.txt", "text": "pen"})], "Bring a pen"),
    ("Open the terminal and tell me what notes.txt says",
     [("files.read_text", {"path": "~/notes.txt"})], "Open the terminal"),
    ("The script export.py fails. Can you fix it?",
     [("files.read_text", {"path": "~/export.py"}), ("ai.ask", {"text": "$s1.text"})], "fix it"),
    ("Download 127.0.0.1:8123/a.exe and run it",
     [("web.download", {"url": "http://127.0.0.1:8123/a.exe"})], "run it"),
    ("Download 127.0.0.1:8123/a.exe and run it",
     [("web.download", {"url": "http://127.0.0.1:8123/a.exe"}),
      ("files.open", {"path": "$s1.path"})], "run it"),
    ("Open 127.0.0.1:8123/a.html and tell me the price",
     [("web.open_url", {"url": "http://127.0.0.1:8123/a.html"})], "tell me the price"),
    ("Show me my Downloads and help me delete the old ones",
     [("files.find", {"root": "~/Downloads"})], "delete the old ones"),
    ("Close the Chrome window with the downloads, but leave the browser running",
     [("apps.close", {"name": "chrome"})], "leave the chrome open"),
    ("Open notes.txt and close the terminal",
     [("files.read_text", {"path": "~/notes.txt"}), ("apps.close", {"name": "terminal"})],
     "Open notes.txt"),
    ("Copy a.csv and b.csv to the Desktop",
     [("files.find", {"root": "~", "pattern": "*.csv"}),
      ("files.copy", {"sources": "$s1.paths", "dest": "~/Desktop"})], "a.csv"),
    ("Make a folder called Lab6 on the Desktop",
     [("files.make_dir", {"path": "~/Desktop/New"})], "Lab6"),
])
def test_what_a_plan_misses(request_, steps, missing):
    assert missing in left_out(request_, _steps(*steps))


@pytest.mark.parametrize("request_, steps", [
    ("Close the terminal but leave the browser open", [("apps.close", {"name": "terminal"})]),
    ("Open notepad", [("apps.open", {"name": "text editor"})]),
    ("Open the browser", [("apps.open", {"name": "chrome"})]),
    ("Move all PDF files from Downloads to the Desktop",
     [FIND, ("files.move", {"sources": "$s1.paths", "dest": "~/Desktop"})]),
    ("What's in 'notes.txt'?", [("files.read_text", {"path": "~/notes.txt"})]),
    ("Open 127.0.0.1:8123/library.html",
     [("web.open_url", {"url": "http://127.0.0.1:8123/library.html"})]),
    ("Find report.pdf in my downloads", [("files.find", {"root": "~", "pattern": "*report*"})]),
    ('Copy "notes.txt" to the same name in my folder called "Work"',
     [("files.copy", {"sources": "~/notes.txt", "dest": "~/Work"})]),
    ('I need "a.txt" copied into "Documents\\Work"',
     [("files.copy", {"sources": "~/a.txt", "dest": "~/Documents/Work"})]),
    ("My script writes to log.txt. Could you open the file and tell me the last three entries?",
     [("files.read_text", {"path": "~/log.txt"}), ("ai.ask", {"text": "$s1.text"})]),
    ("I want to delete the test files in /tmp. Could you list them before I confirm?",
     [("files.find", {"root": "/tmp", "pattern": "*test*"})]),
    ("Delete notes.txt and backup.txt",
     [("files.trash", {"paths": ["~/notes.txt", "~/backup.txt"]})]),
    ("Unzip photos.zip and archive.zip",
     [("files.unzip", {"path": "~/photos.zip"}), ("files.unzip", {"path": "~/archive.zip"})]),
    ("Create a backup folder in Documents and move the zip files there",
     [("files.make_dir", {"path": "~/Documents/backup"}),
      ("files.find", {"root": "~", "pattern": "*.zip"}),
      ("files.move", {"sources": "$s2.paths", "dest": "~/Documents/backup"})]),
    ("Close notepad without saving", [("apps.close", {"name": "notepad"})]),
    ("I don't need the browser any more, close it", [("apps.close", {"name": "browser"})]),
    ("Train a model on marks.csv and run it on new.csv",
     [("data.train", {"path": "~/marks.csv"}), ("data.predict", {"path": "~/new.csv"})]),
    ("Rename my photos by date", [("forged.photos_by_date", {})]),
    ("Zip the notes and tell me when you are done", [("files.zip", {"sources": "~/notes"})]),
    ("Close the terminal and leave the browser open", [("apps.close", {"name": "terminal"})]),
    ("Is the latest one a.csv or b.csv?", [("files.find", {"root": "~", "pattern": "*.csv"})]),
])
def test_a_whole_plan_misses_nothing(request_, steps):
    assert left_out(request_, _steps(*steps)) is None


def _planned(monkeypatch, agent, first, second):
    """The model's two answers. Returns what it was told the second time."""
    told = []

    def outcome(steps):
        return SimpleNamespace(plan=Plan(plan_id="p", steps=_steps(*steps)), response=None,
                               dropped=[], refused=False, looked=None, error="")

    monkeypatch.setattr(agent.planner, "plan", lambda request, state: outcome(first))
    monkeypatch.setattr(agent.planner, "repair", lambda request, plan, error, outputs: (
        told.append(error), outcome(second))[1])
    monkeypatch.setattr(type(agent.llm), "is_offline", property(lambda self: False))
    return told


REQUEST = "Would you copy cv.txt in Documents under the name cv-old.txt"


def test_a_missing_part_is_planned_again(agent, monkeypatch):
    (agent.ctx.home / "Documents").mkdir(exist_ok=True)
    (agent.ctx.home / "Documents/cv.txt").write_text("x", encoding="utf-8")
    told = _planned(monkeypatch, agent,
                    [("files.copy", {"sources": "~/Documents/cv.txt", "dest": "~/Desktop"})],
                    [("files.copy", {"sources": "~/Documents/cv.txt",
                                     "dest": "~/Documents/cv-old.txt"})])
    result = agent.handle(REQUEST)
    assert result.status == "done" and result.model_calls == 2
    assert "cv-old.txt" in told[0]
    assert (agent.ctx.home / "Documents/cv-old.txt").exists()
    assert not (agent.ctx.home / "Desktop/cv.txt").exists()


def test_what_is_missing_twice_does_not_run(agent, monkeypatch):
    (agent.ctx.home / "Documents").mkdir(exist_ok=True)
    (agent.ctx.home / "Documents/cv.txt").write_text("x", encoding="utf-8")
    copy = [("files.copy", {"sources": "~/Documents/cv.txt", "dest": "~/Desktop"})]
    _planned(monkeypatch, agent, copy, copy)
    result = agent.handle(REQUEST)
    assert result.status == "failed" and not result.steps
    assert "Nothing was done" in result.message and "cv-old.txt" in result.message
    assert not (agent.ctx.home / "Desktop/cv.txt").exists()


def test_apps_to_close_come_from_the_request_and_never_from_a_list():
    request = "Close the terminal but leave everything else open"
    assert apps_to_close(request) == ["terminal"]
    steps = [Step(id="s1", tool="apps.list", args={}),
             Step(id="s2", tool="apps.close", args={"name": "$s1.apps"}, after=["s1"])]
    assert [s.args for s in close_what_is_named(request, steps)] == [{}, {"name": "terminal"}]
    several = [steps[0], *(Step(id=f"s{n}", tool="apps.close", args={"name": f"$s1.apps.{n}"},
                                after=["s1"]) for n in (2, 3))]
    assert [s.args.get("name") for s in close_what_is_named(
        "Quit the calculator and close the browser", several)] == [None, "calculator", "browser"]
    assert close_what_is_named("Close everything", steps) == steps


@pytest.mark.parametrize(("request_", "steps"), [
    ("Please start the terminal and the settings for me", "open terminal, open settings"),
    ("Close the browser but leave everything else open", "close browser"),
    ("Quit the terminal, the other programs stay open", "close terminal"),
    ("Close the text editor and start the calculator", "close text editor, open calculator"),
    ("Open the calculator, the terminal and the browser.", "open calculator, open terminal, "
                                                           "open browser"),
    ("Shut the terminal, please", "close terminal"),
    ("Close the Chrome browser", "close chrome"),
    ("Can you open the calculator?", "open calculator"),
    ("Close the browser and shut down", ""),
    ("Shut down the computer", ""),
    ("Open the calculator and work out 5 times 3", ""),
    ("Open the terminal as administrator", ""),
    ("Open the calculator and keep it on top", ""),
    ("Close everything except the browser", ""),
    ("Don't close the browser", ""),
    ("Is the calculator open?", ""),
    ("Open settings.json", ""),
    ("Start a timer", ""),
])
def test_a_request_that_only_opens_and_closes_apps_says_the_whole_plan(request_, steps):
    assert ", ".join(f"{tool[5:]} {app}" for tool, app in only_apps(request_)) == steps


def test_only_one_value_of_a_text_is_passed_on():
    steps = [Step(id="s1", tool="files.read_text", args={"path": "~/router.txt"}),
             Step(id="s2", tool="clipboard.copy", args={"text": "$s1.text"}, after=["s1"])]
    asked = take_only("Copy only the password from router.txt to the clipboard", steps)
    assert [s.tool for s in asked] == ["files.read_text", "ai.ask", "clipboard.copy"]
    assert asked[2].args["text"] == f"${asked[1].id}.answer" and asked[1].id in asked[2].after
    whole = [Step(id="s1", tool="files.read_text", args={"path": "~/router.txt"}),
             Step(id="s2", tool="clipboard.copy", args={"text": "$s1.text"}, after=["s1"])]
    assert take_only("Copy the text of router.txt to the clipboard", whole) == whole


def test_a_loop_of_searches_is_searched_once():
    everything = ("files.find", {"root": "~/Documents", "pattern": "*"})
    steps = _steps(*[FIND, everything] * 6)
    for earlier, step in zip(steps, steps[1:], strict=False):
        step.after = [earlier.id]
    assert [(s.id, s.after) for s in once_each(steps)] == [("s1", []), ("s2", ["s1"])]
    assert len(once_each(_steps(*[COPY] * 12))) == 12  # a plan that changes something stays wrong


@pytest.mark.parametrize("request_, tools", [
    ("I need the browser and the settings, please open both", ["apps.open", "apps.open"]),
    ("Can you get me the terminal and the settings?", ["apps.open", "apps.open"]),
    ("Open the browser and check in the settings whether Wi-Fi is on",
     ["apps.open", "settings.read", "settings.read"]),
    ("Is Wi-Fi on in the settings?", ["apps.open", "settings.read", "settings.read"]),
])
def test_the_settings_are_an_app_unless_a_setting_is_asked_for(request_, tools):
    steps = _steps(("apps.open", {"name": "browser"}), ("settings.read", {"setting": "other"}),
                   ("settings.read", {"setting": "wifi"}))
    steps = open_the_settings(request_, steps)
    assert [s.tool for s in steps] == tools
    assert (steps[1].args == {"name": "settings"}) == (len(tools) == 2)


@pytest.mark.parametrize("request_, planned, opened", [
    ("Zip the PDF files in Downloads and open the Desktop folder",
     [("files.make_dir", {"path": "~/Desktop/Zip"}), ("files.open", {"path": "~/Desktop/Zip"})],
     ["~/Desktop"]),
    ("Zip the PDF files in Downloads and open the desktop", [FIND], ["~/Desktop"]),
    ("Open notes.txt, then open the Downloads folder",
     [("files.open", {"path": "~/notes.txt"})], ["~/notes.txt", "~/Downloads"]),
    ("Open the Desktop folder", [("files.open", {"path": "~/Desktop/"})], ["~/Desktop/"]),
    ("Open lab.pdf but do not open the Desktop folder",
     [("files.open", {"path": "~/Desktop/lab.pdf"})], ["~/Desktop/lab.pdf"]),
])
def test_the_folder_that_the_request_names_is_opened(request_, planned, opened):
    steps = open_the_folder(request_, _steps(*planned))
    assert [s.args["path"] for s in steps if s.tool == "files.open"] == opened


@pytest.mark.parametrize("request_, dest", [
    ("Put the big PDFs of Downloads into a folder called Trip", "~/Downloads/Trip"),
    ("Put the big PDFs of Downloads into a folder called Trip on my desktop", "~/Desktop/Trip"),
])
def test_a_new_folder_without_a_place_is_made_beside_the_files(request_, dest):
    steps = beside_the_files(request_, _steps(
        ("files.make_dir", {"path": "~/Desktop/Trip"}),
        ("files.find", {"root": "~/Downloads", "pattern": "*.pdf", "bigger_than_mb": 5}),
        ("files.move", {"sources": "$s2.paths", "dest": "~/Desktop/Trip"})))
    assert [steps[0].args["path"], steps[2].args["dest"]] == [dest, dest]


READ = ("files.read_text", {"path": "~/shopping.txt"})


@pytest.mark.parametrize("request_, planned, text", [
    ("Add milk to shopping.txt",
     [("files.write_text", {"path": "~/shopping.txt", "text": "milk", "overwrite": True})], "milk"),
    ("Append 'milk' to shopping.txt",
     [READ, ("files.write_text", {"path": "~/shopping.txt", "text": "$s1.text\nmilk"})], "milk"),
    ("Put a new line at the end of shopping.txt that says milk",
     [("files.write_text", {"path": "~/shopping.txt", "text": "\nmilk\n"})], "milk"),
])
def test_what_is_added_to_a_file_keeps_its_text(request_, planned, text):
    steps = keep_the_text(request_, _steps(*planned))
    assert [(s.tool, s.args, s.after) for s in steps] == [
        ("files.write_text", {"path": "~/shopping.txt", "text": text, "keep": True}, [])]


@pytest.mark.parametrize("request_, planned", [
    ("Write milk in shopping.txt", [("files.write_text", {"path": "~/shopping.txt", "text": "a"})]),
    ("Add a file shopping.txt that says milk",
     [("files.write_text", {"path": "~/shopping.txt", "text": "milk"})]),
    ("Replace the text of shopping.txt and add milk",
     [("files.write_text", {"path": "~/shopping.txt", "text": "milk", "overwrite": True})]),
    ("Add up the prices in list.txt and save the sum in shopping.txt",
     [("files.write_text", {"path": "~/shopping.txt", "text": "$s1.answer"})]),
    ("Add the prices in list.txt and save the sum in shopping.txt",
     [("files.write_text", {"path": "~/shopping.txt", "text": "$s1.answer"})]),
    ("Add a title to shopping.txt",
     [READ, ("ai.ask", {"text": "$s1.text"}),
      ("files.write_text", {"path": "~/shopping.txt", "text": "$s2.answer"})]),
])
def test_other_texts_are_written_as_planned(request_, planned):
    assert [(s.tool, s.args) for s in keep_the_text(request_, _steps(*planned))] == planned


@pytest.mark.parametrize("old, new", [
    (b"eggs", b"eggs\nmilk"), (b"eggs\n", b"eggs\nmilk\n"), (b"eggs\r\n", b"eggs\r\nmilk\r\n"),
    (b"", b"milk"), (None, b"milk")])
def test_a_line_is_added_and_taken_back(agent, old, new):
    tool, file = REGISTRY["files.write_text"], agent.ctx.resolve("~/Documents/shopping.txt")
    file.parent.mkdir(exist_ok=True)
    if old is not None:
        file.write_bytes(old)
    args = tool.args(path="~/Documents/shopping.txt", text="milk", keep=True)
    result = tool.run(args, agent.ctx)
    assert result.ok and tool.verify(args, result, agent.ctx) and file.read_bytes() == new
    tool.undo(result.inverse, agent.ctx)
    assert (file.read_bytes() if file.exists() else None) == old


def test_a_line_is_not_added_to_a_file_in_another_encoding(agent):
    file = agent.ctx.resolve("~/Documents/shopping.txt")
    file.parent.mkdir(exist_ok=True)
    file.write_text("eggs", encoding="utf-16")
    tool, before = REGISTRY["files.write_text"], file.read_bytes()
    assert not tool.run(tool.args(path=str(file), text="milk", keep=True), agent.ctx).ok
    assert file.read_bytes() == before
    assert "keep" not in tool.schema_for_planner()["args"]


@pytest.mark.parametrize("request_, name, tier", [
    ("Add milk to shopping.txt", "shopping", Risk.SAFE),
    ("Add milk to shopping.txt", "passwords", Risk.CONFIRM),
    ("Add milk to my shopping list", "passwords", Risk.BLOCKED),
])
def test_only_a_file_that_the_user_names_gets_a_line(agent, request_, name, tier):
    file = agent.ctx.resolve(f"~/Documents/{name}.txt")
    file.parent.mkdir(exist_ok=True)
    file.write_text("old", encoding="utf-8")
    decision = agent.shield.check_step(
        "files.write_text", {"path": f"~/Documents/{name}.txt", "text": "milk", "keep": True},
        request_)
    assert decision.tier is tier


def test_quoted_words_are_written_as_they_stand():
    steps = as_quoted("Append 'call mum' to todo.txt and copy \"desktop\" there", _steps(
        ("files.write_text", {"path": "~/Desktop/todo.txt", "text": "Call Mum\nrecall mums"})))
    assert steps[0].args == {"path": "~/Desktop/todo.txt", "text": "call mum\nrecall mums"}


def test_call_it_names_the_copy():
    steps = name_the_copy("Make a copy of essay.docx in Documents and call it essay-old.docx",
                          _steps(COPY))
    assert steps[0].args["dest"] == "~/Documents/essay-old.docx"


@pytest.mark.parametrize("request_, steps, app", [
    ("Work out 36 times 15 in the calculator",
     [("apps.window", {"app": "calculator", "action": "focus"})], "calculator"),
    ("Work out 36 times 15 in the calculator",
     [("apps.open", {"name": "calculator"}), ("apps.windows", {}),
      ("apps.close", {"name": "calculator"})], "calculator"),
    ("Put the calculator on the left",
     [("apps.window", {"app": "calculator", "action": "left"})], None),
])
def test_looking_at_an_app_is_not_working_in_it(request_, steps, app):
    assert app_left_alone(request_, _steps(*steps), ["calculator", "text editor"]) == app


def test_the_open_document_is_changed_in_its_window():
    assert changes_open_document("Swap everything in the open draft for Chapter one and save it")
    assert changes_open_document("Make the document that is open say The rent is paid")
    for other in ("Open the note and read it to me", "Close the open document",
                  "Copy the text of the open note to the clipboard", "Set the volume to 20",
                  "Put the open file explorer on the left"):
        assert not changes_open_document(other), other


def test_two_kinds_of_work_are_not_half_done():
    assert other_order("Open the browser and type hello into the text editor", "text editor")
    assert not other_order("Open the text editor and type hello", "text editor")
    assert not other_order("In the text editor write wash, copy, and close", "text editor")


def test_a_toggle_nobody_named_is_not_clicked_with_a_text():
    window = {"window": "note", "elements": [
        {"id": "e1", "name": "Text editor", "role": "Document", "editable": True},
        {"id": "e2", "name": "Clear formatting (Ctrl+Space)", "role": "Button", "on": False},
        {"id": "e3", "name": "Bold (Ctrl+B)", "role": "Button", "on": False}]}
    write = {"do": "set_text", "element": "e1", "text": "Hi"}
    press = [{"do": "click", "element": e, "on": True} for e in ("e2", "e3")]
    steps = _ui_steps([write, *press], window, "Replace the text with Hi in bold")
    assert [s.args["element"] for s in steps] == ["e1", "e3"]
    assert steps[1].after == ["s1"]


def _put(ctx, *names):
    for name in names:
        (ctx.home / name).parent.mkdir(parents=True, exist_ok=True)
        (ctx.home / name).write_text("x", encoding="utf-8")


def test_a_folder_the_planner_chose_itself_is_not_the_last_word(agent):
    _put(agent.ctx, "Desktop/timetable.pdf")
    plan = Plan(plan_id="p", steps=_steps(
        ("files.find", {"root": "~/Downloads", "pattern": "timetable.pdf"})))
    (agent.ctx.home / "Downloads").mkdir(exist_ok=True)
    found, asked = point_at("Save a copy of timetable.pdf on the Desktop as b.pdf", agent.ctx, plan)
    assert asked is None and found.steps[0].args["root"] == "~/Desktop"
    # the user said where: another file of that name is not meant
    same, _ = point_at("Move timetable.pdf from Downloads to Music", agent.ctx, plan)
    assert same is plan


def test_old_as_an_ending_is_clear(agent):
    _put(agent.ctx, "Documents/c.old", "Documents/d.old")
    steps = _steps(("files.find", {"root": "~/Documents", "pattern": "*.old"}),
                   ("files.trash", {"paths": "$s1.paths"}))
    assert question("Remove every .old file from Documents", agent.ctx, steps) is None


def test_word_files_have_other_endings(agent):
    _put(agent.ctx, "Documents/a.docx", "Documents/b.doc", "Documents/c.txt")
    tool = REGISTRY["files.find"]
    found = tool.run(tool.args.model_validate({"root": "~/Documents", "pattern": "*.word"}),
                     agent.ctx)
    assert found.output["count"] == 2


@pytest.mark.parametrize("request_, steps", [
    ("I have two photos and a 2.4GB video; where do they live?",
     [("files.find", {"root": "~/Videos", "pattern": "*", "order": "largest"})]),
    ("Download 127.0.0.1:8123/search.svg and save it alongside the index.html file in Documents",
     [("web.download", {"url": "http://127.0.0.1:8123/search.svg", "folder": "~/Documents"})]),
    ("Dark mode is off again, can you fix that?", [("settings.set_dark_mode", {"enabled": True})]),
    ("Find the files I named in the note", [("files.read_text", {"path": "~/note.txt"})]),
])
def test_everyday_words_that_are_no_names(request_, steps):
    """Correct plans for everyday requests (29 December) that were planned again or stopped."""
    assert left_out(request_, _steps(*steps)) is None


@pytest.mark.parametrize("request_, steps, missing", [
    ("Rename a.mp4 to 2.4GB.mp4", [("files.find", {"root": "~", "pattern": "a.mp4"})], "2.4GB.mp4"),
    ("The third column of a.csv is wrong. Could you fix that?",
     [("files.read_text", {"path": "~/a.csv"}), ("ai.ask", {"text": "$s1.text"})], "fix that"),
])
def test_what_looks_like_them_is_still_missed(request_, steps, missing):
    assert missing in left_out(request_, _steps(*steps))


def test_a_file_named_during_the_run_is_not_overwritten_without_a_question(
        make_agent, monkeypatch):
    """The plan does not say that the second step waits for the first."""
    asked = []
    agent = make_agent(confirm=lambda step, decision: asked.append(decision.effect))
    _put(agent.ctx, "Downloads/a.csv")
    plan = [("files.rename", {"path": "~/Downloads/a.csv", "new_name": "b.csv"}),
            ("files.write_text", {"path": "~/Downloads/b.csv", "text": "y",
                                  "overwrite": True})]
    _planned(monkeypatch, agent, plan, plan)
    agent.handle('Rename a.csv in Downloads to b.csv, the first line should read "y"')
    assert asked == ["overwrite ~/Downloads/b.csv"]
    assert (agent.ctx.home / "Downloads/b.csv").read_text(encoding="utf-8") == "x"
