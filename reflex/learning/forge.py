"""
Tool Forge - the agent extends its own tool library, safely (Section 4.6, C3).

Pipeline (Figure in Section 4.6):

    1 Draft       the strong model writes a Python tool from a template,
                  including its own verify() and undo()           (CSE499B)
    2 Static check an AST scan rejects banned calls               (implemented here)
    3 Dry run     sandboxed subprocess with a timeout: read state, run the tool,
                  verify it, run undo()                            (CSE499B)
    4 Approve     the user sees code, risk tier and dry-run result (CSE499B)
    5 Adopt       joins the registry as "unproven"; trusted after
                  ``forge_trust_uses`` (3) verified uses           (CSE499B)

Forged tools always start in the Confirm tier.

Step 2 is implemented now because it is pure Python and easy to test: it
catches the most dangerous drafts before anything is ever executed.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, field

from reflex.adapters.base import NotAvailableYet

# Calls a forged tool may never make.
BANNED_CALLS = {
    "eval", "exec", "compile", "__import__",  # running arbitrary code
    "rmtree",  # recursive deletes
    "system", "popen",  # unrestricted shells (os.system, os.popen)
}
# Modules that give network access or raw system access.
BANNED_MODULES = {"socket", "requests", "urllib", "http", "ftplib", "smtplib", "ctypes",
                  "winreg", "shutil.rmtree", "paramiko"}
# Absolute locations outside the user's folders.
FORBIDDEN_PATH_PREFIXES = ("c:\\windows", "c:/windows", "c:\\program files", "/etc", "/usr",
                           "/bin", "/boot", "/sys", "/proc")


@dataclass
class StaticReport:
    ok: bool
    problems: list[str] = field(default_factory=list)


def static_check(code: str) -> StaticReport:
    """Scan a drafted tool's source code without running it."""
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return StaticReport(False, [f"syntax error: {exc.msg} (line {exc.lineno})"])
    problems: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            name = (node.func.attr if isinstance(node.func, ast.Attribute)
                    else getattr(node.func, "id", ""))
            if name in BANNED_CALLS:
                problems.append(f"line {node.lineno}: call to {name}() is not allowed")
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] in BANNED_MODULES:
                    problems.append(f"line {node.lineno}: import {alias.name} is not allowed")
        elif isinstance(node, ast.ImportFrom):
            if (node.module or "").split(".")[0] in BANNED_MODULES:
                problems.append(f"line {node.lineno}: import from {node.module} is not allowed")
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            low = node.value.lower()
            if low.startswith(FORBIDDEN_PATH_PREFIXES):
                problems.append(f"line {node.lineno}: writes outside the user's folders "
                                f"({node.value!r})")
    has = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
    for required in ("run", "verify", "undo"):
        if required not in has:
            problems.append(f"missing function {required}()")
    return StaticReport(not problems, problems)


def draft_tool(description: str) -> str:
    """Step 1 (model drafts a tool) - CSE499B."""
    raise NotAvailableYet("Tool Forge drafting is planned for CSE499B (feature freeze 21 Feb).")
