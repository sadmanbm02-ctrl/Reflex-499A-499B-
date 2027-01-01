"""
Ubuntu 24.04 (GNOME) adapter - native routes from proposal Table 5.

    volume / mute   -> wpctl (PipeWire), falls back to pactl
    brightness      -> brightnessctl
    dark mode       -> gsettings org.gnome.desktop.interface color-scheme
    Wi-Fi           -> nmcli radio wifi
    PC Doctor       -> /proc, nmcli, gsettings, wpctl (adapters/linux_facts.py)
    apps            -> gtk-launch <file of the applications menu>, or the binary itself
    lock            -> loginctl lock-session
    clipboard       -> wl-copy / wl-paste (Wayland), xclip (Xorg) or pyperclip
    notifications   -> notify-send (libnotify)

All of these work under Wayland, which is why the proposal prefers command
line and D-Bus routes on Linux (Section 1.4).

Owner: Sadman (Linux adapter); Naeem supports.
"""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path
from typing import Any

from reflex.adapters.base import APP_ALIASES, Adapter, NotSupported
from reflex.adapters.shared import has, pyperclip_or_none, run_cmd

SINK = "@DEFAULT_AUDIO_SINK@"
POWER = ["org.freedesktop.UPower.PowerProfiles", "/org/freedesktop/UPower/PowerProfiles",
         "org.freedesktop.UPower.PowerProfiles", "ActiveProfile"]
SUPPLIES = Path("/sys/class/power_supply")

# user-dirs.dirs keys -> the folder names Reflex uses in plans.
_XDG_KEYS = {"DESKTOP": "Desktop", "DOCUMENTS": "Documents", "DOWNLOAD": "Downloads",
             "PICTURES": "Pictures", "MUSIC": "Music", "VIDEOS": "Videos"}


def parse_user_dirs(text: str, home: Path) -> dict[str, Path]:
    """Parse lines like ``XDG_DESKTOP_DIR="$HOME/Schreibtisch"`` (no shell expansion)."""
    found: dict[str, Path] = {}
    for match in re.finditer(r'^\s*XDG_([A-Z]+)_DIR\s*=\s*"([^"]*)"', text, re.MULTILINE):
        name = _XDG_KEYS.get(match.group(1))
        value = match.group(2)
        if not name or not value:
            continue
        if value == "$HOME":
            continue  # xdg-user-dirs sets a folder to $HOME when it is "disabled"
        if value.startswith("$HOME/"):
            found[name] = home / value[len("$HOME/"):]
        elif value.startswith("/"):
            found[name] = Path(value)
    return found


# Programs of the applications menu whose process has another name.
_PROCESS = {"libreoffice": "soffice.bin", "google-chrome-stable": "chrome", "chromium": "chrome",
            "chromium-browser": "chrome", "gnome-terminal": "gnome-terminal-server"}


def menu_entry(name: str, exact: bool = False) -> tuple[str, str] | None:
    """(desktop file id, process name) of the app with this name in the applications menu."""
    wanted, default, close = name.lower().strip(), None, None
    if wanted in ("browser", "web browser"):
        default = run_cmd(["xdg-settings", "get", "default-web-browser"], check=False).strip()
    folders = [os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local/share"),
               *(os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":")]
    for folder in folders:
        for file in sorted(Path(folder, "applications").glob("*.desktop")):
            text = file.read_text(encoding="utf-8", errors="replace")
            entry = dict(line.split("=", 1) for line in
                         text.partition("\n[Desktop Action")[0].splitlines() if "=" in line)
            if entry.get("NoDisplay") == "true" or not (entry.get("Name") and entry.get("Exec")):
                continue
            words = entry["Exec"].replace('"', "").split()  # snaps: env NAME=value /snap/bin/app
            program = Path(next(w for w in words if w != "env" and "=" not in w)).name
            found = file.stem, _PROCESS.get(program, program)
            title = entry["Name"].lower()
            if file.name == default or wanted in (title, entry.get("GenericName", "").lower()):
                return found
            if close is None and wanted and set(wanted.split()) <= set(title.split()):
                close = found  # "writer" is "LibreOffice Writer"
    return None if exact else close


class LinuxAdapter(Adapter):
    name = "linux"

    # -- perception -------------------------------------------------------------
    def capabilities(self) -> set[str]:
        caps = {"apps", "web", "files", "info"}
        if has("wpctl") or has("pactl"):
            caps |= {"volume", "mute"}
        if has("brightnessctl"):
            caps.add("brightness")
        if has("gsettings"):
            caps.add("dark_mode")
        if has("nmcli"):
            caps.add("wifi")
        if has("loginctl"):
            caps.add("lock")
        if has("notify-send"):
            caps.add("notify")
        if has("wl-copy") or has("xclip") or pyperclip_or_none():
            caps.add("clipboard")
        return caps

    def user_folders(self) -> dict[str, Path]:
        """XDG user folders from ``~/.config/user-dirs.dirs`` (written by xdg-user-dirs).

        On a German or Bengali desktop "Desktop" may be called something else,
        and users can point any of them elsewhere.
        """
        config_home = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
        try:
            text = (config_home / "user-dirs.dirs").read_text(encoding="utf-8")
        except OSError:
            return {}
        return {name: path for name, path in parse_user_dirs(text, Path.home()).items()
                if path.is_dir()}

    def observe(self, scope: str = "summary") -> dict[str, Any]:
        return {
            "session_type": os.environ.get("XDG_SESSION_TYPE", "unknown"),  # wayland / x11
            "desktop": os.environ.get("XDG_CURRENT_DESKTOP", "unknown"),
        }

    # -- audio ------------------------------------------------------------------
    def get_volume(self) -> int:
        if has("wpctl"):
            out = run_cmd(["wpctl", "get-volume", SINK])  # e.g. "Volume: 0.30 [MUTED]"
            match = re.search(r"([\d.]+)", out)
            if match:
                return round(float(match.group(1)) * 100)
        out = run_cmd(["pactl", "get-sink-volume", "@DEFAULT_SINK@"])
        match = re.search(r"(\d+)%", out)
        if not match:
            raise RuntimeError("Could not read the volume.")
        return int(match.group(1))

    def set_volume(self, level: int) -> None:
        level = max(0, min(100, int(level)))
        if has("wpctl"):
            run_cmd(["wpctl", "set-volume", SINK, f"{level / 100:.2f}"])
        else:
            run_cmd(["pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{level}%"])

    def get_muted(self) -> bool:
        if has("wpctl"):
            return "MUTED" in run_cmd(["wpctl", "get-volume", SINK])
        return "yes" in run_cmd(["pactl", "get-sink-mute", "@DEFAULT_SINK@"])

    def set_muted(self, muted: bool) -> None:
        flag = "1" if muted else "0"
        if has("wpctl"):
            run_cmd(["wpctl", "set-mute", SINK, flag])
        else:
            run_cmd(["pactl", "set-sink-mute", "@DEFAULT_SINK@", flag])

    # -- brightness -------------------------------------------------------------
    def get_brightness(self) -> int:
        current = int(run_cmd(["brightnessctl", "get"]).strip())
        maximum = int(run_cmd(["brightnessctl", "max"]).strip())
        return round(current * 100 / maximum)

    def set_brightness(self, level: int) -> None:
        run_cmd(["brightnessctl", "set", f"{max(1, min(100, int(level)))}%"])

    # -- dark mode --------------------------------------------------------------
    def get_dark_mode(self) -> bool:
        out = run_cmd(["gsettings", "get", "org.gnome.desktop.interface", "color-scheme"])
        return "dark" in out

    def set_dark_mode(self, enabled: bool) -> None:
        value = "prefer-dark" if enabled else "default"
        run_cmd(["gsettings", "set", "org.gnome.desktop.interface", "color-scheme", value])

    # -- Wi-Fi ------------------------------------------------------------------
    def get_wifi(self) -> bool:
        return run_cmd(["nmcli", "radio", "wifi"]).strip() == "enabled"

    def set_wifi(self, enabled: bool) -> None:
        run_cmd(["nmcli", "radio", "wifi", "on" if enabled else "off"])

    # -- PC Doctor --------------------------------------------------------------
    def get_proxy(self) -> bool:
        from reflex.adapters import linux_facts

        return linux_facts.proxy_settings()["on"]

    def set_proxy(self, enabled: bool) -> None:
        from reflex.adapters import linux_facts

        linux_facts.set_proxy(enabled)

    def facts(self, area: str) -> dict[str, Any]:
        from reflex import probes
        from reflex.adapters import linux_facts, load

        if area == "internet":
            proxy = linux_facts.proxy_settings()
            return {**probes.network(proxy["server"] if proxy["on"] else "",
                                     {"wifi": linux_facts.wifi, "way_out": linux_facts.way_out}),
                    "script": proxy["script"]}
        if area == "sound":
            there = linux_facts.speaker()
            return {"device": there, "muted": self.get_muted() if there else None,
                    "volume": self.get_volume() if there else None}
        return load.slow(self, linux_facts)

    # -- Bluetooth / power mode -------------------------------------------------
    def get_bluetooth(self) -> bool:
        out = run_cmd(["bluetoothctl", "show"], check=False)
        if "Powered:" not in out:
            raise NotSupported("Reflex cannot see a Bluetooth adapter here.")
        return "Powered: yes" in out

    def set_bluetooth(self, enabled: bool) -> None:
        run_cmd(["bluetoothctl", "power", "on" if enabled else "off"])

    def get_power_mode(self) -> str:
        # powerprofilesctl asks the same service, but starts Python for it: 60 ms instead of 4
        if not has("powerprofilesctl"):
            raise NotSupported("Power modes need: sudo apt install power-profiles-daemon")
        return run_cmd(["busctl", "get-property", *POWER]).split('"')[1].removeprefix("power-")

    def set_power_mode(self, mode: str) -> None:
        run_cmd(["busctl", "set-property", *POWER, "s",
                 "power-saver" if mode == "saver" else mode])

    def battery(self) -> dict[str, Any] | None:
        """psutil knows only chargers called AC or AC0; many laptops have ACAD, ADP1 or USB-C, and
        a battery that stops charging at 80% is not running empty."""
        told = super().battery()
        if told and not told["plugged_in"]:
            for plug in SUPPLIES.glob("*/online"):
                if (plug.with_name("type").read_text().strip() != "Battery"  # a wireless mouse
                        and plug.read_text().strip() == "1"):
                    return {**told, "plugged_in": True}
        return told

    # -- apps / files / web -----------------------------------------------------
    def windows(self) -> list[dict[str, str]]:
        from reflex.perception import a11y_linux

        return [{"title": w["title"], "app": w["process"]} for w in a11y_linux._windows()
                if w["title"] and not w["offscreen"]]

    def open_app(self, name: str) -> dict[str, Any]:
        # The binary fallback below would otherwise switch the computer off.
        if name.lower().strip() in {"shutdown", "poweroff", "reboot", "halt"}:
            raise NotSupported(f"'{name}' is a power command, not an app.")
        entry = menu_entry(name) if has("gtk-launch") else None
        candidates = APP_ALIASES.get(name.lower().strip(), [name.lower().strip()])
        # no pipes: the app would inherit them, and reading them would wait until it closes
        quiet = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
        for candidate in [*([entry[0]] if entry else []), *candidates]:
            # gtk-launch uses the .desktop file name, e.g. "org.gnome.Calculator"
            if has("gtk-launch") and not subprocess.run(["gtk-launch", candidate],
                                                        **quiet).returncode:
                return {"app": candidate}
            if has(candidate):
                subprocess.Popen([candidate], start_new_session=True, **quiet)
                return {"app": candidate}
        raise NotSupported(f"Could not find an app called '{name}'.")

    def has_app(self, name: str) -> bool:
        return (any(has(program) for program in APP_ALIASES.get(name.lower().strip(), ()))
                or menu_entry(name, exact=True) is not None)

    def process_names(self, name: str) -> set[str]:
        entry = menu_entry(name)
        return super().process_names(name) | ({entry[1]} if entry else set())

    def open_path(self, path: str) -> None:
        """Open a file, a folder or a web address with its default app."""
        # gio hands the file to its app and ends; xdg-open can turn into the app and never end.
        command = ["gio", "open"] if has("gio") else ["xdg-open"]
        if not has(command[0]):
            raise NotSupported("Neither 'gio' nor 'xdg-open' is installed on this machine.")
        # No pipes: an app that was closed keeps them, so reading them waited until the time limit.
        # And not Python's webbrowser module: it waits 5 s for a browser that was closed.
        opener = subprocess.Popen([*command, path], start_new_session=True,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            failed = opener.wait(2)
        except subprocess.TimeoutExpired:  # it has become the app itself
            return
        if failed:
            raise RuntimeError(f"No app could open {path}")

    open_url = open_path

    # -- power / notify / clipboard ---------------------------------------------
    def lock_screen(self) -> None:
        run_cmd(["loginctl", "lock-session"])

    def sleep(self) -> None:
        run_cmd(["systemctl", "suspend"])

    def power_off(self, restart: bool) -> None:
        if has("gnome-session-quit"):  # GNOME's own question, which names unsaved work
            run_cmd(["gnome-session-quit", "--reboot" if restart else "--power-off"], timeout=90)
        else:
            run_cmd(["systemctl", "reboot" if restart else "poweroff"])

    def notify(self, title: str, message: str) -> None:
        run_cmd(["notify-send", title, message])

    def remind(self, message: str) -> None:
        run_cmd(["notify-send", "--urgency=critical", "Reflex", message])

    def clipboard_get(self) -> str:
        if has("wl-paste"):
            return run_cmd(["wl-paste", "--no-newline"], check=False)
        if has("xclip"):
            return run_cmd(["xclip", "-selection", "clipboard", "-o"], check=False)
        pc = pyperclip_or_none()
        if pc:
            return pc.paste()
        raise NotSupported("Install wl-clipboard (Wayland) or xclip (Xorg) for clipboard access.")

    def clipboard_set(self, text: str) -> None:
        for args in (["wl-copy"], ["xclip", "-selection", "clipboard"]):
            if has(args[0]):
                # Both stay in the background to serve the text. With our output they would keep
                # a pipe open: "reflex run ... | tee log" would never end.
                subprocess.run(args, input=text, text=True, timeout=5, check=True,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return
        pc = pyperclip_or_none()
        if pc:
            pc.copy(text)
            return
        raise NotSupported("Install wl-clipboard (Wayland) or xclip (Xorg) for clipboard access.")

    def a11y_tree(self, request: str, max_nodes: int = 150,
                  app: set[str] | None = None) -> dict[str, Any]:
        from reflex.perception import a11y_linux

        return a11y_linux.get_tree(request, max_nodes, app)

    def ui_act(self, handle: Any, element: dict[str, Any], action: str,
               value: Any = None) -> dict[str, Any]:
        from reflex.perception import a11y_linux

        return a11y_linux.act(handle, element, action, value)

    def screen(self):
        from reflex.perception.desktop import X11Desktop

        return X11Desktop()
