"""What the PC Doctor reads on Ubuntu. The commands answer here as they did on Ubuntu 26.04."""

from __future__ import annotations

import os

import pytest

from reflex import probes
from reflex.adapters import get_adapter, linux, linux_facts, load
from reflex.adapters.sandbox import SandboxAdapter

NO_PROXY = """\
org.gnome.system.proxy autoconfig-url ''
org.gnome.system.proxy mode 'none'
org.gnome.system.proxy.http enabled false
org.gnome.system.proxy.http host ''
org.gnome.system.proxy.http port 8080
org.gnome.system.proxy.https host ''
org.gnome.system.proxy.https port 0
"""
SPEAKER = """\
id 32, type PipeWire:Interface:Node
  * node.description = "Built-in Audio Analog Stereo"
  * node.name = "alsa_output.pci-0000_00_1f.3.analog-stereo"
"""
SILENT = '  * node.description = "Dummy Output"\n  * node.name = "auto_null"\n'


@pytest.fixture
def says(monkeypatch):
    """What the commands answer; a command that is not listed is not installed."""
    answers: dict[str, str] = {}
    ran: list[list[str]] = []

    def run_cmd(args, **_):
        ran.append(args)
        if args[0] not in answers:
            raise linux.NotSupported(args[0])
        return answers[args[0]]

    for module in (linux, linux_facts):
        monkeypatch.setattr(module, "run_cmd", run_cmd)
        monkeypatch.setattr(module, "has", lambda program: program in answers)
    answers["ran"] = ran
    return answers


@pytest.mark.parametrize(("radio", "wifi"), [
    ("enabled:enabled\n", True), ("enabled:disabled\n", False),
    ("disabled:enabled\n", False),  # the switch on the keyboard
    ("missing:enabled\n", None)])
def test_wifi_switch(says, radio, wifi):
    says["nmcli"] = radio
    assert linux_facts.wifi() is wifi


def test_proxy_of_the_desktop(says):
    assert linux_facts.proxy_settings() == {"on": False, "server": "", "script": ""}  # no GNOME
    says["gsettings"] = NO_PROXY
    assert not linux_facts.proxy_settings()["on"]
    stored = NO_PROXY.replace("proxy.http host ''", "proxy.http host 'proxy.example'")
    says["gsettings"] = stored
    assert linux_facts.proxy_settings() == {"on": False, "server": "proxy.example:8080",
                                            "script": ""}
    says["gsettings"] = stored.replace("mode 'none'", "mode 'manual'")
    assert linux.LinuxAdapter().get_proxy()
    says["gsettings"] = NO_PROXY.replace("mode 'none'", "mode 'auto'").replace(
        "autoconfig-url ''", "autoconfig-url 'http://wpad/wpad.dat'")
    assert linux_facts.proxy_settings() == {"on": False, "server": "",
                                            "script": "http://wpad/wpad.dat"}
    linux.LinuxAdapter().set_proxy(False)
    assert says["ran"][-1] == ["gsettings", "set", "org.gnome.system.proxy", "mode", "none"]


def test_a_silent_output_is_no_speaker(says):
    says["wpctl"] = SPEAKER
    assert linux_facts.speaker() == "Built-in Audio Analog Stereo"
    says["wpctl"] = SILENT
    assert linux.LinuxAdapter().facts("sound") == {"device": "", "muted": None, "volume": None}
    del says["wpctl"]
    says["pactl"] = "auto_null\n"
    assert linux_facts.speaker() == ""


def test_power_mode_comes_from_the_service(says):
    with pytest.raises(linux.NotSupported, match="power-profiles-daemon"):
        linux.LinuxAdapter().get_power_mode()
    says |= {"powerprofilesctl": "", "busctl": 's "power-saver"\n'}
    assert linux.LinuxAdapter().get_power_mode() == "saver"
    linux.LinuxAdapter().set_power_mode("saver")
    assert says["ran"][-1][-2:] == ["s", "power-saver"]


@pytest.mark.parametrize(("supplies", "plugged"), [
    ({"ACAD": ("Mains", "1"), "BAT0": ("Battery", None)}, True),
    ({"ACAD": ("Mains", "0"), "hidpp_battery_0": ("Battery", "1")}, False),  # a wireless mouse
    ({"ucsi-source-psy-USBC000:001": ("USB", "1")}, True)])
def test_every_kind_of_charger_counts(tmp_path, monkeypatch, supplies, plugged):
    for name, (kind, online) in supplies.items():
        folder = tmp_path / name.replace(":", "_")
        folder.mkdir()
        (folder / "type").write_text(f"{kind}\n")
        if online:
            (folder / "online").write_text(f"{online}\n")
    monkeypatch.setattr(linux, "SUPPLIES", tmp_path)
    monkeypatch.setattr(linux.Adapter, "battery", lambda self: {"percent": 80,
                                                                "plugged_in": False})
    assert linux.LinuxAdapter().battery()["plugged_in"] is plugged


# -- which program may be closed --------------------------------------------------------------
APPS = "0::/user.slice/user-1000.slice/user@1000.service/"


@pytest.mark.parametrize(("group", "closable"), [
    ("app.slice/app-gnome-firefox-4711.scope", True),
    ("app.slice/app-org.gnome.Terminal.slice/vte-spawn-1b2c.scope", True),
    ("app.slice/snap.firefox.firefox-9f.scope", True),
    ("app.slice/app-firefox@9f.service", True),  # KDE
    ("session.slice/org.gnome.Shell@wayland.service", False),
    ("app.slice/gvfs-daemon.service", False),
    ("init.scope", False)])
def test_only_an_app_may_be_closed(tmp_path, monkeypatch, group, closable):
    monkeypatch.setattr(linux_facts, "PROC", tmp_path)
    monkeypatch.setattr(os, "getuid", lambda: 1000, raising=False)
    (tmp_path / "7").mkdir()
    (tmp_path / "7" / "cgroup").write_text(APPS + group + "\n")
    mine, other = ({7: ("x", 0, 0, user, 1)} for user in (1000, 33))
    assert linux_facts.of_the_system(7, mine) is not closable
    assert linux_facts.of_the_system(7, other)  # another user's
    assert linux_facts.of_the_system(8, {8: ("gone", 0, 0, 1000, 1)})


@pytest.mark.skipif(os.name == "nt", reason="needs links in /proc")
def test_a_helper_counts_for_its_program(tmp_path, monkeypatch):
    (tmp_path / "stat").write_text("cpu  10 0 10 900 100 0 0 0 0 0\n")

    def program(pid, parent, name, file, ticks, line=b""):
        folder = tmp_path / str(pid)
        folder.mkdir()
        rest = " ".join(["S", str(parent), *["0"] * 9, str(ticks), "0", *["0"] * 9])
        (folder / "stat").write_text(f"{pid} ({name}) {rest}\n")
        (folder / "statm").write_text("900 500 100 1 0 300 0\n")
        (folder / "cmdline").write_bytes(line)
        (folder / "exe").symlink_to(file)

    program(1, 0, "systemd", "/usr/lib/systemd/systemd", 0)
    program(50, 1, "firefox", "/snap/firefox/1/firefox", 5)
    program(51, 50, "Isolated Web Co", "/snap/firefox/1/firefox", 70)
    program(52, 50, "a (b) c", "/usr/bin/other", 1)
    program(60, 1, "gnome-calculato", "/usr/bin/gnome-calculator", 2,
            b"/usr/bin/gnome-calculator\0")
    monkeypatch.setattr(linux_facts, "PROC", tmp_path)
    found = linux_facts.snapshot()
    assert [found[pid][0] for pid in (0, 1, 50, 51, 52, 60)] == [
        "", "systemd", "firefox", "firefox", "a (b) c", "gnome-calculator"]
    tick = 10**7 // os.sysconf("SC_CLK_TCK")
    assert found[0][1] == 1000 * tick and found[51][1] == 70 * tick
    assert found[51][2] == 400 * os.sysconf("SC_PAGE_SIZE")


def test_every_computer_gives_the_same_facts(tmp_path, monkeypatch):
    """The table of causes reads these names, so no adapter may leave one out."""
    adapter, sandbox = get_adapter(), SandboxAdapter(tmp_path)
    monkeypatch.setattr(load, "LOOKS_S", (0.01, 0.01))
    monkeypatch.setattr(probes, "page", lambda *_: "ok")
    monkeypatch.setattr(probes, "answers", lambda *_: True)
    monkeypatch.setattr(probes, "resolves", lambda *_: True)
    for area in ("internet", "slow"):
        assert set(adapter.facts(area)) == set(sandbox.facts(area))
