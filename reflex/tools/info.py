"""
Information and process tools (Table 5: "psutil and the socket library on
both systems"). Ending a process is a CONFIRM-tier action.
"""

from __future__ import annotations

import socket
import time

import psutil
from pydantic import BaseModel, Field

from reflex.core.schemas import Risk, ToolResult
from reflex.tools.registry import register
from reflex.tools.settings import NoArgs

# psutil measures CPU use between two calls. Priming the counter once at import
# lets info.system answer at once instead of sleeping 100 ms to take a sample.
psutil.cpu_percent(interval=None)


def _gb(n: float) -> float:
    return round(n / 1024**3, 1)


@register("info.system", "CPU, RAM and disk usage, plus uptime.", NoArgs,
          outputs=["cpu_percent", "ram", "disk", "uptime_hours"])
def system_info(args: NoArgs, ctx) -> ToolResult:
    mem = psutil.virtual_memory()
    disk = psutil.disk_usage(str(ctx.home))
    uptime_h = round((time.time() - psutil.boot_time()) / 3600, 1)
    out = {
        "cpu_percent": psutil.cpu_percent(interval=None),  # since the last call
        "ram": {"used_gb": _gb(mem.used), "total_gb": _gb(mem.total), "percent": mem.percent},
        "disk": {"free_gb": _gb(disk.free), "total_gb": _gb(disk.total),
                 "percent": disk.percent},
        "uptime_hours": uptime_h,
    }
    return ToolResult(output=out, message=(
        f"CPU {out['cpu_percent']}% · RAM {out['ram']['used_gb']}/{out['ram']['total_gb']} GB"
        f" · disk free {out['disk']['free_gb']} GB · up {uptime_h} h"))


class TopArgs(BaseModel):
    sort: str = Field("memory", description="'memory' or 'cpu'")
    n: int = Field(5, ge=1, le=50, description="How many processes")


def _verify_top(args: TopArgs, result: ToolResult, ctx) -> bool:
    return len(result.output.get("processes", [])) > 0


@register("info.top_processes", "Processes using the most memory or CPU.", TopArgs,
          verify=_verify_top, outputs=["processes"])
def top_processes(args: TopArgs, ctx) -> ToolResult:
    procs = []
    for p in psutil.process_iter(["pid", "name", "memory_info", "cpu_percent"]):
        try:
            mem = p.info["memory_info"].rss if p.info["memory_info"] else 0
            procs.append({"pid": p.info["pid"], "name": p.info["name"] or "?",
                          "memory_mb": round(mem / 1024**2), "cpu_percent": p.info["cpu_percent"]
                          or 0.0})
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    key = "cpu_percent" if args.sort == "cpu" else "memory_mb"
    procs.sort(key=lambda d: d[key], reverse=True)
    top = procs[: args.n]
    summary = ", ".join(f"{p['name']} ({p['memory_mb']} MB)" for p in top[:3])
    return ToolResult(output={"processes": top}, message=f"top by {args.sort}: {summary}")


class ProcArgs(BaseModel):
    name: str = Field(description="Process name (e.g. chrome) or a PID")


def _verify_end(args: ProcArgs, result: ToolResult, ctx) -> bool:
    return all(not psutil.pid_exists(pid) for pid in result.output.get("pids", []))


@register("info.end_process", "End a running process (unsaved work may be lost).", ProcArgs,
          risk=Risk.CONFIRM, verify=_verify_end, outputs=["pids"])
def end_process(args: ProcArgs, ctx) -> ToolResult:
    targets = []
    if args.name.isdigit():
        targets = [psutil.Process(int(args.name))]
    else:
        wanted = args.name.lower().removesuffix(".exe")
        targets = [p for p in psutil.process_iter(["name"])
                   if (p.info["name"] or "").lower().removesuffix(".exe") == wanted]
    if not targets:
        return ToolResult(ok=False, message=f"No process called {args.name}")
    for p in targets:
        p.terminate()
    gone, alive = psutil.wait_procs(targets, timeout=3)
    for p in alive:
        p.kill()
    return ToolResult(output={"pids": [p.pid for p in targets]},
                      message=f"ended {len(targets)} process(es)")


@register("info.ip_address", "Local IP address and host name.", NoArgs,
          outputs=["ip", "hostname"])
def ip_address(args: NoArgs, ctx) -> ToolResult:
    ip = "127.0.0.1"
    try:
        # Connecting a UDP socket sends no packets; it just picks the outgoing interface.
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            ip = s.getsockname()[0]
    except OSError:
        pass
    return ToolResult(output={"ip": ip, "hostname": socket.gethostname()},
                      message=f"IP address {ip}")

