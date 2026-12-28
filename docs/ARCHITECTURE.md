# Reflex architecture: a guide to the code

This guide is for the two of us (and anyone reviewing the project). It follows one request through the code and says which file does what. Read it next to the proposal, Section 4 and Appendix A.

## 1. Follow one request

Example: `reflex run "Make a folder called CSE499 on the Desktop and move every PDF from Downloads into it"`

| # | What happens | File / function |
|---|---|---|
| 1 | The CLI parses arguments, builds the agent and runs the request in a worker thread, so Ctrl+C can trigger the kill switch | `reflex/cli/main.py` → `handle_with_killswitch` |
| 2 | `build_reflex` wires config, adapter, SQLite, model client and router | `reflex/app.py` |
| 3 | The router starts an episode row. The request guard checks the text for Blocked categories (formatting drives, system files, ...); this request passes. Then the router climbs the ladder | `reflex/core/router.py` → `Router.handle`, `reflex/safety/guard.py` |
| 4 | **R0 Match.** Each skill trigger becomes a regex with one named group per slot. No match, so on to R1 | `reflex/memory/skills.py` → `SkillStore.match` |
| 5 | **Perceive.** A small structured state summary: OS, which standard folders exist | `reflex/perception/state.py` |
| 6 | **R1 Plan.** One call to the model client, which returns a JSON plan. The system prompt (instructions + compact tool catalogue) is built once at start-up; with the local Qwen model Ollama keeps it processed between calls, and the reply is held to a grammar built from the catalogue (`reflex/llm/grammar.py`) | `reflex/core/planner.py`, `reflex/llm/client.py` (`offline.py` when no model is configured) |
| 7 | **Validate.** Tools exist, argument names are valid, Pydantic checks literal arguments, `$s2.paths` references become dependencies, no cycles | `reflex/core/validate.py` → `validate_plan` |
| 8 | **Check.** The Safety Shield rates every step. Any BLOCKED step means the whole plan is refused | `reflex/safety/policy.py` → `SafetyShield.check_plan` |
| 9 | **Act.** Steps are grouped into waves (s1 and s2 run in parallel, s3 waits). For each step: resolve references, validate, check the Shield again with real values (4 files, so Confirm), run, journal the inverse, verify | `reflex/core/executor.py` → `Executor.run` / `_run_step` |
| 10 | **Verify.** `files.move` checks that every new path exists and every old path is gone | `reflex/tools/files.py` → `_verify_move`, `reflex/core/verifier.py` |
| 11 | **Log.** Episode row plus one row per step, with timings for match / perceive / plan / act / verify / network | `reflex/memory/episodes.py` |
| 12 | **Learn.** In a background thread, the compiler turns `CSE499` into `{folder}`, `PDF` into `{ext}` and the folder words into `{location}`. It checks that the template re-creates the original plan exactly, then saves a *candidate* skill | `reflex/learning/compiler.py` → `compile_run` |

The next request, "… called Lab5 …", matches the template at step 4. The skill is turned into a plan (`Skill.to_plan`), checked, executed and verified, with zero model calls. Success promotes the skill from *candidate* to *active*.

## 2. The contracts (Appendix A.2)

| Contract | Defined in | Notes |
|---|---|---|
| `Risk` (SAFE / CONFIRM / BLOCKED) | `core/schemas.py` | |
| `Step`, `Plan` | `core/schemas.py` | `Plan.needs` signals escalation to R2 / R3 |
| `Tool` | `tools/registry.py` | name, description, Pydantic args, risk, os, run, verify, undo |
| `Adapter` | `adapters/base.py` | `capabilities`, `observe`, `a11y_tree`, `screenshot` + every OS action |
| `ToolResult` | `core/schemas.py` | `inverse` is what the undo journal stores |
| `EpisodeResult` | `core/schemas.py` | what the CLI prints and the benchmark reads |

On a real desktop, the Shield raises `apps.open` and `files.open` to Confirm because a file association can start a program. The sandbox simulates launches. Approval applies to learned skills too.

## 3. Adding a tool

1. Pick the area file in `reflex/tools/` (or create one and import it in `reflex/tools/__init__.py`).
2. Write a Pydantic args model, a `run`, a `verify` that **reads the state back**, and an `undo` if the change is reversible. `run` returns `ToolResult(inverse=...)`.
3. Decorate `run` with `@register("area.name", "description shown to the planner", Args, risk=..., verify=..., undo=...)`.
4. If it needs the OS, add a method to `adapters/base.py` and implement it in `windows.py`, `linux.py` **and** `sandbox.py`.
5. Add sample arguments in `tests/test_tools.py::SAMPLE_ARGS`. The test fails until you do.
6. Optional: teach the offline planner a phrase for it (`reflex/llm/offline.py`, an `@intent(...)` function).

## 4. Data model (Appendix A.3)

SQLite file `~/.reflex/reflex.db` (or `<sandbox>/.reflex/reflex.db`). Tables: `skills`, `episodes`, `steps`, `undo_journal`, `forged_tools`. Schema and comments are in `reflex/memory/db.py`.

## 5. Skill lifecycle (Figure 4)

```text
verified R1 run ──compile──► candidate ──2nd verified success / pin──► active
                                                                         │
                         recompiled + re-verified ◄── demoted ◄── 2 failed replays in a row
```

* Candidates may replay at R0 (`candidate_replay = true`). Every replay is verified, so a bad candidate is caught at once.
* A failed replay is undone and the request falls back to R1. The user still gets the result.
* Slots remember the *shape* of their value (`int`, `dotted`, `word`, `str`), so `open {url}`, learned from "open github.com", cannot capture "open calculator". Free text at the end of a request ("… saying finish the report") is one `str` slot.
* If the same task comes back with a value of a wider shape ("Close the text editor" after "Close the calculator"), the compiler widens the slot of the existing skill instead of adding a duplicate.

## 6. The benchmark and the baseline

| Part | File | Notes |
|---|---|---|
| Task files | `bench/tasks/dev/*.yaml` (15), `bench/tasks/safety/*.yaml` (13) | setup, request, optional `repeat_request`, executable checks; `requires: R2` marks an expected failure |
| Runner | `bench/run.py` | fresh sandbox per task and condition, five runs with `--repeats 4`, simulated model wait with `--call-ms` |
| B2 Tool-ReAct | `reflex/baselines/tool_react.py` | same tools, executor and Shield as Reflex; one model call per step, no skills, no parallel waves |
| Analysis | `bench/analyze.py`, `bench/plot.py` | medians with bootstrap CIs, the Reflex-vs-B2 comparison, the learning curve, report tables, the SVG figure |

## 7. Where the time goes, and what keeps it low

* **Model calls.** R0 makes none. R1 normally makes one planning call and can ask for one repair after failure. With the local model, R1 is one call to Qwen3 8B through Ollama: thinking off, a fixed context window, the model loaded in the background at start-up, the output held to our grammar, and a plan of about 60 tokens (about 0.85 s on a laptop GPU). Optional hosted Claude uses a fast tier, a cached prompt and a reused connection (`LLMClient.anthropic_request`).
* **Local overhead** is about 1–2 ms per request in the benchmark. The database uses write-ahead logging (`memory/db.py`), trigger patterns are compiled once (`memory/skills.py`), fuzzy matching uses RapidFuzz, the executor keeps one thread pool, and the compiler runs in the background after the result is returned.

## 8. What was a stub in CSE499A, and what became of it

| Component | File | Now (CSE499B) |
|---|---|---|
| R2 accessibility tree | `perception/a11y_windows.py`, `a11y_linux.py`, `Adapter.a11y_tree` | Built: reads and uses the controls of a window (`perception/desktop.py`), and web pages in Reflex's own browser (`perception/page.py`). Speculative perception was not built |
| R3 vision | `perception/screen.py`, `Adapter.screenshot` | Built: a local vision model finds the control, and one click is made after a yes |
| Tool Forge | `learning/forge.py` | Built: `reflex forge` writes, checks, tries and keeps a tool. It can only run the commands in `safety/commands.py` |
| Habit Radar | `learning/habits.py` | Frequent request / pair counting (`reflex habits`) |
| Voice input | n/a | Stretch goal |
