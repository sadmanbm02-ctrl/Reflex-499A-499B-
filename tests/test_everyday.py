"""Everyday sentences run without a model (reflex/everyday.py), and only those."""

import os
import shutil
import sys
import time
from types import SimpleNamespace

import pytest

from reflex.memory.builtin_skills import seed_builtin_skills
from reflex.memory.skills import Skill, normalize_request
from reflex.tools.registry import REGISTRY

SAYS = {  # what is said -> the tool that runs, and its arguments
    "Turn the sound off": ("settings.mute", {"muted": True}),
    "could you switch on the speakers, please?": ("settings.mute", {"muted": False}),
    "volume 35": ("settings.set_volume", {"level": 35}),
    "Turn the volume down to 20 percent.": ("settings.set_volume", {"level": 20}),
    "full volume": ("settings.set_volume", {"level": 100}),
    "make it louder": ("settings.step", {"setting": "volume", "by": 10}),
    "lower the volume by 15%": ("settings.step", {"setting": "volume", "by": -15}),
    "set the screen brightness to 40%": ("settings.set_brightness", {"level": 40}),
    "dim the screen": ("settings.step", {"setting": "brightness", "by": -10}),
    "how bright is my screen": ("settings.read", {"setting": "brightness"}),
    "switch to the dark theme": ("settings.set_dark_mode", {"enabled": True}),
    "turn light mode on": ("settings.set_dark_mode", {"enabled": False}),
    "turn wi-fi off": ("settings.set_wifi", {"enabled": False}),
    "enable bluetooth": ("settings.set_bluetooth", {"enabled": True}),
    "is the wifi on?": ("settings.read", {"setting": "wifi"}),
    "turn on battery saver": ("settings.set_power_mode", {"mode": "saver"}),
    "how much battery is left?": ("power.battery", {}),
    "lock my laptop": ("power.lock", {}),
    "What time is it?": ("info.clock", {}),
    "tell me what time it is": ("info.clock", {}),
    "how much disk space do I have left": ("info.system", {}),
    "show me what is eating all my memory": (
        "info.top_processes", {"sort": "memory", "n": 5}),
    "which programs are running right now": ("apps.list", {}),
    "hey Reflex, open the calculator": ("apps.open", {"name": "calculator"}),
    "launch VS Code": ("apps.open", {"name": "VS Code"}),
    "open the downloads folder": ("files.open", {"path": "~/Downloads"}),
    "go to youtube": ("web.open_url", {"url": "youtube.com"}),
    "open github.com/python": ("web.open_url", {"url": "github.com/python"}),
    "search the web for cheap flights": ("web.search", {"query": "cheap flights"}),
    "remind me in half an hour to Call Mom": (
        "notify.timer", {"when": "30 minutes", "message": "Call Mom"}),
    "set a 10-minute timer": ("notify.timer", {"when": "10 minute", "message": "Time is up"}),
    "wake me up at 6:30 am": ("notify.timer", {"when": "6:30 am", "message": "Wake up"}),
}

# Something else, or more, than a built-in skill does.
NOT_THESE = [
    "mute chrome", "don't mute the sound", "mute the sound for 10 minutes",
    "turn off the wifi in 10 minutes", "turn the sound off and play music",
    "set the volume of spotify to 30%", "how do I take a screenshot", "turn off the lights",
    "what is the volume of a sphere", "what time is it in London", "what is the date of Easter",
    "what is using my fan", "remind me every day at 7 am to run",
    "remind me to call mom tomorrow at 5 pm", "remind me to buy milk and eggs at 5 pm",
    "set a timer for 1 hour and 30 minutes", "open the report", "open report.pdf",
    "open my calculator", "open notepad and type hello", "restart the router", "close it",
    "open the downloads folder and delete the zip files", "search the web for cats, then save it",
    "search my documents for the invoice", "sleep for 10 seconds", "what is running on port 8080",
]


@pytest.mark.parametrize("request_", SAYS)
def test_the_first_time_needs_no_model(agent, home, request_):
    res = agent.handle(request_)
    assert (res.success, res.rung, res.model_calls) == (True, "R0", 0), (res.status, res.message)
    step, = res.plan.steps
    tool, args = SAYS[request_]
    assert step.tool == tool
    kind = REGISTRY[tool].args  # "40" and 40 are the same level
    assert kind(**step.args).model_dump() == kind(**args).model_dump()


@pytest.mark.parametrize("request_", NOT_THESE)
def test_what_means_something_else_goes_to_the_planner(agent, request_):
    from reflex.everyday import everyday

    found, _ = agent.skills.match(request_, "windows",
                                  everyday=lambda: everyday(request_, agent.ctx, agent.skills))
    assert found is None, (found.skill.name, found.values)


def test_shutting_down_is_still_asked_about(make_agent):
    asked = []
    agent = make_agent(confirm=lambda step, decision: asked.append(step.tool) or False)
    for request, tool in [("turn off my pc", "power.shut_down"), ("reboot", "power.restart"),
                          ("put my laptop to sleep", "power.sleep"),
                          ("close the calculator", "apps.close")]:
        agent.ctx.adapter._update(running_apps=["calculator"])
        res = agent.handle(request)
        assert (res.status, res.rung, asked[-1:]) == ("declined", "R0", [tool]), (request, res)


def test_louder_and_darker_can_be_undone(agent):
    adapter = agent.ctx.adapter
    adapter.set_volume(95)
    assert agent.handle("louder").success and adapter.get_volume() == 100
    assert agent.handle("can you undo that, please?").success and adapter.get_volume() == 95
    adapter.set_muted(True)
    step = REGISTRY["settings.step"]
    said = step.run(step.args(setting="volume", by=5), agent.ctx).message
    assert said == "volume 95% -> 100%, but the sound is muted"
    adapter.set_brightness(12)
    agent.handle("darker")
    assert adapter.get_brightness() == 5  # a black screen would hide how to undo it
    agent.handle("undo the last change")
    assert adapter.get_brightness() == 12


def test_polite_words_do_not_matter():
    for said, meant in {
            "Hey Reflex, could you please mute the sound?": "mute the sound",
            "ok reflex: mute the sound, thank you very much!": "mute the sound",
            "please mute the sound please": "mute the sound", "please": "please",
            "Reflex": "Reflex", "can you please": "please",
            "write a note that says thank you": "write a note that says thank you",
            "open reflex-notes.txt": "open reflex-notes.txt",
            'type "yes please"': 'type "yes please"'}.items():
        assert normalize_request(said) == meant


def test_a_learned_skill_is_found_when_asked_politely(agent, home):
    move = "make a folder called {} on the Desktop and move every {} from Downloads into it"
    (home / "Downloads" / "bill.txt").write_text("42")
    assert agent.handle(move.format("Tax", "PDF")).rung == "R1"
    res = agent.handle(f"Could you {move.format('Bills', 'TXT')}, please?")
    assert (res.success, res.rung) == (True, "R0"), res.message
    assert (home / "Desktop" / "Bills").is_dir()


def test_a_typing_mistake_is_forgiven_and_another_subject_is_not(agent):
    match = agent.skills.match
    assert match("what is useing my memroy", "linux")[0].skill.name == "ram_usage"
    assert match("what is using my fan", "linux")[0] is None


def test_an_older_database_gets_the_new_words_and_keeps_its_counts(agent):
    store = agent.skills
    old = store.get("mute")
    old.triggers, old.runs = ["mute"], 7
    store.save(old)
    store.delete("clock")
    store.save(Skill("clock", ["my morning"], {}, [
        {"id": "s1", "tool": "apps.open", "args": {"name": "firefox"}, "after": []}],
        ["windows", "linux"], "active"))
    seed_builtin_skills(store)
    assert store.get("mute").runs == 7 and "mute the volume" in store.get("mute").triggers
    assert store.get("clock").triggers == ["my morning"]  # the user's own skill of that name
    assert agent.handle("what time is it").rung != "R0"


@pytest.mark.skipif(sys.platform != "win32", reason="the Start menu of Windows")
def test_the_start_menu_is_looked_through_once(monkeypatch, tmp_path):
    from reflex.adapters import windows

    looks = []

    def look():
        looks.append(1)
        windows._apps.cache_clear()
        return {"photos": "P!App", "microsoft teams": "T!App", "git bash": "B"}

    monkeypatch.setattr(windows, "_look", look)
    monkeypatch.setattr(windows, "APPS", tmp_path / "apps.json")
    windows._apps.cache_clear()
    windows.start_menu.cache_clear()
    pc = windows.WindowsAdapter()
    assert pc.has_app("Photos") and pc.has_app("teams") and not pc.has_app("bash")
    assert not pc.has_app("the report") and len(looks) == 1
    assert windows.start_menu("teams") == ("T!App", "microsoft teams") and len(looks) == 1
    assert windows.start_menu("bash") == ("B", "git bash") and len(looks) == 2
    with pytest.raises(windows.NotSupported):
        windows.start_menu("the report")
    (tmp_path / "apps.json").write_text('{"photos": "P!App"}', encoding="utf-8")
    windows._apps.cache_clear()
    assert pc.has_app("photos") and not pc.has_app("teams")  # and nobody looks again for a "no"
    windows._apps.cache_clear()
    windows.start_menu.cache_clear()


@pytest.mark.skipif(sys.platform != "win32", reason="the Start menu of Windows")
def test_an_app_that_moved_or_is_gone_since_the_last_look(monkeypatch, tmp_path):
    import comtypes.client

    from reflex.adapters import windows

    there, started = {"Photos": "New!App", "Uninstall Chess": "Away!App"}, []

    def start(target, cwd=None):
        started.append(target)
        if target.partition("\\")[2] not in there.values():
            raise FileNotFoundError(2, "The system cannot find the file specified")

    menu = SimpleNamespace(NameSpace=lambda _: SimpleNamespace(
        Items=lambda: [SimpleNamespace(Name=n, Path=i) for n, i in there.items()]))
    monkeypatch.setattr(comtypes.client, "CreateObject", lambda *a, **k: menu)
    monkeypatch.setattr(windows.os, "startfile", start)
    monkeypatch.setattr(windows, "APPS", tmp_path / "apps.json")
    windows.APPS.write_text('{"photos": "Old!App", "notes": "Gone!App"}', encoding="utf-8")
    windows._apps.cache_clear()
    windows.start_menu.cache_clear()
    pc = windows.WindowsAdapter()
    try:
        assert pc.has_app("notes") and pc.open_app("photos") == {"app": "photos"}
        assert started[-1] == "shell:AppsFolder\\New!App" and "Old!App" in started[-2]
        assert "Old" not in windows.APPS.read_text(encoding="utf-8")
        with pytest.raises(windows.NotSupported, match="Could not find an app called 'notes'"):
            pc.open_app("notes")
        assert not pc.has_app("notes")
        with pytest.raises(windows.NotSupported):  # never "uninstall chess" instead
            pc.open_app("chess")
        assert pc.open_app("uninstall chess") == {"app": "uninstall chess"}
    finally:
        windows._apps.cache_clear()
        windows.start_menu.cache_clear()


@pytest.mark.skipif(sys.platform != "win32", reason="Windows starts programs by name")
def test_a_file_in_the_current_folder_is_not_taken_for_an_app(tmp_path, monkeypatch):
    from reflex.adapters import windows

    (tmp_path / "zzapp.bat").write_text("@echo x> ran.txt\r\n@exit\r\n", encoding="ascii")
    shutil.copy(os.path.join(windows._SYSTEM, "whoami.exe"), tmp_path / "powershell.exe")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(windows, "_look", dict)
    monkeypatch.setattr(windows, "_apps", dict)
    with pytest.raises(windows.NotSupported):
        windows.WindowsAdapter().open_app("zzapp")
    assert windows.run_cmd(["powershell", "-NoProfile", "-Command", "'real'"]).strip() == "real"
    time.sleep(0.5)  # a started .bat would need a moment
    assert not (tmp_path / "ran.txt").exists()


def test_an_app_that_stays_open_is_not_closed_twice(make_agent, monkeypatch):
    asked = []
    app = make_agent(confirm=lambda step, decision: asked.append(step.tool) or True)
    app.handle("open the calculator")
    monkeypatch.setattr("reflex.tools.apps._becomes", lambda running, args, ctx: running)
    result = app.handle("close the calculator")
    assert (result.status, result.rung, result.model_calls) == ("failed", "R0", 0)
    assert "calculator is still open" in result.message and asked == ["apps.close"]


def test_what_cannot_work_is_said_at_once_and_nobody_is_asked(make_agent):
    asked = []
    app = make_agent(confirm=lambda step, decision: asked.append(step.tool) or True)
    result = app.handle("please close the calculator")
    assert (result.status, result.rung, result.model_calls) == ("failed", "R0", 0)
    assert "calculator is not running" in result.message and not asked and not result.warnings
    app.handle("open the calculator")
    assert app.handle("close the calculator").status == "done" and asked == ["apps.close"]


@pytest.mark.parametrize("request_, tools", [
    ("mute the sound and open the calculator", ["settings.mute", "apps.open"]),
    ("Open calculator and notepad, and turn on dark mode, please",
     ["apps.open", "apps.open", "settings.set_dark_mode"]),
    ("turn off the wifi and bluetooth", ["settings.set_wifi", "settings.set_bluetooth"]),
    ("set the volume to 30 and brightness to 50",
     ["settings.set_volume", "settings.set_brightness"]),
    ("take a screenshot then remind me in 5 minutes to call mom",
     ["screen.capture", "notify.timer"]),
    ("set a timer for 10 minutes and open youtube.com", ["notify.timer", "web.open_url"]),
])
def test_several_everyday_things_in_one_sentence_need_no_model(agent, request_, tools):
    result = agent.handle(request_)
    assert (result.status, result.rung, result.model_calls) == ("done", "R0", 0), result.message
    assert [s.tool for s in result.plan.steps] == tools
    assert not [s.name for s in agent.skills.all() if " + " in s.name], "nothing new to keep"


@pytest.mark.parametrize("request_, there, moved", [
    ("Move every PDF from Downloads into a folder called Papers", "Downloads/Papers", 4),
    ("please move all my pdf files from the downloads folder to documents/Study",
     "Documents/Study", 4),
    ("copy the photos in Downloads to Pictures", "Pictures", 1),
    ("put all PDFs and photos from Downloads into a new folder named Term 5 on the Desktop",
     "Desktop/Term 5", 5),
    ("move all files from Downloads to the Old stuff folder", "Documents/Old stuff", 5),
    ("move all pdfs from Downloads to Documents and open the documents folder", "Documents", 5),
    ("turn on dark mode and move all pdfs from Downloads to Documents/New and open it",
     "Documents/New", 4),
])
def test_files_of_a_kind_go_to_another_folder_without_a_model(agent, home, request_, there, moved):
    for folder in ("Pictures", "Documents/Old stuff"):
        (home / folder).mkdir()
    before = sorted(f.name for f in (home / "Downloads").iterdir())
    result = agent.handle(request_)
    assert (result.status, result.rung, result.model_calls) == ("done", "R0", 0), result.message
    assert len([f for f in (home / there).iterdir() if f.suffix in (".pdf", ".jpg")]) == moved
    assert (home / "Downloads" / "photo.jpg").exists() == ("photos from" not in request_
                                                           and "all files" not in request_)
    if "open it" in request_:
        assert result.plan.steps[-1].args == {"path": "~/Documents/New"}
    assert agent.handle("undo").status == "undone"
    assert sorted(f.name for f in (home / "Downloads").iterdir() if f.is_file()) == before


def test_nothing_to_move_is_said_at_once_and_a_learned_skill_keeps_its_place(agent, home):
    from reflex.memory.skills import Skill

    steps = [{"id": "s1", "tool": "files.make_dir", "args": {"path": "~/Desktop/New"}},
             {"id": "s2", "tool": "files.find", "args": {"root": "{a}", "pattern": "*.{kind}"}},
             {"id": "s3", "tool": "files.move", "after": ["s1", "s2"],
              "args": {"sources": "$s2.paths", "dest": "~/Desktop/New"}}]
    agent.skills.save(Skill("tidy", ["tidy the {kind} things of {a}"], {"kind": "word", "a": "str"},
                            steps, ["windows", "linux"], "active"))
    for request_ in ("move all videos from Downloads to Documents",
                     "tidy the mp4 things of Downloads"):
        result = agent.handle(request_)
        assert (result.status, result.rung, result.model_calls) == ("failed", "R0", 0)
        assert result.message.startswith("found 0 file(s) matching *.mp4")
        assert result.message.endswith("so there was nothing to do")
    assert agent.skills.get("tidy").failures == 0 and not (home / "Desktop/New").exists()
    assert agent.handle("tidy the word things of Downloads").rung != "R0"  # "*.word" is no kind


def test_copying_all_again_does_not_copy_the_copies(agent, home):
    from reflex.tools.files import MoveArgs, copy

    some = ["~/Downloads/l1.pdf", "~/Downloads/l2.pdf"]
    copy(MoveArgs(sources=some, dest="~/Downloads/New"), agent.ctx)
    again = copy(MoveArgs(sources=[*some, "~/Downloads/New/l1.pdf"], dest="~/Downloads/New"),
                 agent.ctx)
    assert again.output["count"] == 2


@pytest.mark.parametrize("request_", [
    "move the pdf from Downloads to Documents",  # which one?
    "move all receipts from Downloads to Documents",  # somebody has to read them
    "move all new PDFs from Downloads to Documents",  # not every PDF
    "move all PDFs from Downloads to the Papers folder",  # there is none
    "move all PDFs from Downloads to Documents before 5 pm",
    "move all PDFs from Downloads into a folder called Papers and then rename them",
    "put the music in Downloads on pause",
])
def test_a_move_that_needs_a_thought_goes_to_the_planner(agent, home, request_):
    from reflex.everyday import everyday

    assert everyday(request_, agent.ctx, agent.skills) is None


def test_one_undo_takes_back_all_parts_and_they_run_in_order(agent):
    state = agent.ctx.adapter.state
    before = state()
    result = agent.handle("set the volume to 11, turn on dark mode and open calculator and notepad")
    first, second, *apps = result.plan.steps  # the two settings have nothing in common
    assert first.after == second.after == []
    assert [a.after for a in apps] == [[first.id, second.id]] * 2
    assert agent.handle("undo").status == "undone"
    after = state()
    assert (after["volume"], after["dark_mode"]) == (before["volume"], before["dark_mode"])
    louder = agent.handle("unmute the sound and set the volume to 40").plan.steps
    assert louder[1].after == [louder[0].id]  # both are the sound


@pytest.mark.parametrize("request_", [
    "remind me at 5 pm to mute the sound and lock the screen",  # both may be meant for 5 o'clock
    "remind me in 5 minutes to call mom and dad",
    "open the calculator and write a letter",
    "mute the sound and lock the screen in 10 minutes",
    "search the web for salt and pepper",
    "open the calculator and",
])
def test_one_part_that_is_something_else_leaves_it_all_to_the_planner(agent, request_):
    from reflex.everyday import everyday

    assert everyday(request_, agent.ctx, agent.skills) is None
