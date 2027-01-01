"""
Windows 11 adapter - native routes from proposal Table 5.

    volume / mute   -> pycaw (Core Audio)            [pip install -e ".[windows]"]
    brightness      -> WMI through PowerShell
    dark mode       -> HKCU theme registry keys (winreg, built into Python)
    Wi-Fi, Bluetooth -> WinRT radio API through PowerShell (the switches next to the clock)
    PC Doctor       -> wlanapi, iphlpapi, wininet, ntdll (adapters/win32_facts.py)
    power mode      -> powrprof.dll (the slider in Settings > Power)
    windows         -> user32 (adapters/win32_windows.py)
    sleep, shutdown -> powrprof.dll / shutdown.exe, never forced
    apps            -> os.startfile / "start", psutil to close
    lock            -> user32.LockWorkStation
    clipboard       -> PowerShell Get-Clipboard / Set-Clipboard (or pyperclip)
    notifications   -> PowerShell toast (BurntToast module if present)

Owner: Sadman (Windows adapter). Everything here only runs on Windows, so
imports of Windows-only modules happen inside the methods.
"""

from __future__ import annotations

import contextlib
import functools
import json
import os
import threading
from pathlib import Path
from typing import Any

from reflex.adapters.base import ACTS_AT_ONCE, APP_ALIASES, Adapter, NotSupported
from reflex.adapters.shared import pyperclip_or_none, run_cmd

# Windows looks for a program in the current folder first, and a download could sit there under
# the name "powershell" or "spotify". This turns it off for commands; _SYSTEM is for os.startfile.
os.environ.setdefault("NoDefaultCurrentDirectoryInExePath", "1")
_SYSTEM = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32")

# Registry location of the light/dark theme switches.
_THEME_KEY = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"

# The power mode slider: overlays on top of the active power plan.
_POWER_MODES = {"saver": "961cc777-2547-4f9d-8174-7d86181b8a7a",
                "balanced": "00000000-0000-0000-0000-000000000000",
                "performance": "ded574b5-45a0-4f42-8737-46345c09c238"}

# Windows PowerShell can only wait for a WinRT call through this .NET helper.
_RADIO = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
  $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
  $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Wait-Op($op, $type) {
  $task = $asTask.MakeGenericMethod($type).Invoke($null, @($op))
  $task.Wait(10000) | Out-Null; $task.Result }
[Windows.Devices.Radios.Radio, Windows.System.Devices, ContentType=WindowsRuntime] | Out-Null
$radio = Wait-Op ([Windows.Devices.Radios.Radio]::GetRadiosAsync()) `
  ([System.Collections.Generic.IReadOnlyList[Windows.Devices.Radios.Radio]]) |
  Where-Object { $_.Kind -eq $env:REFLEX_RADIO } | Select-Object -First 1
if ($radio -and $env:REFLEX_STATE) {
  $answer = Wait-Op ($radio.SetStateAsync($env:REFLEX_STATE)) `
    ([Windows.Devices.Radios.RadioAccessStatus])
  if ($answer -ne 'Allowed') { 'refused'; exit } }
if ($radio) { $radio.State }
"""

# Which threads have called CoInitialize (needed by pycaw's Core Audio calls).
_COM_THREAD = threading.local()
_BROWSER = ("browser", "web browser")

# KNOWNFOLDERID values (KnownFolders.h) for the folders Reflex names in plans.
_KNOWN_FOLDERS = {
    "Desktop": "B4BFCC3A-DB2C-424C-B029-7FE99A87C641",
    "Documents": "FDD39AD0-238F-46AF-ADB4-6C85480369C7",
    "Downloads": "374DE290-123F-4565-9164-39C4925E467B",
    "Pictures": "33E28130-4E1E-4676-835A-98395C3BC3BB",
    "Music": "4BD8D571-6D19-48D3-BE97-422220080E43",
    "Videos": "18989B1D-99B5-455B-841C-AB7C74E4DDFC",
}


def _init_com() -> None:
    """COM must be initialised once in every thread that uses it. Steps run on the executor's
    worker threads, and comtypes only initialises the thread that first imports it
    ("CoInitialize has not been called" otherwise)."""
    import comtypes  # type: ignore

    if not getattr(_COM_THREAD, "ready", False):
        comtypes.CoInitialize()
        _COM_THREAD.ready = True


APPS = Path.home() / ".reflex" / "apps.json"  # what the Start menu held at the last look
_MAKERS = ("microsoft", "google", "mozilla", "libreoffice")  # "teams" is "Microsoft Teams"


def _look() -> dict[str, str]:
    """{title: app id} of every app in the Start menu, Store apps too. Takes about 0.4 s."""
    _init_com()
    from comtypes.client import CreateObject  # type: ignore

    found: dict[str, str] = {}
    folder = CreateObject("Shell.Application", dynamic=True).NameSpace("shell:AppsFolder")
    for item in folder.Items():
        found.setdefault(item.Name.lower(), item.Path)
    with contextlib.suppress(OSError):
        APPS.parent.mkdir(parents=True, exist_ok=True)
        APPS.write_text(json.dumps(found), encoding="utf-8")
    _apps.cache_clear()
    start_menu.cache_clear()
    return found


@functools.cache
def _apps() -> dict[str, str]:
    try:
        return json.loads(APPS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return _look()


def _exact(name: str, apps: dict[str, str]) -> tuple[str, str] | None:
    titles = (name, *(f"{maker} {name}" for maker in _MAKERS))
    return next(((apps[t], t) for t in titles if t in apps), None)


@functools.cache
def start_menu(name: str) -> tuple[str, str]:
    """(app id, title) of the app with this name in the Start menu, Store apps too."""
    if found := _exact(name, _apps()):
        return found
    apps = _look()  # installed since then, or only a part of the name
    close = (i for i in apps.items() if set(name.split()) <= set(i[0].split())
             and (ACTS_AT_ONCE.search(name) or not ACTS_AT_ONCE.search(i[0])))  # not "uninstall x"
    if found := _exact(name, apps) or next(((i, t) for t, i in close), None):
        return found  # "writer" is "LibreOffice Writer"
    raise NotSupported(f"Could not find an app called '{name}'.")  # errors are not cached


def default_browser() -> str:
    """The program that opens web pages: "browser" is not a name Windows can start."""
    import ctypes

    path, size = ctypes.create_unicode_buffer(260), ctypes.c_ulong(260)
    if ctypes.windll.shlwapi.AssocQueryStringW(  # type: ignore[attr-defined]
            0, 2, "https", None, path, ctypes.byref(size)):
        raise NotSupported("Windows has no default web browser.")
    return path.value


def _powershell(script: str, timeout: float = 15.0, env: dict[str, str] | None = None) -> str:
    """Run a short PowerShell snippet and return its output.

    Text from a plan or a file must go in ``env`` and be read as ``$env:NAME``,
    never pasted into the script, where a quote character would turn it into code.
    """
    return run_cmd(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", script], timeout=timeout,
        env=env,
    ).strip()


class WindowsAdapter(Adapter):
    name = "windows"

    # -- perception -------------------------------------------------------------
    def capabilities(self) -> set[str]:
        caps = {"apps", "web", "lock", "clipboard", "files", "info", "dark_mode", "brightness"}
        try:
            import pycaw  # noqa: F401  (only checking it is installed)

            caps |= {"volume", "mute"}
        except ImportError:
            pass
        return caps

    def user_folders(self) -> dict[str, Path]:
        """Known folders from the shell (SHGetKnownFolderPath).

        Windows can move Desktop, Documents and Pictures into OneDrive, or the
        user can move them to another drive, so ``~/Desktop`` is not reliable.
        """
        import ctypes
        import uuid
        from ctypes import wintypes

        shell32 = ctypes.windll.shell32  # type: ignore[attr-defined]
        ole32 = ctypes.windll.ole32  # type: ignore[attr-defined]
        found: dict[str, Path] = {}
        for name, guid in _KNOWN_FOLDERS.items():
            rfid = ctypes.create_string_buffer(uuid.UUID(guid).bytes_le, 16)
            out = wintypes.LPWSTR()
            if shell32.SHGetKnownFolderPath(rfid, 0, None, ctypes.byref(out)) != 0:
                continue  # S_OK is 0; anything else means the folder is not set up
            try:
                value = out.value  # copy the string before the buffer is freed
            finally:
                ole32.CoTaskMemFree(out)
            if value and Path(value).is_dir():
                found[name] = Path(value)
        return found

    def observe(self, scope: str = "summary") -> dict[str, Any]:
        state: dict[str, Any] = {}
        try:
            import win32gui  # type: ignore  (pywin32)

            state["foreground_window"] = win32gui.GetWindowText(win32gui.GetForegroundWindow())
        except ImportError:
            state["foreground_window"] = None
        return state

    # -- audio (pycaw) ----------------------------------------------------------
    def _endpoint(self):
        try:
            from comtypes import CLSCTX_ALL  # type: ignore
            from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume  # type: ignore
        except ImportError as exc:
            raise NotSupported("Volume control needs: pip install pycaw comtypes") from exc
        _init_com()
        speakers = AudioUtilities.GetSpeakers()
        if speakers is None:
            raise NotSupported("No audio output device was found")
        # pycaw 2025+ wraps the device and exposes the volume interface directly;
        # older releases return the raw IMMDevice, which must be activated.
        endpoint = getattr(speakers, "EndpointVolume", None)
        if endpoint is not None:
            return endpoint
        interface = speakers.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
        return interface.QueryInterface(IAudioEndpointVolume)

    def get_volume(self) -> int:
        return round(self._endpoint().GetMasterVolumeLevelScalar() * 100)

    def set_volume(self, level: int) -> None:
        self._endpoint().SetMasterVolumeLevelScalar(max(0, min(100, level)) / 100.0, None)

    def get_muted(self) -> bool:
        return bool(self._endpoint().GetMute())

    def set_muted(self, muted: bool) -> None:
        self._endpoint().SetMute(1 if muted else 0, None)

    # -- brightness (WMI) ---------------------------------------------------------
    def get_brightness(self) -> int:
        out = _powershell(
            "(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness)"
            ".CurrentBrightness"
        )
        if not out:
            raise NotSupported("This display does not expose brightness through WMI.")
        return int(out.splitlines()[0])

    def set_brightness(self, level: int) -> None:
        # Get-CimInstance objects carry no methods, so the call goes through Invoke-CimMethod.
        _powershell(
            "Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods | "
            "Invoke-CimMethod -MethodName WmiSetBrightness -Arguments "
            f"@{{Timeout=1; Brightness={max(0, min(100, int(level)))}}} | Out-Null"
        )

    # -- dark mode (registry) -----------------------------------------------------
    def get_dark_mode(self) -> bool:
        import winreg  # type: ignore

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _THEME_KEY) as key:
            value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
        return value == 0

    def set_dark_mode(self, enabled: bool) -> None:
        import winreg  # type: ignore

        light = 0 if enabled else 1
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _THEME_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, "AppsUseLightTheme", 0, winreg.REG_DWORD, light)
            winreg.SetValueEx(key, "SystemUsesLightTheme", 0, winreg.REG_DWORD, light)

    # -- Wi-Fi, Bluetooth, proxy --------------------------------------------------------
    def _radio(self, kind: str, name: str, state: str = "") -> str:
        out = _powershell(_RADIO, env={"REFLEX_RADIO": kind, "REFLEX_STATE": state})
        if not out:
            raise NotSupported(f"This computer has no {name} adapter that Windows can see. It "
                               "may be disabled in the Windows settings.")
        if (answer := out.splitlines()[-1].strip()) == "refused":
            raise NotSupported(f"Windows does not let programs switch {name}: see Settings > "
                               "Privacy & security > Radios.")
        return answer

    def get_wifi(self) -> bool:
        from reflex.adapters import win32_facts

        if (on := win32_facts.wifi()) is None:
            raise NotSupported("This computer has no Wi-Fi adapter that Windows can see. It may "
                               "be disabled in the Windows settings.")
        return on

    def set_wifi(self, enabled: bool) -> None:
        self._radio("WiFi", "Wi-Fi", "On" if enabled else "Off")

    def get_bluetooth(self) -> bool:
        return self._radio("Bluetooth", "Bluetooth") == "On"

    def set_bluetooth(self, enabled: bool) -> None:
        self._radio("Bluetooth", "Bluetooth", "On" if enabled else "Off")

    def get_proxy(self) -> bool:
        from reflex.adapters import win32_facts

        return win32_facts.proxy_settings()["on"]

    def set_proxy(self, enabled: bool) -> None:
        from reflex.adapters import win32_facts

        win32_facts.set_proxy(enabled)

    # -- PC Doctor: what reflex/checkup.py decides on -----------------------------------
    def facts(self, area: str) -> dict[str, Any]:
        from reflex import probes
        from reflex.adapters import load, win32_facts

        if area == "internet":
            proxy = win32_facts.proxy_settings()
            return {**probes.network(proxy["server"] if proxy["on"] else "",
                                     {"wifi": win32_facts.wifi, "way_out": win32_facts.way_out}),
                    "script": proxy["script"]}
        if area == "sound":
            return self._sound()
        return load.slow(self, win32_facts)

    def _sound(self) -> dict[str, Any]:
        try:
            from comtypes import COMError  # type: ignore
            from pycaw.pycaw import AudioUtilities  # type: ignore
        except ImportError as exc:
            raise NotSupported("Volume control needs: pip install pycaw comtypes") from exc
        _init_com()
        try:
            speakers = AudioUtilities.GetSpeakers()
        except COMError:  # "element not found": nothing is connected
            speakers = None
        if speakers is None:
            return {"device": "", "muted": None, "volume": None}
        return {"device": getattr(speakers, "FriendlyName", None) or "the standard device",
                "muted": self.get_muted(), "volume": self.get_volume()}

    # -- power mode ---------------------------------------------------------------------

    def get_power_mode(self) -> str:
        import ctypes
        import uuid

        raw = ctypes.create_string_buffer(16)
        if ctypes.windll.powrprof.PowerGetEffectiveOverlayScheme(raw):
            raise NotSupported("Windows did not report a power mode.")
        found = str(uuid.UUID(bytes_le=raw.raw))
        return next((name for name, guid in _POWER_MODES.items() if guid == found), "other")

    def set_power_mode(self, mode: str) -> None:
        import ctypes
        import uuid

        raw = ctypes.create_string_buffer(uuid.UUID(_POWER_MODES[mode]).bytes_le, 16)
        if ctypes.windll.powrprof.PowerSetActiveOverlayScheme(raw):
            raise NotSupported("Windows refused the power mode. It only works while the "
                               "Balanced power plan is active.")

    # -- apps / files / web -------------------------------------------------------------
    def windows(self) -> list[dict[str, str]]:
        from reflex.adapters import win32_windows

        return [{"title": w["title"], "app": w["process"]} for w in win32_windows.listing()]

    def arrange(self, app: str, action: str) -> list[dict[str, Any]]:
        from reflex.adapters import win32_windows

        return win32_windows.arrange(app, action)

    def restore_windows(self, before: list[dict[str, Any]]) -> None:
        from reflex.adapters import win32_windows

        win32_windows.restore(before)

    def a11y_tree(self, request: str, max_nodes: int = 150,
                  app: set[str] | None = None) -> dict[str, Any]:
        from reflex.perception import a11y_windows

        return a11y_windows.get_tree(request, max_nodes, app)

    def ui_act(self, handle: Any, element: dict[str, Any], action: str,
               value: Any = None) -> dict[str, Any]:
        from reflex.perception import a11y_windows

        return a11y_windows.act(handle, element, action, value)

    def screen(self):
        from reflex.perception.desktop import WindowsDesktop

        return WindowsDesktop()

    def open_app(self, name: str) -> dict[str, Any]:
        name = name.lower().strip()
        if not name or any(c in '&|<>^%"\r\n' for c in name):  # a command line, not a name
            raise NotSupported(f"'{name}' is not an app name.")
        names = APP_ALIASES.get(name, [] if _exact(name, _apps()) else [name])
        for exe in [default_browser()] if name in _BROWSER else names:
            try:  # Windows knows App Paths and PATH, but looks in the current folder first
                os.startfile(exe, cwd=_SYSTEM)  # type: ignore[attr-defined]
                return {"app": exe}
            except FileNotFoundError:
                continue
        app_id, title = start_menu(name)
        try:
            os.startfile("shell:AppsFolder\\" + app_id)  # type: ignore[attr-defined]
        except FileNotFoundError:  # moved or removed since the last look
            _look()
            app_id, title = start_menu(name)
            os.startfile("shell:AppsFolder\\" + app_id)  # type: ignore[attr-defined]
        return {"app": title}

    def has_app(self, name: str) -> bool:
        name = name.lower().strip()
        return name in _BROWSER or super().has_app(name) or bool(_exact(name, _apps()))

    def process_names(self, name: str) -> set[str]:
        if name.lower().strip() in _BROWSER:
            return {Path(default_browser()).stem.lower()}
        # explorer is also the taskbar and the desktop, cmd runs many programs without a window
        return super().process_names(name) - {"explorer", "cmd"}

    def _windows_of(self, name: str) -> list[dict[str, Any]]:
        from reflex.adapters.win32_windows import listing, windows_of

        name, windows = name.lower().strip(), listing()
        found = windows_of(name, windows)
        if found or name in APP_ALIASES:  # no need to look through the Start menu
            return found
        try:
            return windows_of(start_menu(name)[1], windows)
        except NotSupported:
            return []

    def is_app_running(self, name: str) -> bool:
        return super().is_app_running(name) or bool(self._windows_of(name))

    def close_app(self, name: str) -> list[str]:
        """Its processes, or only its windows when the process holds more than this app
        (File Explorer, Store apps, web apps of a browser)."""
        from reflex.adapters import win32_windows

        return super().close_app(name) or win32_windows.close(self._windows_of(name))

    def open_path(self, path: str) -> None:
        os.startfile(path)  # type: ignore[attr-defined]  (Windows only)

    open_url = open_path

    # -- power / notify / clipboard -------------------------------------------------------
    def lock_screen(self) -> None:
        import ctypes

        if not ctypes.windll.user32.LockWorkStation():  # type: ignore[attr-defined]
            raise RuntimeError("LockWorkStation failed")

    def sleep(self) -> None:
        import ctypes

        # not rundll32: called that way, it can hibernate instead
        if not ctypes.windll.powrprof.SetSuspendState(False, False, False):
            raise NotSupported("Windows did not go to sleep.")

    def power_off(self, restart: bool) -> None:
        # any /t above 0 would force apps to close and lose unsaved work
        run_cmd(["shutdown", "/r" if restart else "/s", "/t", "0"])

    def remind(self, message: str) -> None:
        import ctypes

        # information icon, in front of the other windows, open until OK
        ctypes.windll.user32.MessageBoxW(None, message, "Reflex", 0x40 | 0x10000 | 0x40000)

    def notify(self, title: str, message: str) -> None:
        text = {"REFLEX_TITLE": title, "REFLEX_MESSAGE": message}
        try:
            _powershell("New-BurntToastNotification -Text $env:REFLEX_TITLE, $env:REFLEX_MESSAGE",
                        env=text)
        except (RuntimeError, NotSupported):
            # BurntToast not installed: fall back to a simple message box popup.
            _powershell(
                "(New-Object -ComObject WScript.Shell)"
                ".Popup($env:REFLEX_MESSAGE, 5, $env:REFLEX_TITLE, 64) | Out-Null",
                env=text,
            )

    def clipboard_get(self) -> str:
        pc = pyperclip_or_none()
        if pc:
            return pc.paste()
        return _powershell("Get-Clipboard -Raw")

    def clipboard_set(self, text: str) -> None:
        pc = pyperclip_or_none()
        if pc:
            pc.copy(text)
            return
        _powershell("Set-Clipboard -Value $env:REFLEX_TEXT", env={"REFLEX_TEXT": text})
