# HANDOFF: full project context

This file holds everything needed to continue Reflex without the original chat. Give it to a teammate, a TA, or an AI assistant, together with the repo. It says what was asked, what was built and where, which decisions were made and why, which problems came up and how they were fixed, what has been verified, and what comes next.

Last updated: 30 November 2026 (after commit `b51dc02`; CI green).

---

## 1. Project in one paragraph

**Reflex** is a desktop agent for **NSU CSE499A/B** (Section 11, Group 7). The team is Sadman and Naeem (see the README for roles). The idea comes from OSWorld-Human, which found that agents spend most of their time waiting on large-model calls. Reflex cuts those calls with the **Reflex Ladder**:

* **R0 Reflex:** replay a learned or built-in skill. 0 model calls.
* **R1 Plan:** one planning call that returns the whole plan as a dependency graph, run in parallel waves.
* **R2 Ground:** accessibility tree. CSE499B.
* **R3 See:** screenshot. CSE499B.

Every request goes through **Match → Plan → Check → Act → Learn**. A **Safety Shield** (SAFE / CONFIRM / BLOCKED), an **undo journal**, an **injection boundary** and a **kill switch** keep the user in control. The **Reflex Compiler** turns verified R1 runs into reusable skills.

Repository (public): https://github.com/sadmanbm02-ctrl/Reflex-499A-499B-

Original proposal and slides: `docs/proposal/`. They include student IDs, so remove them if they should not be public.

---

## 2. What the supervisor asked for (project update review), and how each item was done

| # | Request | What was done | Where |
|---|---|---|---|
| 1 | "Building a proper Framework" | An installable Python package (`reflex-desktop`, import name `reflex`) with clear contracts: Tool, Adapter, Step/Plan, Risk, EpisodeResult. It has a plug-in tool registry (33 tools), Windows/Linux/sandbox adapters, a provider-agnostic LLM layer, TOML config, 97 tests, ruff and CI | `reflex/`, `docs/ARCHITECTURE.md` |
| 2 | "Command line instead of GUI" | PySide6 was replaced by the `reflex` CLI: `run`, `shell`, `undo`, `history`, `skills`, `tools`, `habits`, `demo`, `bench`, `doctor`, `config`. Ctrl+C is the kill switch. It has confirm prompts, `--json` output, and exit codes 0/1/2 | `reflex/cli/`, `docs/CLI.md` |
| 3 | "Implementation showing the project is working" | `reflex demo` (14 self-checking PASS/FAIL checks in a sandbox), `python -m bench.run` (14-task DeskBench dev suite, cold and warm), and pytest acceptance tests. All run in CI | `reflex/cli/demo.py`, `bench/`, `tests/`, `docs/DEMO.md` |

The rest stays as in the proposal: research idea, ladder, five-step flow, Shield tiers, undo, injection boundary, Compiler, Tool Forge, evaluation plan (DeskBench-50, B1/B2 baselines, 840 runs, H1–H5), timeline and roles. `docs/CHANGES_FROM_PROPOSAL.md` records the changes for the report.

The user also asked for **comments in the code that both teammates can follow**. Every module has a docstring that names its purpose and the proposal section it implements, and the non-obvious parts have *why* comments.

---

## 3. How to run it

```bash
python -m venv .venv
```

Activate it (`.venv\Scripts\activate` on Windows, `source .venv/bin/activate` on Ubuntu), then:

```bash
pip install -e ".[dev]"
```

```bash
reflex demo
```

```bash
pytest
```

```bash
ruff check .
```

```bash
python -m bench.run
```

```bash
reflex --sandbox shell
```

* `--sandbox [DIR]` runs on a simulated machine: a JSON state file plus a private `home/` folder. Real files and settings are never touched. Use it for the demo, the tests, CI and experiments.
* Without `--sandbox`, the real OS adapter is used (Windows 11 or Ubuntu 24.04). Run `reflex doctor` to see what works on the machine.
* Python **3.11 or newer** is required (the code uses `tomllib`).
* Optional extras:
  * `[llm]` anthropic SDK
  * `[match]` rapidfuzz
  * `[embeddings]`
  * `[hotkey]` pynput, for a global Ctrl+Alt+K
  * `[windows]` pycaw, comtypes, pywin32, pyperclip
  * `[linux]`

### Using a real model

* The default in `reflex.toml` is `provider = "offline"`: a rule-based planner, so no key and no cost.
* For Claude: set `provider = "anthropic"` (model `claude-opus-5-5`, effort `low`), run `pip install -e ".[llm]"`, and set `ANTHROPIC_API_KEY` as an environment variable or in the OS keyring. **Never commit keys.**
* For a local Ollama model: `provider = "openai_compat"` and `base_url = "http://localhost:11434/v1"`.
* A budget guard stops calls at **BDT 4000** (`[budget]` in `reflex.toml`, 122 BDT per USD).

---

## 4. Repository map

```text
reflex.toml                 default config (Appendix A.4 thresholds, safety, budget, llm)
pyproject.toml              package, extras, `reflex` script, ruff (line length 100)
.github/workflows/ci.yml    Windows + Ubuntu × Py 3.11/3.12: ruff, pytest, reflex demo, bench
README.md                   overview, quick start, ladder, architecture, proof, roadmap, team
HANDOFF.md                  this file
CONTRIBUTING.md             setup, pre-push checks, branches/reviews, code style, ownership
docs/ARCHITECTURE.md        one request traced through the code; contracts; adding a tool
docs/CHANGES_FROM_PROPOSAL.md  the 3 changes + implementation decisions
docs/CLI.md                 command reference
docs/DEMO.md                3 December demo guide + talking points
docs/proposal/              original proposal PDF + update PPTX

reflex/
  config.py      Config/LLMConfig; search order --config, $REFLEX_CONFIG, ./reflex.toml, ~/.reflex/reflex.toml
                 env overrides REFLEX_HOME, REFLEX_PROVIDER
  app.py         build_reflex(): wires config, adapter, SQLite, LLM client, router; seeds built-in skills
  core/
    schemas.py   Risk, Rung, Step, Plan(needs, reason), ToolResult(inverse), StepRecord, EpisodeResult
    context.py   RunContext (resolve paths, pretty(), is_inside_home)
    validate.py  plan validation, $sN.field refs -> deps, cycle check, waves(), resolve_refs()
    planner.py   R1: prompt = prompts/planner.md + tool catalogue; parse + one repair (not offline)
    executor.py  waves in a thread pool; per step: kill switch, resolve, validate, Shield, confirm, run,
                 journal inverse, verify
    verifier.py  calls each tool's verify()
    router.py    the ladder: R0 match -> R1 plan -> (R2/R3 stubs) ; undo ("undo that"); learn in background
  tools/         33 tools across files, settings, apps, info, power, web, clipboard, notify
                 registry.py: @register(name, desc, Args, risk, verify, undo)
  adapters/      base.py (Adapter ABC), sandbox.py, windows.py, linux.py, shared.py
  perception/    state.py (structured state); a11y_windows/a11y_linux/screen.py are CSE499B stubs
  memory/        db.py (SQLite schema), skills.py (SkillStore, slots, matching), builtin_skills.py (13),
                 episodes.py, undo.py
  learning/      compiler.py (Compiler v1), forge.py (AST safety check; drafting is a stub), habits.py
  safety/        policy.py (SafetyShield), scope.py (injection boundary), killswitch.py
  llm/           client.py (offline / anthropic / openai_compat, budget), offline.py (rule planner),
                 prompts/planner.md
  cli/           main.py (argparse), shell.py (REPL), display.py (colours/badges), demo.py (14 checks)
bench/           run.py, analyze.py, setup/, checkers/, tasks/dev/*.yaml (14 tasks)
tests/           97 tests: tools (every tool verify+undo), acceptance (A.5), ladder, safety,
                 compiler, planner, CLI
```

---

## 5. How the important parts work

### 5.1 Ladder and router (`core/router.py`)

1. **R0.** `SkillStore.match` turns each skill trigger into a regex with a named group per slot. If a skill matches and its preconditions hold, `Skill.to_plan` renders the plan and the executor runs it. 0 model calls.
2. **R1.** A speculative accessibility-tree thread starts. This is a no-op now because R2 is a stub. Then comes one planning call, validation, a static Shield check of the whole plan, and execution.
3. If the plan says `needs = "in_app"` or similar, the router escalates to R2 or R3. For now it reports "available in CSE499B".
4. A failed R0 replay is undone and falls back to R1. The user still gets the result.
5. After a verified R1 success, the compiler runs in a **background thread** (`wait_background()` in tests).
6. Stage timings (`match / perceive / plan / act / verify / network`) are stored on every episode. Undo is timed as `act`.

### 5.2 Plans and parallel waves (`core/validate.py`, `core/executor.py`)

* A plan is a list of steps `{id, tool, args, deps}`.
* An arg like `"$s2.paths"` or `"$s2.paths.0"` is a reference. Validation adds it as a dependency automatically.
* `waves()` groups independent steps, LLMCompiler style. Each wave runs in a `ThreadPoolExecutor`.
* References are resolved at run time. Pydantic checks literal args at plan time and resolved args at run time.

### 5.3 Safety (`safety/`)

* Each tool has a static tier.
* Dynamic rules can raise the tier:
  * a path outside home or in a system folder → BLOCKED
  * a bulk operation over 3 files → CONFIRM
  * overwriting a file → CONFIRM
  * a scope or injection violation → BLOCKED
* The Shield checks twice: the whole plan before anything runs, and each step again with its real resolved arguments.
* **Injection boundary:** tool output such as `files.read_text` is untrusted data. It is quoted and flagged if it looks like instructions. Destructive steps may only touch paths or apps that the *request* named. `ref_roots` maps `files.find` results back to their search roots, so the check also works at plan time.
* `files.delete` (permanent) is always BLOCKED. `files.trash` moves files to Reflex's own trash (`<data_dir>/trash`), so undo always works.
* **Kill switch:** a `threading.Event` checked between steps. The CLI runs each request in a worker thread, so Ctrl+C sets it. A global hotkey is optional (pynput).

### 5.4 Undo (`memory/undo.py`)

Every tool returns `ToolResult.inverse`, and the journal stores it. `reflex undo` or "undo that" replays the inverses newest-first through each tool's `undo()`. Folders created by `unzip` and `organize_by_type` are recorded too, so undo removes them.

### 5.5 Reflex Compiler v1 (`learning/compiler.py`)

* Tokens from the request that appear in the plan args become slots. For example, "Make a folder called **CSE499** on the **Desktop** and move every **PDF** from **Downloads**" becomes `{folder}`, `{location}` and `{ext}`.
* Filters `|lower`, `|upper` and `|cap` keep the user's spelling in each place it is used.
* Each slot records its shape: `int` (`\d+`), `dotted` (e.g. `github.com`), `word` (`\S+`) or `str`. So "open {url}" will not capture "open calculator".
* **Rule check:** the template must match the original request *and* re-render exactly the original plan. Otherwise the skill is saved as an exact replay with no slots.
* Preconditions are recorded as `path_exists`.
* No model call is used. That is a decision for v1; model-assisted generalization can come in CSE499B.

### 5.6 Skill lifecycle (`memory/skills.py`)

```text
verified R1 run ─compile─► candidate ─first verified replay / pin─► active
                                                                     │
                     recompiled on next R1 ◄── demoted ◄── 2 failed replays in a row
```

`candidate_replay = true` lets candidates run at R0. That is why demo step 4 is already R0. Tests confirm the observed behaviour: demotion on the 2nd failure, an immediate R1 recompile, and the 3rd run back at R0 with an active skill.

### 5.7 LLM layer (`llm/client.py`)

* **`offline`:** `llm/offline.py`. Rules are `@intent` regex functions, and requests are split into clauses ("… and …"). It knows locations (Desktop, Downloads, …), file categories, and in-app words (these set `needs = "in_app"`). It counts as 1 planning call with 0 tokens.
* **`anthropic`:** the official SDK, `client.beta.messages.create(...)` with `output_config={"effort": ...}`, the server-side fallback beta (`fallbacks="default"`), and a refusal check. Prices are in `reflex.toml` (4 / 20 USD per million tokens).
* **`openai_compat`:** plain `urllib` against `/chat/completions`, for Ollama and similar servers.
* API key lookup: OS keyring first, then the env var named in `api_key_env`.
* `BudgetExceeded` is raised once the BDT cap is reached.

---

## 6. Verified results (sandbox + offline planner)

| Check | Result |
|---|---|
| `ruff check .` | clean |
| `pytest` | **97 passed** |
| `reflex demo` | **14/14 checks passed** |
| Bench dev suite, cold | 100% success, median ≈ 11 ms, 0.86 model calls/task, 14% at R0 |
| Bench dev suite, warm | 100% success, median ≈ 4 ms, 0.07 model calls/task, 93% at R0 |
| Clean-venv `pip install .` + installed `reflex demo` | works |
| GitHub Actions run 46331768956 | **green** on windows-latest and ubuntu-latest × Python 3.11 and 3.12 |

**Honesty note for the report:** these numbers come from the sandbox and the offline planner. They show that the pipeline, the learning and the safety work. They are **not** the latency study. The real study (hosted models, real desktops, DeskBench-50, B1/B2 baselines, 840 runs, H1–H5) is CSE499B work.

---

## 7. Decisions made during implementation (and why)

1. **Offline rule planner as the default.** The project runs and is tested with no API key. This fits the BDT 4000 budget and the plan to develop with local models.
2. **Own recoverable trash** instead of the OS recycle bin, so undo behaves the same on both OSes.
3. **Candidates may replay at R0.** Every replay is verified, and a failure is undone and falls back to R1. The demo needs this so the second request runs at R0.
4. **Rule-based slot generalization** with a re-render check. It is deterministic and cheap, and an over-general template is impossible because of the check.
5. **SandboxAdapter.** It makes the demo safe on a projector laptop and makes CI possible.
6. **MIT license.** Change it if the course requires something else.
7. **Python ≥ 3.11, Pydantic v2, SQLite, argparse.** Few dependencies and easy installs on both lab OSes.

---

## 8. Problems hit and how they were fixed

| Problem | Fix |
|---|---|
| ruff E501 on long lines | line length set to 100; 6 lines wrapped by hand |
| Demo check "every run wrote stage timings" failed on undo | undo is now timed under the `act` stage |
| Confirm prompts showed absolute paths | a `where()` helper uses `ctx.pretty` to show `~/…` paths |
| Compiler split `notes.txt` into two tokens | TOKEN_RE now allows inner dots |
| Learned "Open {url}" captured "Open calculator" | slot shapes (int / dotted / word / str) |
| Undo of `unzip` left folders behind | unzip records every created folder and file |
| Undo of `organize_by_type` left category folders | `created_dirs` + `_undo_organize` |
| Demotion test was weak: the "broken" skill was Shield-blocked, not failing | the skill is broken with `$s1.missing_output`; the test asserts the real behaviour: demote on the 2nd failure, R1 recompile, then R0 again |
| `python -m venv -q` is not a valid flag | removed |

---

## 9. What is a stub (CSE499B) and the next steps

| Item | Status now | Next step |
|---|---|---|
| R2 accessibility tree | interface, escalation path, speculative thread | Windows UIA (`pywinauto`/`uiautomation`) and Linux AT-SPI (`pyatspi`) in `perception/a11y_*.py`; tools such as `ui.click(name)` and `ui.type` |
| R3 vision | interface and escalation path | screenshot plus a vision model; set-of-marks grounding |
| Tool Forge | AST static check (step 2 of 5) with tests | drafting, sandbox test, user approval, registration (`forged_tools` table) |
| Habit Radar | counts repeated requests and pairs (`reflex habits`) | propose skills and schedules |
| Embedding matcher | `EmbeddingMatcher` hook, `[embeddings]` extra | try it at the 0.82 threshold and compare with lexical matching |
| Latency study | not started | DeskBench-50 + B1/B2 baselines with a hosted model; 840 runs; test H1–H5 |
| Real-desktop tests | the Windows and Linux adapters are written but were checked only in CI (sandbox) | run `reflex doctor` and the demo requests on both laptops (`docs/DEMO.md` Option B) |
| Voice input | n/a | stretch goal |

Before the **3 December demo**: run `reflex demo` on the projector laptop once, and try Option B on a test account if there is time.

---

## 10. Working rules for anyone continuing

* Before pushing, run `ruff check .`, `pytest` and `reflex demo`. CI must be green before merging.
* Work on branches (`name/feature`). The other teammate reviews the pull request. Keep pull requests small.
* A new tool needs `verify()` that reads the state back and, if the change can be reversed, `undo()`. Add sample args to `tests/test_tools.py::SAMPLE_ARGS`. Steps are in `docs/ARCHITECTURE.md` §3.
* OS-specific code goes only in `reflex/adapters/`. Implement each new adapter method in `windows.py`, `linux.py` **and** `sandbox.py`.
* Never commit API keys, `.env`, `.reflex/` folders or databases (`.gitignore` covers them).
* Ownership is listed in `CONTRIBUTING.md`.

## 11. Notes on how this was produced

* The code was written with an AI coding assistant in a cloud session, working from the proposal PDF and the update slides. The shared claude.ai chat link the user provided could not be opened from the session, so its contents were not used.
* Commits are authored as "Claude", with a co-author trailer.
* To continue with an AI assistant, give it this file and the repo, and point it at §9 for the next tasks.
