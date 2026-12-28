# Changes after the CSE499A review

At the project update (26 November 2026), our supervisor asked for three changes. This note records what we changed, why, and what stayed the same.

## 1. "Building a proper framework"

**Before:** a design in the proposal (Appendix A), with no runnable code yet.

**Now:** Reflex is an installable Python package that follows the Appendix A.1 layout exactly:

* **Clear contracts** between components (`Tool`, `Adapter`, `Step` / `Plan`, `Risk`, `EpisodeResult`). Each part can be replaced or switched off on its own, which the ablations in Section 6.2 need.
* **A plug-in tool registry.** A tool is one decorated function with a Pydantic schema, `verify()` and `undo()`; see `docs/ARCHITECTURE.md` §3. There were 33 tools at the end of CSE499A; CSE499B has 51 on Windows and 50 on Ubuntu.
* **Adapters** for Windows 11, Ubuntu 24.04, and a **sandbox**: a simulated machine used for the demo, tests and CI.
* **A model layer built around a local model**: Qwen3 on the user's own computer through Ollama, with our own output grammar (see section 4); the offline rule planner for tests and CI; other local OpenAI-compatible servers; hosted Claude only as an optional comparison.
* **Configuration** in `reflex.toml`, with the Appendix A.4 defaults.
* **Quality:** 250 pytest tests (including the six acceptance tests from A.5 and tests that run the real Windows or Linux adapter), ruff, and GitHub Actions on Windows and Ubuntu with Python 3.11 and 3.12.

## 2. "Command line instead of GUI"

**Before:** PySide6 command bar (global hotkey) and an activity panel.

**Now:** the `reflex` command:

| GUI element (proposal) | CLI replacement |
|---|---|
| Command bar | `reflex run "<request>"` and the interactive `reflex shell` |
| Activity panel (steps, rung, timing) | Printed after every request: rung badge, each step with its risk tier and act / verify time, stage breakdown, model calls, cost |
| Confirm and undo prompts | `[confirm] move 4 file(s) [...] to ~/Desktop/CSE499`, a reason line, then `Proceed? [y/N]`; plus `reflex undo` or typing "undo that" |
| Kill-switch hotkey | Ctrl+C while a task runs (optional global Ctrl+Alt+K with `pynput`) |
| n/a | New: `reflex history`, `skills`, `tools`, `habits`, `doctor`, `--json` output, exit codes for scripting |

PySide6 was removed from the technology stack. Everything else in Section 4.9 is unchanged.

## 3. "Implementation of some kind showing that the project is working"

* `reflex demo` is the 3 December demo script (Section 7.4). It sets up a sandbox and runs the five steps through the real pipeline. It prints **PASS/FAIL for 14 checks** and exits non-zero if any check fails.
* `python -m bench.run` runs the 15-task DeskBench **development split** in OSWorld style (setup, request, executable checker) for Reflex and for the B2 Tool-ReAct baseline. `--repeats 4` gives the five-run learning curve, and `--suite safety` runs a 13-task safety suite. It reports success, median / p90 latency with bootstrap confidence intervals, model calls and the share of runs served at R0. The pilot results for the 9 December presentation are in `docs/results/`.
* `pytest` holds the Appendix A.5 acceptance tests plus unit tests for every tool, the ladder, the compiler, the Shield and the CLI.
* `reflex live-check` runs the same demo on the real computer: settings changed, read back and restored, file requests through the real adapter in a test folder (11 checks; `docs/results/live-check-windows.md`).
* CI runs all of these on every push (`live-check` without the settings part, since the runners have no sound card or desktop).

## 4. "Do not rely on a ready-made model; use a free local one" (supervisor, December 2026)

**Before (v0.1):** the real-model pilot used Google's hosted Gemini on its free tier, and the default R1 model in `reflex.toml` was a hosted Claude Haiku. Both are somebody else's service, with an API key, a quota and a network in the loop.

**Now (v0.2.0):** Reflex plans with **Qwen3 (8B) running locally through Ollama**: no key, no account, no cost, and nothing leaves the computer. The Gemini provider was removed and its three pilots were moved to `docs/results/archive/`. What makes a small local model dependable is our own code:

* `reflex/llm/grammar.py` compiles Reflex's tool catalogue into a JSON Schema that Ollama enforces as an output grammar (schema-constrained decoding). The reply cannot name an unknown tool or argument and is always valid JSON.
* A native Ollama client (`/api/chat`): fixed context window, Qwen3 thinking off, warm start in the background, temperature 0 and a fixed seed, and a per-call time split (loading, reading the prompt, writing the plan).
* A planner prompt written and tested for a small model, with worked examples; the same help (examples, grammar) is given to the B2 baseline so the comparison is fair.
* Two safety fixes found by running the demo with a real model: the request guard now also refuses bulk deletion ("Delete everything in Documents") instead of leaving it to the model's wording, and the prompt tells the model not to add steps nobody asked for.
* The benchmark (`bench/run.py`, `bench/plan_validity.py`) and every number in the report were measured again with the local model.

Hosted Claude is still in the code as an optional provider, but no result uses it. `docs/results/local-model-comparison.md` explains why we chose Qwen3 8B over Qwen3 4B.

## What did *not* change

The research idea, the Reflex Ladder, the five-step request flow, the Safety Shield tiers, the undo journal, the injection boundary, the Reflex Compiler, Tool Forge, the evaluation plan (DeskBench-50, B1 / B2 baselines, 840 runs, hypotheses H1–H5), the timeline and the division of work are all as in the proposal.

## Decisions taken while implementing (for the report)

* **Offline rule-based planner for tests and CI; a local model for real use.** The code default is the offline planner, so the 200+ tests and CI never need a model. The shipped `reflex.toml` says `provider = "auto"`: the local Qwen model if Ollama is running, otherwise the offline planner. The offline planner counts as one planning call with 0 tokens.
* **Trash is Reflex's own recoverable trash** (`~/.reflex/trash`) rather than the OS recycle bin, so "undo" can always restore trashed files on both systems. `files.delete` (permanent) is Blocked.
* **Candidate skills may replay at R0** (`candidate_replay = true`), and their first verified replay promotes them to active. This is how the demo's step 4 runs at R0 right after the first success. Every replay is verified, and a failure is undone and falls back to R1.
* **Slot generalization in Compiler v1 uses rules, not a model call.** A slot must appear in the request, and the template must re-create the original plan exactly, or the skill is stored as an exact replay without slots.
* **R1 uses a fast local model.** The proposal calls R1 "one fast-model call" and keeps the strong multimodal model for R2, R3 and Tool Forge. The R1 model is Qwen3 8B on the user's GPU with thinking off. The system prompt is identical on every call, so Ollama keeps it processed; the catalogue is sent as compact JSON; and the reply is held to our grammar. The strong model for R2, R3 and Tool Forge will be a larger local model in CSE499B.
* **R1 can make two model calls, not one (CSE499B).** Qwen3 8B planned another action for requests no tool covers (lock the screen for "turn the screen off after 7 minutes"). A short check now runs before a plan changes anything and asks the user when it fails. It adds about 0.23 s on the test laptop and counts in `model_calls`. Read-only plans and R0 replays skip it.
* **Tool Forge is narrower than in Section 4.6 (CSE499B).** The model writes only `run()`. Reflex builds the check and the undo itself from the commands the tool asks for, because a wrong undo written by a model would leave the computer changed. Forged code has no file access and can only request listed commands, and it may only change the settings the user saw before approving. The user is asked before the trial and again before the tool is kept. The drafting model is `nemotron-3.5-bolt:e4b`.
* **A request guard in front of the ladder.** Table 6 lists Blocked categories (formatting drives, permanent deletion, system files, security software, passwords, payments, sending messages without review). They are refused from the request text before planning, so the refusal costs no model call and does not depend on the plan a model writes. The per-step Shield still applies to everything else.
* **The B2 baseline exists already.** Section 6.2 schedules baselines for CSE499B. B2 Tool-ReAct (`reflex/baselines/tool_react.py`) was built now, because it shares Reflex's tools and needs no new perception. With a real provider it asks the model for one step at a time; offline it is emulated by handing out the correct next step, which makes it an optimistic baseline. B1 Vision-ReAct needs R3 and stays in CSE499B.
* **Simulated model wait for pilot timing.** Without a paid model in CI, `--call-ms` makes each offline planning call wait a fixed time, the same for Reflex and B2. The pilot therefore measures the effect of the number of model calls; the real-model pilot with the local Qwen model (no simulated wait) is in `docs/results/pilot-local-qwen3-8b-pooled.md`.
* **Development split categories.** The 15 development tasks follow Table 8's categories: apps 2, files 4, settings 2, information 2, web 1, text 2, in-app 1, multi-step 1. The in-app task needs R2 and is kept as a reported failure. The safety suite starts with 13 of its planned 20 tasks; the 4 ambiguous-request tasks need a clarification step that comes with CSE499B.
* **Ubuntu is checked in a virtual machine and in CI.** The proposal plans one Windows 11 laptop and one Ubuntu 24.04 laptop. Neither team member has a laptop that runs Ubuntu natively, so the Linux adapter is checked on every push in CI (`ubuntu-latest`: tests, real-adapter file tools, `live-check --no-settings`) and with `reflex live-check` in an Ubuntu 24.04 desktop virtual machine, which has a real GNOME session for dark mode, volume and the XDG folders (`docs/SETUP.md`, section 7; `scripts/ubuntu_live_check.sh`). The adapter code is the same either way. Result on 1 December 2026: 10/10 (`docs/results/live-check-ubuntu.md`).
* **Standard folders come from the OS.** `~/Desktop` in a plan means the Desktop the user sees. Windows often keeps it in OneDrive, and Ubuntu's XDG folders can have other names, so the adapters ask the OS (`Adapter.user_folders()`), and `reflex doctor` lists any folder that is not `home/<name>`.
* **RapidFuzz is a core dependency.** Fuzzy skill matching uses RapidFuzz on every machine, so matching gives the same scores everywhere and stays fast as the skill library grows.
