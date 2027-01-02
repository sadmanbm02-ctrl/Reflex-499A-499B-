"""
Built-in skills: common requests that run at R0 from the very first time,
with no model call (e.g. demo step 2, "What is using my RAM?").

They are ordinary skills with state "builtin", seeded into the database the
first time Reflex starts. Built-ins never get demoted. The many other ways to
ask for them ("turn the sound off") are in reflex/everyday.py.
"""

from __future__ import annotations

from reflex.memory.skills import Skill, SkillStore

BOTH = ["windows", "linux"]


def _one(tool: str, args: dict | None = None) -> list[dict]:
    """A one-step skill body."""
    return [{"id": "s1", "tool": tool, "args": args or {}, "after": []}]


BUILTIN_SKILLS: list[Skill] = [
    Skill("ram_usage", ["what is using my ram", "what's using my ram", "what is using my memory",
                        "which app is using the most memory", "show memory usage"],
          {}, _one("info.top_processes", {"sort": "memory", "n": 5}), BOTH, "builtin"),
    Skill("cpu_usage", ["what is using my cpu", "which app is using the most cpu",
                        "show cpu usage"],
          {}, _one("info.top_processes", {"sort": "cpu", "n": 5}), BOTH, "builtin"),
    Skill("system_status", ["system info", "system status", "how much disk space do i have",
                            "how much free space do i have", "show system information"],
          {}, _one("info.system"), BOTH, "builtin"),
    Skill("ip_address", ["what is my ip address", "what's my ip address", "show my ip address"],
          {}, _one("info.ip_address"), BOTH, "builtin"),
    Skill("battery", ["battery status", "how much battery do i have", "what is my battery level"],
          {}, _one("power.battery"), BOTH, "builtin"),
    Skill("get_volume", ["what is the volume", "what's the volume", "current volume"],
          {}, _one("settings.get_volume"), BOTH, "builtin"),
    Skill("set_volume", ["set the volume to {level}%", "set volume to {level}%",
                         "volume {level}%", "set the volume to {level}"],
          {"level": "int"}, _one("settings.set_volume", {"level": "{level}"}), BOTH, "builtin"),
    Skill("mute", ["mute", "mute the volume", "mute the speakers", "mute my computer"],
          {}, _one("settings.mute", {"muted": True}), BOTH, "builtin"),
    Skill("unmute", ["unmute", "unmute the volume", "unmute the speakers"],
          {}, _one("settings.mute", {"muted": False}), BOTH, "builtin"),
    Skill("dark_mode_on", ["turn on dark mode", "enable dark mode", "switch to dark mode"],
          {}, _one("settings.set_dark_mode", {"enabled": True}), BOTH, "builtin"),
    Skill("dark_mode_off", ["turn off dark mode", "disable dark mode", "switch to light mode"],
          {}, _one("settings.set_dark_mode", {"enabled": False}), BOTH, "builtin"),
    Skill("lock_screen", ["lock my computer", "lock the screen", "lock my pc"],
          {}, _one("power.lock"), BOTH, "builtin"),
    # the PC Doctor: reflex/checkup.py turns "why is there no sound?" into these sentences
    Skill("check_internet", ["check my internet"], {}, _one("pc.check", {"problem": "internet"}),
          BOTH, "builtin"),
    Skill("check_sound", ["check my sound"], {}, _one("pc.check", {"problem": "sound"}),
          BOTH, "builtin"),
    Skill("check_slow", ["check why my pc is slow"], {}, _one("pc.check", {"problem": "slow"}),
          BOTH, "builtin"),
    Skill("running_apps", ["what apps are running", "list running apps"],
          {}, _one("apps.list"), BOTH, "builtin"),
    # "known" slots are filled by reflex/everyday.py. These names are never given to a learned
    # skill: such a name is made of the names of its tools ("set_wifi", "open_url").
    Skill("volume_up", ["volume up by {by}%"], {"by": "known"},
          _one("settings.step", {"setting": "volume", "by": "{by}"}), BOTH, "builtin"),
    Skill("volume_down", ["volume down by {by}%"], {"by": "known"},
          _one("settings.step", {"setting": "volume", "by": "-{by}"}), BOTH, "builtin"),
    Skill("brightness_level", ["set the brightness to {level}%"], {"level": "known"},
          _one("settings.set_brightness", {"level": "{level}"}), BOTH, "builtin"),
    Skill("brightness_up", ["brightness up by {by}%"], {"by": "known"},
          _one("settings.step", {"setting": "brightness", "by": "{by}"}), BOTH, "builtin"),
    Skill("brightness_down", ["brightness down by {by}%"], {"by": "known"},
          _one("settings.step", {"setting": "brightness", "by": "-{by}"}), BOTH, "builtin"),
    Skill("wifi_on", ["turn on the wifi"], {},
          _one("settings.set_wifi", {"enabled": True}), BOTH, "builtin"),
    Skill("wifi_off", ["turn off the wifi"], {},
          _one("settings.set_wifi", {"enabled": False}), BOTH, "builtin"),
    Skill("bluetooth_on", ["turn on bluetooth"], {},
          _one("settings.set_bluetooth", {"enabled": True}), BOTH, "builtin"),
    Skill("bluetooth_off", ["turn off bluetooth"], {},
          _one("settings.set_bluetooth", {"enabled": False}), BOTH, "builtin"),
    Skill("set_mode", ["use the {mode} power mode"], {"mode": "known"},
          _one("settings.set_power_mode", {"mode": "{mode}"}), BOTH, "builtin"),
    Skill("read_setting", ["is {setting} on"], {"setting": "known"},
          _one("settings.read", {"setting": "{setting}"}), BOTH, "builtin"),
    Skill("sleep_now", ["put my pc to sleep"], {}, _one("power.sleep"), BOTH, "builtin"),
    Skill("shut_down_now", ["shut down my pc"], {}, _one("power.shut_down"), BOTH, "builtin"),
    Skill("restart_now", ["restart my pc"], {}, _one("power.restart"), BOTH, "builtin"),
    Skill("screenshot", ["take a screenshot"], {}, _one("screen.capture"), BOTH, "builtin"),
    Skill("clock", ["what time is it"], {}, _one("info.clock"), BOTH, "builtin"),
    Skill("open_windows", ["which windows are open"], {}, _one("apps.windows"), ["windows"],
          "builtin"),
    Skill("show_desktop", ["show the desktop"], {},
          _one("apps.window", {"app": "all", "action": "minimize"}), ["windows"], "builtin"),
    Skill("read_clipboard", ["what is on my clipboard"], {}, _one("clipboard.paste"), BOTH,
          "builtin"),
    Skill("start_app", ["open {app}"], {"app": "known"},
          _one("apps.open", {"name": "{app}"}), BOTH, "builtin"),
    Skill("quit_app", ["close {app}"], {"app": "known"},
          _one("apps.close", {"name": "{app}"}), BOTH, "builtin"),
    Skill("arrange_app", ["{how} {app}"], {"app": "known", "how": "known"},
          _one("apps.window", {"app": "{app}", "action": "{how}"}), ["windows"], "builtin"),
    Skill("show_folder", ["open the {folder} folder"], {"folder": "known"},
          _one("files.open", {"path": "~/{folder|cap}"}), BOTH, "builtin"),
    Skill("go_to_site", ["go to {site}"], {"site": "known"},
          _one("web.open_url", {"url": "{site}"}), BOTH, "builtin"),
    Skill("search_web", ["search the web for {what}"], {"what": "known"},
          _one("web.search", {"query": "{what}"}), BOTH, "builtin"),
    Skill("remind", ["remind me in {time} to {what}"], {"time": "known", "what": "known"},
          _one("notify.timer", {"when": "{time}", "message": "{what}"}), BOTH, "builtin"),
    # the many ways to say these two are in reflex/rules.py
    *(Skill(f"{do}_files", [do + " all {pattern} files from {root} to {dest}"],
            dict.fromkeys(("root", "pattern", "dest"), "known"),
            [*_one("files.find", {"root": "{root}", "pattern": "{pattern}"}),
             {"id": "s2", "tool": f"files.{do}", "after": ["s1"],
              "args": {"sources": "$s1.paths", "dest": "{dest}"}}], BOTH, "builtin")
      for do in ("move", "copy")),
    # PDFs and photos: the many ways to say these are in reflex/workshop.py
    Skill("join_pdf", ["put {files} into one pdf"],
          dict.fromkeys(("files", "dest", "under"), "known"),
          _one("pdf.join", {"files": "{files}", "dest": "{dest}", "under": "{under}"}), BOTH,
          "builtin"),
    Skill("pdf_pages", ["take {pages} out of {file}"],
          dict.fromkeys(("file", "pages", "do", "dest", "to"), "known"),
          _one("pdf.pages", {"file": "{file}", "pages": "{pages}", "do": "{do}", "dest": "{dest}",
                             "to": "{to}"}), BOTH, "builtin"),
    Skill("count_pages", ["how many pages does {file} have"], {"file": "known"},
          _one("pdf.count", {"file": "{file}"}), BOTH, "builtin"),
    Skill("change_photo", ["make {files} {size}"],
          dict.fromkeys(("files", "size", "under", "to"), "known"),
          _one("photos.change", {"files": "{files}", "size": "{size}", "under": "{under}",
                                 "to": "{to}"}), BOTH, "builtin"),
    Skill("shrink_file", ["make {files} smaller than {under}"],
          dict.fromkeys(("files", "under"), "known"),
          _one("files.shrink", {"files": "{files}", "under": "{under}"}), BOTH, "builtin"),
    Skill("open_made", [], {}, _one("files.open", {"path": "~"}), BOTH, "builtin"),
]


def seed_builtin_skills(store: SkillStore) -> None:
    """Insert built-ins that are not in the database yet, and correct those that an older
    version of Reflex put there (safe to call every start)."""
    there = {s.name: s for s in store.all()}
    for skill in BUILTIN_SKILLS:
        old = there.get(skill.name)
        if old is None:
            store.save(Skill(**{**skill.__dict__, "id": None}))
        elif old.state == "builtin" and (old.triggers, old.slots, old.steps, old.os_tags) != (
                skill.triggers, skill.slots, skill.steps, skill.os_tags):
            old.triggers, old.slots, old.steps, old.os_tags = (
                skill.triggers, skill.slots, skill.steps, skill.os_tags)
            store.save(old)  # its run statistics stay
