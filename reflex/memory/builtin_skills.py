"""
Built-in skills: common requests that run at R0 from the very first time,
with no model call (e.g. demo step 2, "What is using my RAM?").

They are ordinary skills with state "builtin", seeded into the database the
first time Reflex starts. Built-ins never get demoted.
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
]


def seed_builtin_skills(store: SkillStore) -> None:
    """Insert built-ins that are not in the database yet (safe to call every start)."""
    for skill in BUILTIN_SKILLS:
        if store.get(skill.name) is None:
            store.save(Skill(**{**skill.__dict__, "id": None}))
