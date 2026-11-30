# Changes after the CSE499A review

At the project update (26 November 2026), our supervisor asked for three changes. This note records what we changed, why, and what stayed the same.

## 1. "Building a proper framework"

**Before:** a design in the proposal (Appendix A), with no runnable code yet.

**Now:** Reflex is an installable Python package that follows the Appendix A.1 layout exactly:

* **Clear contracts** between components (`Tool`, `Adapter`, `Step` / `Plan`, `Risk`, `EpisodeResult`). Each part can be replaced or switched off on its own, which the ablations in Section 6.2 need.
* **A plug-in tool registry.** A tool is one decorated function with a Pydantic schema, `verify()` and `undo()`; see `docs/ARCHITECTURE.md` §3. There are 33 tools today.
* **Adapters** for Windows 11, Ubuntu 24.04, and a **sandbox**: a simulated machine used for the demo, tests and CI.
* **A provider-agnostic model layer**: offline rule planner (default), Claude through the Anthropic SDK, or any OpenAI-compatible server such as Ollama.
* **Configuration** in `reflex.toml`, with the Appendix A.4 defaults.
* **Quality:** 97 pytest tests (including the six acceptance tests from A.5), ruff, and GitHub Actions on Windows and Ubuntu with Python 3.11 and 3.12.

## 2. "Command line instead of GUI"

**Before:** PySide6 command bar (global hotkey) and an activity panel.

**Now:** the `reflex` command:

| GUI element (proposal) | CLI replacement |
|---|---|
| Command bar | `reflex run "<request>"` and the interactive `reflex shell` |
| Activity panel (steps, rung, timing) | Printed after every request: rung badge, each step with its risk tier and act / verify time, stage breakdown, model calls, cost |
| Confirm and undo prompts | `[confirm] move 4 file(s) [...] to ~/Desktop/CSE499 — Proceed? [y/N]`, plus `reflex undo` or typing "undo that" |
| Kill-switch hotkey | Ctrl+C while a task runs (optional global Ctrl+Alt+K with `pynput`) |
| n/a | New: `reflex history`, `skills`, `tools`, `habits`, `doctor`, `--json` output, exit codes for scripting |

PySide6 was removed from the technology stack. Everything else in Section 4.9 is unchanged.

## 3. "Implementation of some kind showing that the project is working"

* `reflex demo` is the 3 December demo script (Section 7.4). It sets up a sandbox and runs the five steps through the real pipeline. It prints **PASS/FAIL for 14 checks** and exits non-zero if any check fails.
* `python -m bench.run` is a 14-task DeskBench **development** suite in OSWorld style: setup, request, executable checker. It runs each task cold and then warm, and reports success, median / p90 latency, model calls and the share of runs served at R0.
* `pytest` holds the Appendix A.5 acceptance tests plus unit tests for every tool, the ladder, the compiler, the Shield and the CLI.
* CI runs all three on every push.

## What did *not* change

The research idea, the Reflex Ladder, the five-step request flow, the Safety Shield tiers, the undo journal, the injection boundary, the Reflex Compiler, Tool Forge, the evaluation plan (DeskBench-50, B1 / B2 baselines, 840 runs, hypotheses H1–H5), the timeline and the division of work are all as in the proposal.

## Decisions taken while implementing (for the report)

* **Offline rule-based planner as the default R1 provider.** The system runs, and is tested, with no API key, which fits the BDT 4,000 budget and the "use local models during development" plan. It is counted as one planning call with 0 tokens. The real latency study uses hosted models.
* **Trash is Reflex's own recoverable trash** (`~/.reflex/trash`) rather than the OS recycle bin, so "undo" can always restore trashed files on both systems. `files.delete` (permanent) is Blocked.
* **Candidate skills may replay at R0** (`candidate_replay = true`), and their first verified replay promotes them to active. This is how the demo's step 4 runs at R0 right after the first success. Every replay is verified, and a failure is undone and falls back to R1.
* **Slot generalization in Compiler v1 uses rules, not a model call.** A slot must appear in the request, and the template must re-create the original plan exactly, or the skill is stored as an exact replay without slots.
