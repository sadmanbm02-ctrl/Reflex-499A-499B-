"""
Reflex - a self-learning, low-latency desktop autopilot for Windows and Linux.

CSE499A / CSE499B, North South University, Section 11, Group 7.

The package is organised exactly like the repository layout in Appendix A.1
of the proposal:

    reflex/core        router (the Reflex Ladder), planner, executor, verifier, schemas
    reflex/tools       the built-in tool catalogue (apps, files, settings, ...)
    reflex/adapters    OS adapters: Windows 11, Ubuntu 24.04 and a sandbox (simulated OS)
    reflex/perception  structured state now; accessibility tree / screenshot in CSE499B
    reflex/memory      SQLite database, skill library, episode log, undo journal
    reflex/learning    Reflex Compiler, Tool Forge (static checks), Habit Radar
    reflex/safety      Safety Shield (risk tiers), injection boundary, kill switch
    reflex/llm         local Qwen model client (Ollama), grammar, offline rule planner
    reflex/cli         the command-line interface (replaces the PySide6 GUI)

Start reading at ``reflex/core/router.py`` - it is the heart of the system.
"""

__version__ = "1.1.0.dev0"
