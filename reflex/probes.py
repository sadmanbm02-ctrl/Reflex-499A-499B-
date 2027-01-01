"""
Small network tests for the PC Doctor (docs/PC_DOCTOR.md), the same on every system.

They change nothing and send nothing about the user. All of them run at the same time, each with
its own time limit. A test that could not be done gives None, which is never taken for a fault.
"""

from __future__ import annotations

import queue
import socket
import threading
import time
from collections.abc import Callable
from functools import partial
from typing import Any

LIMIT_S = 2.0
PAGES = {("www.msftconnecttest.com", "/connecttest.txt"): b"Microsoft Connect Test",
         ("example.com", "/"): b"Example Domain"}
ADDRESSES = (("1.1.1.1", 443), ("8.8.8.8", 443))
SIGN_IN = "http://www.msftconnecttest.com/redirect"  # a network that wants a sign-in answers this


def together(jobs: dict[str, tuple[Callable[[], Any], Any]], limit: float = LIMIT_S + 0.2,
             enough: Callable[[dict[str, Any]], bool] = lambda got: False) -> dict[str, Any]:
    """Run {name: (test, its value when the time is up)} at the same time.

    Daemon threads, not a pool: a name lookup that hangs must not keep Reflex from ending.
    """
    got: dict[str, Any] = dict.fromkeys(jobs)
    answers: queue.SimpleQueue = queue.SimpleQueue()

    def work(name: str, test: Callable[[], Any]) -> None:
        try:
            answers.put((name, test()))
        except Exception:  # it could not be tested here
            answers.put((name, None))

    for name, (test, _) in jobs.items():
        threading.Thread(target=work, args=(name, test), daemon=True).start()
    end = time.perf_counter() + limit
    waiting = set(jobs)
    while waiting:
        try:
            name, value = answers.get(timeout=max(0.0, end - time.perf_counter()))
        except queue.Empty:
            return got | {name: jobs[name][1] for name in waiting}
        got[name] = value
        waiting.remove(name)
        if enough(got):
            break
    return got


def address(server: str) -> tuple[str, int]:
    """"http://proxy.example:8080" -> ("proxy.example", 8080)."""
    host, _, port = server.split("://")[-1].rstrip("/").rpartition(":")
    return (host.strip("[]"), int(port)) if host and port.isdigit() else (port, 80)


def page(host: str, path: str, expected: bytes, proxy: str = "") -> str:
    """"ok", "changed" (the network answered instead of the site), "refused" (the proxy answered,
    but without the page) or "none"."""
    import http.client

    name, _, port = host.partition(":")
    at, target = (address(proxy), f"http://{host}{path}") if proxy else (
        (name, int(port or 80)), path)
    conn = http.client.HTTPConnection(*at, timeout=LIMIT_S)
    try:
        conn.request("GET", target, headers={"Host": host, "User-Agent": "Reflex",
                                             "Cache-Control": "no-cache", "Connection": "close"})
        answer = conn.getresponse()
        body = answer.read(4096)
    except (OSError, http.client.HTTPException):
        return "none"
    finally:
        conn.close()
    if answer.status == 200 and expected in body:
        return "ok"
    if answer.status in (200, 301, 302, 303, 307, 308, 511):
        return "changed"
    return "refused" if proxy else "none"


def answers(host: str, port: int, limit: float = LIMIT_S) -> bool:
    try:
        socket.create_connection((host, port), timeout=limit).close()
        return True
    except OSError:
        return False


def resolves(host: str) -> bool:
    try:
        return bool(socket.getaddrinfo(host, 80))
    except OSError:
        return False


def _best(values: list[Any]) -> Any:
    """One good answer is enough: a single site can be down or blocked."""
    return next((v for v in ("ok", True, "changed", "refused", "none", False) if v in values), None)


def network(proxy: str = "", more: dict[str, Callable[[], Any]] | None = None) -> dict[str, Any]:
    """Facts about the way to the internet. ``more``: what only the adapter can read."""
    start = time.perf_counter()
    jobs: dict[str, tuple[Callable[[], Any], Any]] = {
        **{f"page {host}": (partial(page, host, path, text, proxy), "none")
           for (host, path), text in PAGES.items()},
        **{f"names {host}": (partial(resolves, host.partition(":")[0]), False)
           for host, _ in PAGES},
        **{f"address {host}:{port}": (partial(answers, host, port), False)
           for host, port in ADDRESSES},
        **{name: (read, None) for name, read in (more or {}).items()}}
    if proxy:
        jobs["proxy_answers x"] = partial(answers, *address(proxy)), False
        jobs |= {f"direct {host}": (partial(page, host, path, text), "none")
                 for (host, path), text in PAGES.items()}

    def loads(got: dict[str, Any]) -> bool:
        return any(got[f"page {host}"] == "ok" for host, _ in PAGES)

    got = together(jobs, enough=loads)
    facts = {name: got[name] for name in more or {}}
    for kind in ("page", "direct", "names", "address", "proxy_answers"):
        facts[kind] = _best([v for name, v in got.items() if name.startswith(kind + " ")])
    return {**facts, "proxy": proxy, "ms": round((time.perf_counter() - start) * 1000)}
