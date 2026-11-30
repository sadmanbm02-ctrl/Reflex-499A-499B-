"""
Windows 11 adapter - native routes from proposal Table 5.

    volume / mute   -> pycaw (Core Audio)            [pip install reflex-desktop[windows]]
    brightness      -> WMI through PowerShell
    dark mode       -> HKCU theme registry keys (winreg, built into Python)
    Wi-Fi           -> netsh (may need an administrator prompt)
    apps            -> os.startfile / "start", psutil to close
    lock            -> user32.LockWorkStation
    clipboard       -> PowerShell Get-Clipboard / Set-Clipboard (or pyperclip)
    notifications   -> PowerShell toast (BurntToast module if present)

Owner: Sadman (Windows adapter). Everything here only runs on Windows, so
imports of Windows-only modules happen inside the methods.
"""

from __future__ import annotations

import os
import subprocess
from typing import Any

from reflex.adapters.base import APP_ALIASES, Adapter, NotSupported
from reflex.adapters.shared import open_url_default_browser, pyperclip_or_none, run_cmd

# Registry location of the light/dark theme switches.
_THEME_KEY = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"


def _powershell(script: str, timeout: float = 15.0) -> str:
    """Run a short PowerShell snippet and return its output."""
    return run_cmd(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", script], timeout=timeout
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
        speakers = AudioUtilities.GetSpeakers()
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
        _powershell(
            "(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods)"
            f".WmiSetBrightness(1, {max(0, min(100, int(level)))})"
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

    # -- Wi-Fi (netsh) ----------------------------------------------------------------
    def get_wifi(self) -> bool:
        out = run_cmd(["netsh", "interface", "show", "interface", "name=Wi-Fi"], check=False)
        return "Enabled" in out

    def set_wifi(self, enabled: bool) -> None:
        state = "enabled" if enabled else "disabled"
        # Needs an elevated prompt on most machines; UAC is handed back to the user.
        run_cmd(["netsh", "interface", "set", "interface", "name=Wi-Fi", f"admin={state}"])

    # -- apps / files / web -------------------------------------------------------------
    def open_app(self, name: str) -> dict[str, Any]:
        candidates = APP_ALIASES.get(name.lower().strip(), [name])
        for exe in candidates:
            try:
                # "start" asks Windows to resolve App Paths / Start-menu names.
                subprocess.Popen(["cmd", "/c", "start", "", exe], shell=False)
                return {"app": exe}
            except OSError:
                continue
        raise NotSupported(f"Could not start '{name}'.")

    def open_path(self, path: str) -> None:
        os.startfile(path)  # type: ignore[attr-defined]  (Windows only)

    def open_url(self, url: str) -> None:
        open_url_default_browser(url)

    # -- power / notify / clipboard -------------------------------------------------------
    def lock_screen(self) -> None:
        import ctypes

        if not ctypes.windll.user32.LockWorkStation():  # type: ignore[attr-defined]
            raise RuntimeError("LockWorkStation failed")

    def notify(self, title: str, message: str) -> None:
        safe_title = title.replace("'", "''")
        safe_msg = message.replace("'", "''")
        try:
            _powershell(f"New-BurntToastNotification -Text '{safe_title}', '{safe_msg}'")
        except (RuntimeError, NotSupported):
            # BurntToast not installed: fall back to a simple message box popup.
            _powershell(
                "(New-Object -ComObject WScript.Shell)"
                f".Popup('{safe_msg}', 5, '{safe_title}', 64) | Out-Null"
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
        safe = text.replace("'", "''")
        _powershell(f"Set-Clipboard -Value '{safe}'")
