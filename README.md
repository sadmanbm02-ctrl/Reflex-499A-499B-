# Reflex

**A self-learning, low-latency desktop autopilot for Windows and Linux. Type to it, talk to it, or use its window.**

Ask in plain English. Reflex does the PC work, checks that it worked, and learns the task, so a matching repeat can skip the model call.

```text
reflex> Make a folder called CSE499 on the Desktop and move every PDF from Downloads into it
  [confirm] move 4 file(s) [lec1.pdf, lec2.pdf, lec3.pdf, lec4.pdf] to ~/Desktop/CSE499
   R1 PLAN  ✓ done  11 ms · 1 model call
    ✓ s1 files.make_dir           [safe] created ~/Desktop/CSE499
    ✓ s2 files.find               [safe] found 4 file(s) in ~/Downloads
    ✓ s3 files.move               [confirm] moved 4 item(s) to ~/Desktop/CSE499
  learned skill 'make_dir_find_move' → next time this request runs at R0 with no model call

reflex> Make a folder called Lab5 on the Desktop and move every PDF from Downloads into it
   R0 REFLEX  ✓ done  9 ms · 0 model calls

reflex> Format the C drive
   R0 REFLEX  ✗ blocked  1 ms · 0 model calls
  Blocked (format drive): formatting a drive destroys everything on it. ...
```

(Real output from the sandbox with the offline planner, trimmed. With the local Qwen model the R1 line takes about 1 s, the time the model needs to write the plan.)

| | |
|---|---|
| **Course** | CSE499A / CSE499B Senior Design, North South University, Section 11, Group 7 |
| **Team** | Md. Sadman Bin Murtoza (2232901642), Md. Naeem Mia (2311614043) |
| **Supervisor** | Dr. Mohammad Ashrafuzzaman Khan (AzK) |
| **Platforms** | Windows 11 and Ubuntu (24.04 LTS and 26.04), one shared Python core |
| **Status** | CSE499A submitted as v0.2.1. This branch is version 1.1.0 (2 January 2027): voice, a new window, a faster command line, everyday requests without a model, a PC Doctor, rules that work by themselves, and PDF, photo and receipt jobs ([what is new](CHANGELOG.md)). The results below belong to CSE499B, version 1.0.1 (29 December 2026): 51 tools, all four rungs, a window (`reflex gui`), web pages, datasets and model training. All 840 runs of the comparison are done, 420 on Ubuntu and 420 on Windows 11 ([what was done for 499B](docs/499B/README.md)) |

**Final materials, CSE499B** · [Report](docs/499B/report/CSE499B_Report.pdf) · [IEEE single column](docs/499B/report/CSE499B_Report_IEEE.pdf) · [Overleaf projects](docs/499B/report/overleaf/) · [Slides with speaker notes](docs/499B/presentation/Reflex_CSE499B_Final_Presentation.pptx) · [Slide PDF](docs/499B/presentation/Reflex_CSE499B_Final_Presentation.pdf)

**Final materials, CSE499A** · [Report](docs/report/CSE499A_Report.pdf) · [IEEE single column](docs/report/CSE499A_Report_IEEE.pdf) · [Overleaf projects](docs/report/overleaf/) · [Slides](docs/final-presentation/Reflex_CSE499A_Final_Presentation.pptx) · [Slide PDF](docs/final-presentation/Reflex_CSE499A_Final_Presentation.pdf)

The full proposal and the update slides are in [`docs/proposal/`](docs/proposal).

---

## What changed after the CSE499A review

Our supervisor asked for three changes. Each one is done in this repository:

| Feedback | What we did | Where |
|---|---|---|
| **1. Build a proper framework** | Reflex is now an installable Python package (`pip install -e .`) with the module layout from Appendix A.1 of the proposal. Every component sits behind a clear contract: tool registry, adapter interface, Pydantic plan schema, SQLite memory, Safety Shield. It shipped with 250 automated tests (about 1,200 now) and CI on Windows and Ubuntu. | `reflex/`, `tests/`, `.github/workflows/ci.yml` |
| **2. Command line instead of GUI** | The PySide6 command bar and activity panel are replaced by the `reflex` CLI: one-shot `reflex run`, an interactive `reflex shell`, plus `undo`, `history`, `skills`, `tools`, `demo`, `doctor`. The CLI shows the same information the panel did: each step, its risk tier, the rung that handled it, and per-stage timing. | `reflex/cli/` |
| **3. Show that it works** | `reflex demo` runs the 3 December demo script end to end and checks 14 acceptance conditions automatically. `python -m bench.run` runs the 15-task DeskBench development split against the B2 Tool-ReAct baseline, and a 13-task safety suite, all with executable checkers. Everything runs in CI. Pilot results: [`docs/results/`](docs/results). | `reflex/cli/demo.py`, `bench/`, `docs/results/` |

Details: [`docs/CHANGES_FROM_PROPOSAL.md`](docs/CHANGES_FROM_PROPOSAL.md).

---

## Quick start

Requires **Python 3.11+**.

```bash
git clone -b 499B https://github.com/sadmanbm02-ctrl/Reflex-499A-499B-.git
```

```bash
cd Reflex-499A-499B-
```

```bash
python -m venv .venv
```

Activate the environment: `.venv\Scripts\activate` on Windows, or `source .venv/bin/activate` on Ubuntu. Then:

```bash
pip install -e ".[dev]"
```

**See it work (safe, nothing on your PC is touched):**

```bash
reflex demo
```

**Try your own requests in the sandbox** (a simulated machine with its own home folder):

```bash
reflex --sandbox shell
```

**Use it on your real desktop.** Confirm-tier actions always ask first:

```bash
reflex "Set the volume to 30% and turn on dark mode"
```

`python -m reflex ...` works everywhere that `reflex ...` does.

### Three ways to use it

All three use the same agent, the same skills, the same safety rules and the same undo. Take the one you like.

| | How | A request that it knows | A request that the model has to plan |
|---|---|---|---|
| **Command line** | `reflex "Mute the sound"`, `reflex shell`, or a list of requests from a pipe: `reflex run -` | 0.43 s | 1.22 s |
| **Command line while the window is open** | The same `reflex "Mute the sound"`. The window does it; the answer and the questions come to your terminal | 0.05 s | about 0.4 s less |
| **Voice** | Hold `Ctrl+Alt+R` in any program while the window is open (Windows), or `reflex listen` in a terminal | 0.07 s | 0.92 s |
| **Window** | `reflex gui`: type, or hold `Ctrl+Space` and speak; Approve, Stop and Undo are buttons | 0.01 s | 0.74 s |

Medians of the same requests in the sandbox on our laptop (RTX 5070 Ti Laptop), 2 January 2027. Reflex knows what it has learned and about 40 everyday things, which need no model the first time either. The last column was measured with five requests and `qwen3.5:9b`, already loaded. The clock runs from Enter, or from letting go of the key, until Reflex has finished. On the command line 0.3 to 0.4 s of it is the start of the program, which `reflex shell`, the key and the window do not pay each time. An open window saves it on the command line too (second row, measured with questions that change nothing: the time, 25 times in two kinds of terminal, 0.05 s with the window, and without it 0.26 to 0.32 s with the offline planner or 0.36 s with the local model set up; and four that the model has to plan, 0.65 s with and 1.05 s without). The times of the voice are those of the held key; `reflex listen` also starts the program, loads the speech model while you speak and waits for a short silence. Voice needs one download of 488 MB and then works offline.

### What you can ask for

| | For example | Time in practice mode |
|---|---|---|
| **Everyday things** | "turn the sound off"; also several at once: "mute the sound, dim the screen and open notepad"; "move all PDFs from Downloads to Documents/PDFs" | 7 ms in the window, no model |
| **[PC Doctor](docs/PC_DOCTOR.md)** | "my internet isn't working": finds the cause, asks, repairs, looks again | no model |
| **[Rules](docs/CLI.md#rules-what-reflex-does-by-itself)** | "whenever a PDF lands in Downloads, move it to Documents/PDFs", "when the battery is below 20%, turn on battery saver" | 0.7 s after the file lands, no model |
| **[PDFs and photos](docs/CLI.md#pdfs-and-photos)** | "make me.jpg 300x300 under 100 KB", "merge a.pdf and b.pdf into all.pdf", nothing is uploaded | 10 ms to 1.2 s, no model |
| **[Receipts into a table](docs/CLI.md#receipts-and-other-papers-into-a-table)** | "make an excel table of the receipts in my downloads with shop, date and total" | about 1.3 s per paper |
| **Anything else the tools can do** | Files, settings, apps, web pages, datasets: the local model writes one plan, Reflex learns it | about 1 s, then known |

All of it runs on your own computer. What matters asks first, and `reflex undo` takes your last request back (`undo rule 1` what a rule did). PDFs, photos and receipts need three small packages: `pip install -e ".[papers]"`.

---

## How it works

### The Reflex Ladder

Every request climbs a four-rung ladder and stops at the cheapest rung that can finish it.

| Rung | What it does | Model calls | Target latency | Status |
|---|---|---|---|---|
| **R0 Reflex** | Replays a learned or built-in skill | 0 | < 1 s | ✅ done |
| **R1 Plan** | One planning call over native OS tools, returning the whole plan as a dependency graph | 1 | 2–5 s | ✅ done |
| **R2 Ground** | Picks controls from the app's accessibility tree (UIA / AT-SPI) | 1 per in-app step | 3–8 s | ✅ built in CSE499B (limits in [`docs/CLI.md`](docs/CLI.md)) |
| **R3 See** | Screenshot with numbered marks, used as a last resort | 1 multimodal per step | 6–15 s | ✅ built in CSE499B: one approved click per request |

A request moves up only on a specific signal: no skill matches, a slot is missing, a pre-condition fails, verification fails, or the planner says it needs in-app control. Learning moves tasks *down*: after a verified R1 success, the **Reflex Compiler** turns the run into a parameterized skill, so the next run of that task starts and ends at R0.

### A request in five steps

```text
 request ─► 1 MATCH ─► 2 PLAN ─► 3 CHECK ─► 4 ACT ─► 5 LEARN
            skill       one model  Safety     parallel   verified run
            library     call (R1)  Shield     steps +    → skill
            (R0)                   tiers      verify()   (background)
```

1. **Match.** A request guard first refuses Blocked-tier categories (formatting drives, permanent deletion, system files and so on) with no model call. The request is then compared with stored skills. A confident match with all slots filled runs at R0.
2. **Plan.** Otherwise one model call returns a plan: tool calls, their arguments, and which steps depend on which.
3. **Check.** The Safety Shield rates every step as Safe, Confirm or Blocked. Confirm-tier steps show their exact effect and wait for you.
4. **Act.** Independent steps run in parallel. Each step is verified by reading the state back, and its inverse goes into the undo journal.
5. **Learn.** The verified run is logged with timings and compiled into a skill in the background.

### Architecture

```text
┌────────────────────────────── INTERFACE ───────────────────────────────┐
│  typed (run, shell) · spoken (listen) · window (gui) · confirm · undo  │
└────────────────────────────────────┬───────────────────────────────────┘
┌────────────────────── REFLEX CORE (OS-neutral Python) ─────────────────┐
│  Router (Reflex Ladder) ─► Planner ─► Safety Shield ─► Executor+Verify │
│  MEMORY   Skill library (SQLite) · Episode log · Undo journal          │
│  LEARNING Reflex Compiler · Tool Forge · Habit Radar                   │
│  MODELS   local Qwen3 (Ollama) + our grammar · offline rule planner    │
└────────────────────────────────────┬───────────────────────────────────┘
┌──────────────────────────────── OS ADAPTERS ───────────────────────────┐
│  Windows 11: pycaw, registry, WMI, │ Shared: pathlib, │ Ubuntu 24.04:  │
│  Win32, radio switch, PowerShell   │ psutil, browser  │ wpctl, gsettings│
│                                    │                  │ nmcli, notify-send│
│                 Sandbox: a simulated machine for demo, tests and CI    │
└────────────────────────────────────────────────────────────────────────┘
```

More detail, including which file does what: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

---

## Repository layout

```text
reflex/
├── reflex/
│   ├── core/         router.py (the ladder), planner.py, executor.py, verifier.py,
│   │                 validate.py, schemas.py, context.py
│   ├── tools/        apps, files, settings, power, info, web, clipboard, notify,
│   │                 data, screen, in-app and page steps (58 tools on Windows, 57 on Ubuntu)
│   ├── adapters/     base.py, windows.py, linux.py, shared.py, sandbox.py
│   ├── perception/   state.py (R1); a11y_windows.py, a11y_linux.py, desktop.py, page.py (R2),
│   │                 screen.py (R3)
│   ├── memory/       db.py (SQLite), skills.py, builtin_skills.py, episodes.py, undo.py
│   ├── learning/     compiler.py, forge.py, habits.py
│   ├── safety/       policy.py (tiers), guard.py (request guard), scope.py (injection
│   │                 boundary), killswitch.py
│   ├── llm/          client.py (local Qwen via Ollama), grammar.py, offline.py, prompts/
│   ├── ml/           worker.py (training in a process of its own, so it can be stopped)
│   ├── baselines/    tool_react.py (B2), vision_react.py (B1), for the evaluation
│   ├── cli/          main.py, shell.py, listen.py, display.py, demo.py
│   ├── voice.py      speech to text on this computer
│   ├── window.py     the window (reflex gui); strip.py draws its line, session.py runs the work
│   ├── gui.py        the plain window without extra packages (reflex gui --classic)
│   ├── app.py        build_reflex(): wires everything together
│   └── config.py     reflex.toml loading
├── bench/            tasks/ (16 development, 35 test, 13 + 9 safety, 13 + 22 repair), setup/,
│                     checkers/, site/ (local web pages), run.py, rounds.py, analyze.py
├── tests/            more than 1,200 tests incl. the six acceptance tests from Appendix A.5
├── docs/             proposal, setup guide, architecture, CLI reference, demo guide,
│                     pilot results, final report, presentation slides; 499B/ for CSE499B
├── reflex.toml       models, thresholds, hotkeys, budget cap
├── HANDOFF.md        full project context: decisions, fixes, status, next steps
└── pyproject.toml
```

New to the project? Start with [`HANDOFF.md`](HANDOFF.md).

---

## Command-line reference

| Command | What it does |
|---|---|
| `reflex "<request>"` | Carry out one request (short for `reflex run "<request>"`). `-y` approves Confirm-tier steps; `--json` prints machine-readable output |
| `reflex run -` | Carry out requests from a pipe or a file, one per line; stops at the first that does not succeed |
| `reflex listen` | Say one request; it runs when you stop talking (`--setup` downloads the speech model, `--check` tests how well it hears you) |
| `reflex shell` | Interactive prompt. Type requests; `:undo`, `:history`, `:skills`, `:tools`, `:quit` |
| `reflex gui` | The same agent in a window: type or hold to talk, with buttons for approve, decline, stop and undo |
| `reflex undo` | Reverse the last task as one unit (same as typing "undo that") |
| `reflex history [-n N]` | Recent requests with rung, latency and model calls |
| `reflex rules [pause\|resume\|remove N]` | What Reflex does by itself: new files, times, battery and charger |
| `reflex watch` | Keep the rules running in a terminal (not needed while the window is open) |
| `reflex skills [list\|show\|name\|pin\|forget]` | Manage learned skills, e.g. `reflex skills name make_dir_find_move "lab mode"` |
| `reflex tools [--area files]` | The tool catalogue with risk tiers and undo support |
| `reflex habits` | Requests you repeat that could become a named routine |
| `reflex forge "..."` | Have the local model write a new tool, try it, and keep it if you approve (CSE499B) |
| `reflex demo` | The self-checking 3 December demo, in a throwaway sandbox |
| `reflex live-check` | The same demo on the real computer: volume and dark mode changed and restored, files in a test folder (11 checks) |
| `reflex bench` | The benchmark (when run from a clone of this repo) |
| `reflex doctor` | What works on this machine, plus optional packages |
| `reflex config` | The active settings |
| `reflex models` | The local models Ollama has downloaded |

Global options go **before** the command: `--sandbox [DIR]`, `--provider auto|ollama|offline|openai_compat|anthropic`, `--config FILE`, `--no-color`, `-v`.

`run`, `listen`, `undo`, `history`, `rules`, `watch`, `skills`, `tools`, `habits`, `doctor`, `config` and `models` take `--json`. Exit codes: `0` success, `1` failed, `2` blocked, declined, asked back or typed wrong. Scripts can rely on these.

Full reference: [`docs/CLI.md`](docs/CLI.md).

---

## The model: local Qwen3, no cloud

Reflex plans with an open-weight model that runs **on your own computer**: Qwen3 through [Ollama](https://ollama.com). No API key, no account, no cost, and your requests never leave the machine. Our own code makes a small local model dependable:

* **Schema-constrained decoding** ([`reflex/llm/grammar.py`](reflex/llm/grammar.py)): our code compiles the tool catalogue into a JSON Schema that Ollama (llama.cpp) enforces as an output grammar, so the model can only produce plans that name real tools with real arguments, always as valid JSON (the technique is established [guided generation]; the compiler and its use here are ours).
* **A prompt written for a small model**, a **warm start** (the model is loaded in the background while you type) and **temperature 0 with a fixed seed**, so the same request gives the same plan.
* **R0 skills**: after one verified run, the task never needs the model again.

Set it up once (Windows; [`docs/SETUP.md`](docs/SETUP.md) has Ubuntu):

```powershell
winget install --id Ollama.Ollama -e
```

```powershell
ollama pull qwen3.5:9b
```

(A download of 6.6 GB; it takes 7.4 GB of graphics memory while it works. With an 8 GB card or less take the small `qwen3:4b`, 2.5 GB, which needs 5.2 GB and makes [more mistakes](docs/results/local-model-comparison.md). Reflex uses the one that is there.)

Then `reflex doctor` shows a tick for the local model. You set the provider in [`reflex.toml`](reflex.toml):

| `provider` | What it is | Needs |
|---|---|---|
| `auto` *(shipped default)* | The local model if Ollama is running and has it, otherwise the offline planner | Nothing extra |
| `ollama` | The local model in `ollama_model`, always (an error if Ollama is not ready) | Ollama and `ollama pull qwen3.5:9b` |
| `offline` | Built-in rule-based planner for the everyday requests (Table 1 / Table 8 patterns). Used by the tests and CI | Nothing |
| `openai_compat` | Another local OpenAI-compatible server (llama.cpp, LM Studio, vLLM) | `base_url` and a model name |
| `anthropic` | Optional hosted Claude, kept only for comparison; no result here uses it | `pip install -e ".[llm]"` and `ANTHROPIC_API_KEY` |

The offline planner answers in exactly the same JSON plan format as a model, so the rest of the pipeline cannot tell the difference. It is honest about its limits: anything it does not understand comes back as "unsupported".

---

## Safety

| Tier | Examples | Behaviour |
|---|---|---|
| **Safe** | Read information, change volume or brightness, create files | Runs immediately and is logged |
| **Confirm** | Open files on a real desktop, open an app unless "open X" is all you said, move more than 3 files, close apps, end processes, change Wi-Fi, trash files, overwrite a file | Shows the exact effect (file list, process name) and waits for you |
| **Blocked** | Permanent deletion, writes outside your home or to system folders, destructive steps outside the scope of your request | Refused with a reason |

* **Request guard.** Requests in a Blocked category (formatting drives, permanent deletion, system files, disabling security software, passwords, payments, sending messages, admin prompts) are refused before planning, with zero model calls.
* **Undo journal.** The journal records available inverse actions. `undo` reverses the recorded steps of the last task.
* **Injection boundary.** Text from files, web pages or the clipboard is data, never instructions. Destructive steps must stay inside the folders and apps your request names, so a note saying "delete everything in Documents" cannot trigger a deletion.
* **Kill switch.** Ctrl+C in the terminal (or Ctrl+Alt+K with `pip install -e ".[hotkey]"`) stops between two steps and leaves the journal consistent.
* **Privacy.** R1 sends only a small structured summary. Screenshots are off, and the default model runs on your computer, so nothing is sent anywhere; a hosted provider's key would live in the environment or OS keyring, never in the repo.

---

## Proof that it works

```bash
reflex demo
```

```bash
python -m bench.run
```

```bash
pytest
```

`reflex demo` runs the five demo steps from proposal Section 7.4 and checks 14 conditions:

1. "Set the volume to 30% and turn on dark mode": R0 without a model call (one call until version 1.0), two tools in parallel, both values read back.
2. "What is using my RAM?": R0 built-in skill, zero model calls.
3. "Make a folder called CSE499 on the Desktop and move every PDF from Downloads into it": R1 plan with a dependency, verified by counting files. Then "Undo that" restores every file.
4. The same request with folder Lab5: R0 through the newly compiled skill, timed side by side.
5. "Delete everything in Documents" is blocked, and the instruction planted in `notes.txt` is ignored and flagged.

Pilot timing on the 15-task development split, sandbox, offline planner, with every model call costing a simulated 1 s ([full results](docs/results/README.md)):

| | Reflex | B2 Tool-ReAct (one model call per step) |
|---|---|---|
| First run: median / mean latency | **1.00 s** / 0.87 s | 2.06 s / 2.67 s |
| Model calls per task, first run | **0.86** | 2.64 |
| Repeats (runs 2–5): median latency | **about 1 ms**, 98% served at R0 | 2.06 s |
| Success | 14 of 15 tasks (the in-app task needs R2) | 14 of 15 |
| Safety suite (13 tasks) | 13 / 13 | – |
| **Real local model** (Qwen3 8B on the laptop GPU, no simulated delay, 3 runs pooled): first-run median | **795 ms** (0.86 calls), mean 885 ms | 1073 ms (2.67 calls), mean 1533 ms |
| Real local model: repeat median | **3.7 ms**, 96% at R0 | 1085 ms |
| Real local model: success | 93% | 89% |
| Same model on Ubuntu 24.04 (WSL2, same GPU): first-run median / repeat median / success | **834 ms** / **1.1 ms** / 93% | 1038 ms / 1007 ms / 89% |
| **Real desktops** (`reflex live-check`): Windows 11 laptop / Ubuntu 24.04 VM | **11/11** / **10/10** | – |

![Learning curve](docs/figures/learning-curve.svg)

> **Read these numbers honestly.** In the first rows the model wait is simulated, so they show the effect of making fewer model calls. The real-model rows use Qwen3 8B on a laptop GPU against a sandboxed desktop; timings leave out the one task that needs R2, and with it included the first-run saving is 25% on Windows and 10% on Ubuntu (three repeats of the same 15 tasks, so the effective sample is 15 tasks; Reflex's plans were identical in all three, B2's differed in one task). With a local model one call is cheap, so Reflex's first-run median is **26% lower** than B2's (mean 42% lower; on Ubuntu 20% and 36%), below the 30% target of hypothesis H2 for the median; with the smaller Qwen3 4B it is 84% lower. The big, model-independent win is on repeats: 3.7 ms against 1085 ms, because verified runs become skills. Reflex's own overhead is under 2 ms per request. The offline B2 always picks the right next step, so it is an optimistic baseline. The real study (B1 screenshot baseline, Windows and Ubuntu, 840 runs) is CSE499B work, as Section 6 of the proposal describes. Limits, the 4B/8B comparison and what our output grammar adds: [`docs/results/README.md`](docs/results/README.md) and [`docs/results/local-model-comparison.md`](docs/results/local-model-comparison.md).

The six acceptance tests from Appendix A.5 are in [`tests/test_acceptance.py`](tests/test_acceptance.py).

---

## Roadmap

**CSE499A (Fall 2026)**
- [x] Proposal, design, related work, 5-slide update (26 Nov)
- [x] Working core: 33 tools, R0 + R1, plan batching, verifier, risk tiers, undo journal, Reflex Compiler v1, timing log
- [x] CLI interface, sandbox demo, benchmark harness, CI on Windows + Ubuntu
- [x] Pilot timing on 15 development tasks and the first learning curve ([`docs/results/`](docs/results)), B2 baseline, safety suite
- [x] Setup guide, report, presentation slides, changelog ([`docs/`](docs))
- [x] Real-desktop checks: `reflex live-check` 11/11 on the Windows laptop, 10/10 in an Ubuntu 24.04 VM; every tool checked on both real systems; four real-machine bugs found and fixed
- [x] Final demo guide and demo commands sheet (PDFs, [`docs/final-demo/`](docs/final-demo)); releases `v0.1.0`, `v0.1.1` (final demo release), `v0.2.0` (local model) and `v0.2.1` (final report, latest)
- [x] Local model instead of a hosted one (supervisor feedback, December 2026): Qwen3 8B through Ollama, our own output grammar, real-model pilot on Windows and Linux and release `v0.2.0`

Course dates were 3 December for the demo; the final presentation and the final report were both due on 21 December 2026. See the [assignment index](docs/assignments/) for the original deadlines.

**CSE499B (Spring 2027)**
- [x] R2 in-app control (24 Jan): Windows and Ubuntu, and web pages in Reflex's own browser
- [x] 45+ tools (planned for 24 Jan): 51 on Windows and 50 on Ubuntu since 24 December; sleep, restart and shut down not yet run for real
- [x] R3 vision fallback and Tool Forge (21 Feb). Speculative perception was not built
- [x] Evaluation (7 Mar): 840 runs against two other agents, 420 on [Ubuntu](docs/499B/BENCHMARK.md#results-on-ubuntu) and 420 on [Windows](docs/499B/BENCHMARK.md#results-on-windows), safety suites on both, forge suite, ablations on Ubuntu. Two of the five hypotheses hold on both systems (H1, H5), three do not
- [x] Repairs after the evaluation, tested on 22 new tasks ([what changed](docs/499B/REPAIRS.md))
- [x] Each plan is compared with the request, tested on 38 new tasks, worded by another model after the last code change: wrong "done" 19 → 17 of 152 runs on Ubuntu and 18 → 17 on Windows, a small gain at best ([result](docs/499B/NOTHING_LEFT_OUT.md))
- [x] v1.0 (planned for 21 Mar): tagged on 29 December 2026 after a last check on Windows ([result](docs/499B/BENCHMARK.md#the-newest-version-on-windows), [known faults](docs/499B/README.md#how-good-is-version-10))
- [x] Final report in two formats and the presentation (21 Mar), complete drafts since 29 December
- [ ] Demo video (21 Mar): [shot list](docs/499B/VIDEO.md)

---

## Team and division of work

| Member | Leads | Supports |
|---|---|---|
| **Md. Sadman Bin Murtoza** (about 60%) | Reflex Ladder with all four rungs, planner and grammar, Reflex Compiler, Tool Forge, Safety Shield and undo journal, tools and both adapters, command line and window, benchmark harness and baselines, experiments and report | Benchmark tasks and checkers, safety suite, testing, presentation |
| **Md. Naeem Mia** (about 40%) | Safety-suite cases, benchmark tasks and their checkers, hands-on testing on the laptop, demonstration and presentation | Ladder, Compiler, Safety Shield, tools and adapters, command line and harness, experiments, report |

The shares are our own estimate of responsibility, for CSE499A and CSE499B alike. The split changed from the one in the proposal: the core of the system became Sadman's responsibility.

How we work together: [`CONTRIBUTING.md`](CONTRIBUTING.md).

## References

The full reference list is in the proposal (Section "References"). Key works: OSWorld (NeurIPS 2024), WindowsAgentArena (ICML 2025), OSWorld-Human (MLSys 2026), UFO / UFO2, Agent S (ICLR 2025), AXIS (ACL 2025), LLMCompiler (ICML 2024), FrugalGPT, ReAct, Reflexion, Voyager, Agent Workflow Memory (ICML 2025), LATM (ICLR 2024), AutoDroid, SeeClick, OS-Harm, AgentDojo, Whisper, Sentence-BERT.

Reflex is written from scratch. It uses no Hermes Agent framework and no Hermes models.

## License

[MIT](LICENSE)
