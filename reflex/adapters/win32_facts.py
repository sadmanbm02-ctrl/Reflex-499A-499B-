"""
What the PC Doctor reads on Windows (docs/PC_DOCTOR.md). Nothing here changes anything except
``set_radio`` and ``set_proxy``.

Everything comes from one call to the system each, not from a walk over all programs: a list of
300 processes with psutil takes 850 ms, this one 5 ms.
"""

from __future__ import annotations

import ctypes
import os
import struct
import time
from collections import Counter
from ctypes import wintypes
from typing import Any

import psutil

from reflex.checkup import BUSY, LOW_MEMORY

SAMPLE_S = 0.6  # twice: a program that is only starting is not a fault
_RADIO_STATE = 4  # wlan_intf_opcode_radio_state
_PER_CONNECTION = 75  # INTERNET_OPTION_PER_CONNECTION_OPTION
_FLAGS, _SERVER, _SCRIPT = 1, 2, 4  # what to ask it for
_PROXY, _BY_SCRIPT = 2, 4  # the flags "use the proxy server" and "use the script"


# -- Wi-Fi: the radio is what the switch next to the clock turns off ---------------------------
class _Wlan(ctypes.Structure):
    _fields_ = [("guid", ctypes.c_byte * 16), ("name", ctypes.c_wchar * 256),
                ("state", ctypes.c_uint)]


class _Wlans(ctypes.Structure):
    _fields_ = [("count", wintypes.DWORD), ("index", wintypes.DWORD), ("item", _Wlan * 16)]


class _Phy(ctypes.Structure):
    _fields_ = [("index", wintypes.DWORD), ("software", ctypes.c_uint),
                ("hardware", ctypes.c_uint)]


class _Radio(ctypes.Structure):
    _fields_ = [("count", wintypes.DWORD), ("phy", _Phy * 64)]


def wifi() -> bool | None:
    """Is the Wi-Fi radio on? None: no Wi-Fi adapter that is switched on."""
    wlan = ctypes.WinDLL("wlanapi")
    handle, version = wintypes.HANDLE(), wintypes.DWORD()
    if wlan.WlanOpenHandle(2, None, ctypes.byref(version), ctypes.byref(handle)):
        return None  # the Wi-Fi service does not run
    found = ctypes.POINTER(_Wlans)()
    try:
        if wlan.WlanEnumInterfaces(handle, None, ctypes.byref(found)):
            return None
        states = []
        for item in found.contents.item[:min(found.contents.count, 16)]:
            size, kind, radio = wintypes.DWORD(), ctypes.c_uint(), ctypes.POINTER(_Radio)()
            if wlan.WlanQueryInterface(handle, ctypes.byref(item.guid), _RADIO_STATE, None,
                                       ctypes.byref(size), ctypes.byref(radio),
                                       ctypes.byref(kind)):
                continue
            states += [phy.software == 1 and phy.hardware == 1
                       for phy in radio.contents.phy[:min(radio.contents.count, 64)]]
            wlan.WlanFreeMemory(radio)
        return any(states) if states else None
    finally:
        if found:
            wlan.WlanFreeMemory(found)
        wlan.WlanCloseHandle(handle, None)


def way_out() -> bool:
    """Does a real adapter (Wi-Fi, cable, phone) have a default route? The adapters of WSL and
    of a VPN are not a way out of their own."""
    ip = ctypes.WinDLL("iphlpapi")
    table = ctypes.c_void_p()
    if ip.GetIpForwardTable2(0, ctypes.byref(table)):
        raise OSError("Windows did not give its routes")
    try:
        count = ctypes.c_ulong.from_address(table.value).value
        raw = ctypes.string_at(table.value + 8, count * 104)
    finally:
        ip.FreeMibTable(table)
    for at in range(0, len(raw), 104):  # MIB_IPFORWARD_ROW2
        if raw[at + 40]:  # length of the prefix: a default route has 0
            continue
        row = ctypes.create_string_buffer(1352)  # MIB_IF_ROW2
        row[8:12] = raw[at + 8:at + 12]
        if ip.GetIfEntry2(row):
            continue
        text = row.raw[542:1056].decode("utf-16-le", "replace").split("\0")[0]
        hardware, up = row.raw[1152] & 1, row.raw[1156] == 1
        if up and (hardware or text.startswith("Hyper-V")):  # a shared adapter moves there
            return True
    return False


# -- proxy: the settings as Windows itself reads and writes them -------------------------------
class _Value(ctypes.Union):
    _fields_ = [("number", wintypes.DWORD), ("text", ctypes.c_void_p),
                ("time", ctypes.c_ulonglong)]


class _Option(ctypes.Structure):
    _fields_ = [("option", wintypes.DWORD), ("value", _Value)]


class _Options(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("connection", wintypes.LPWSTR),
                ("count", wintypes.DWORD), ("error", wintypes.DWORD),
                ("options", ctypes.POINTER(_Option))]


def _options(*kinds: int) -> tuple[Any, _Options]:
    items = (_Option * len(kinds))(*[_Option(kind) for kind in kinds])
    return items, _Options(ctypes.sizeof(_Options), None, len(kinds), 0, items)


def proxy_settings() -> dict[str, Any]:
    """{"on", "server", "script"}; the server stays known while it is off."""
    net, free = ctypes.WinDLL("wininet"), ctypes.WinDLL("kernel32").GlobalFree
    free.argtypes = [ctypes.c_void_p]
    items, asked = _options(_FLAGS, _SERVER, _SCRIPT)
    size = wintypes.DWORD(ctypes.sizeof(asked))
    if not net.InternetQueryOptionW(None, _PER_CONNECTION, ctypes.byref(asked),
                                    ctypes.byref(size)):
        raise OSError("Windows did not give its proxy settings")
    texts = []
    for item in items[1:]:
        texts.append(ctypes.wstring_at(item.value.text) if item.value.text else "")
        if item.value.text:
            free(item.value.text)
    servers = dict(part.split("=", 1) if "=" in part else ("http", part)
                   for part in texts[0].replace(";", " ").split())
    return {"on": bool(items[0].value.number & _PROXY), "flags": items[0].value.number,
            "server": servers.get("http") or servers.get("https") or "",
            "script": texts[1] if items[0].value.number & _BY_SCRIPT else ""}


def set_proxy(on: bool) -> None:
    """Use the stored proxy server or not. The address itself is never touched."""
    net = ctypes.WinDLL("wininet")
    flags = proxy_settings()["flags"]
    items, told = _options(_FLAGS)
    items[0].value.number = flags | _PROXY if on else flags & ~_PROXY | 1  # 1: direct
    if not net.InternetSetOptionW(None, _PER_CONNECTION, ctypes.byref(told),
                                  ctypes.sizeof(told)):
        raise OSError("Windows refused the proxy setting")
    net.InternetSetOptionW(None, 39, None, 0)  # settings changed
    net.InternetSetOptionW(None, 37, None, 0)  # programs that run now read them again


# -- what the programs use ---------------------------------------------------------------------
def snapshot() -> dict[int, tuple[str, int, int, int, int]]:
    """{pid: (name, processor time in 100 ns, own memory in bytes, session, parent)}"""
    nt, size, need = ctypes.WinDLL("ntdll"), 1 << 20, wintypes.ULONG()
    while True:
        buffer = ctypes.create_string_buffer(size)
        status = nt.NtQuerySystemInformation(5, buffer, size, ctypes.byref(need)) & 0xFFFFFFFF
        if status != 0xC0000004:  # the list was longer than the buffer
            break
        size = need.value + 65536
    if status:
        raise OSError("Windows did not give its list of programs")
    raw, found, at = buffer.raw[:need.value], {}, 0
    while True:  # SYSTEM_PROCESS_INFORMATION
        step, = struct.unpack_from("<I", raw, at)
        memory, = struct.unpack_from("<q", raw, at + 8)
        user, kernel, length = struct.unpack_from("<qqH", raw, at + 40)
        text, = struct.unpack_from("<Q", raw, at + 64)
        pid, parent = struct.unpack_from("<QQ", raw, at + 80)
        session, = struct.unpack_from("<I", raw, at + 100)
        name = ctypes.wstring_at(text, length // 2) if text else ""
        found[pid] = (name.removesuffix(".exe"), user + kernel, memory, session, parent)
        if not step:
            return found
        at += step


def used(first: dict, second: dict, seconds: float) -> tuple[float, Counter]:
    """(share of the whole processor in use, the share of each program)"""
    whole = seconds * 1e7 * (os.cpu_count() or 1)
    shares: Counter = Counter()
    for pid, (name, spent, *_) in second.items():
        if pid in first:
            shares[name if pid else ""] += (spent - first[pid][1]) / whole
    idle = shares.pop("", 1.0)
    return min(1.0, max(0.0, 1.0 - idle)), shares


def kept(name: str, programs: dict) -> str:
    """Why Reflex does not offer to close this program, or "" when it may offer it."""
    same = {pid for pid, row in programs.items() if row[0] == name}
    me = psutil.Process()
    own = {me.pid, *(p.pid for p in me.parents()), *(p.pid for p in me.children(recursive=True))}
    if same & own or name.lower() in ("windowsterminal", "conhost", "openconsole"):
        return "Reflex runs in it or in a program with the same name"
    lines = {row[0].lower() for pid in same for row in (programs[pid],
                                                       programs.get(programs[pid][4], ("",)))}
    if any(line.startswith("ollama") for line in lines):
        return "it is the local model that Reflex plans with"
    session = programs.get(me.pid, ("", 0, 0, 0))[3]
    for pid in same:
        try:
            path = psutil.Process(pid).exe().lower()
        except (psutil.Error, OSError):
            path = ""
        if programs[pid][3] != session or not path or path.startswith(
                os.environ.get("SYSTEMROOT", "C:\\Windows").lower() + "\\"):
            return "it is a part of Windows or a service"
    return ""


def load() -> dict[str, Any]:
    """Processor and memory: the whole, and the program that uses most. The second sample and
    the question what may be closed cost time, so they wait until something is wrong."""
    shots, times, samples = [snapshot()], [time.perf_counter()], []
    while len(samples) < 2 and all(whole >= BUSY for whole, _ in samples):
        time.sleep(SAMPLE_S)
        shots.append(snapshot())
        times.append(time.perf_counter())
        samples.append(used(shots[-2], shots[-1], times[-1] - times[-2]))
    shares = {name: min(part[name] / whole if whole else 0.0 for whole, part in samples)
              for name in samples[-1][1]}
    busiest = max(shares, key=shares.__getitem__, default="")
    memory: Counter = Counter()
    for name, _, size, *_ in shots[-1].values():
        memory[name] += size
    ram = psutil.virtual_memory()
    biggest = next((name for name, _ in memory.most_common(6) if not kept(name, shots[-1])),
                   "") if ram.available / ram.total < LOW_MEMORY else ""
    return {"load": [round(whole, 3) for whole, _ in samples],
            "busiest": busiest, "busiest_part": round(shares.get(busiest, 0.0), 3),
            "busiest_kept": kept(busiest, shots[-1]) if samples[-1][0] >= BUSY else "",
            "memory_free": round(ram.available / ram.total, 3),
            "biggest": biggest, "biggest_part": round(memory[biggest] / ram.total, 3),
            "most_memory": [[name, round(size / 2**30, 1)] for name, size in
                            memory.most_common(3)]}
