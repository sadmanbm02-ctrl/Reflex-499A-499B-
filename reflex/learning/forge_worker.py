"""
The process that runs forged code (Tool Forge).

Forged code never runs inside Reflex. This process gets the code on stdin, with
only a few built-ins, and every ``ctx.cmd`` goes back to Reflex, which decides
whether to run it. Reflex kills the process on Stop or time-out. It is not a
security sandbox on its own: the static check in ``forge.py`` comes first.

stdin:  {"code": ..., "args": {...}}, then one {"ok":, "out":} per command
stdout: CMD [argv] | RESULT {...} | ERROR message
"""

from __future__ import annotations

import builtins
import json
import re
import sys

SAFE_NAMES = frozenset({
    "abs", "all", "any", "bool", "dict", "divmod", "enumerate", "filter", "float", "int",
    "isinstance", "iter", "len", "list", "map", "max", "min", "next", "print", "range",
    "repr", "reversed", "round", "set", "sorted", "str", "sum", "tuple", "zip",
    "Exception", "IndexError", "KeyError", "RuntimeError", "TypeError", "ValueError",
    "ZeroDivisionError",
})


def find(pattern: str, text: str) -> list:
    """``re.findall`` for forged code, which cannot import."""
    return re.findall(pattern, str(text))


class _Ctx:
    __slots__ = ()

    def cmd(self, argv: list) -> str:
        print("CMD " + json.dumps(argv), flush=True)
        reply = json.loads(sys.stdin.readline())
        if not reply["ok"]:
            raise RuntimeError(reply["out"])
        return reply["out"]


def main() -> None:
    request = json.loads(sys.stdin.readline())
    safe = {name: getattr(builtins, name) for name in SAFE_NAMES}
    safe["print"] = lambda *args, **kwargs: None  # stdout carries the protocol
    try:
        space = {"__builtins__": safe, "find": find}
        exec(compile(request["code"], "<forged>", "exec"), space)  # checked before
        result = space["run"](request["args"], _Ctx())
        print("RESULT " + json.dumps(result), flush=True)
    except BaseException as exc:
        print("ERROR " + " ".join(f"{type(exc).__name__}: {exc}".split())[:500], flush=True)


if __name__ == "__main__":
    main()
