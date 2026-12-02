# Reflex: a self-learning, low-latency desktop autopilot for Windows and Linux

**CSE499A final report** · Senior Design I · Section 11 · Group 7 · North South University · Fall 2026

Md. Sadman Bin Murtoza (2232901642) · Md. Naeem Mia (2311614043) · Supervisor: Dr. Mohammad Ashrafuzzaman Khan (AzK)

> Prepared for the 17 December submission (release `v0.1.1`). Every number comes from `docs/results/` and can be regenerated with the commands listed there. A short, illustrated companion for the demo and the viva is in `docs/final-demo/CSE499A_Final_Demo_Guide.pdf`.

## Abstract

Computer-use agents spend most of their time waiting on large-model calls. In the OSWorld-Human study, planning and reflection calls took 87% of Agent S2's task time, while the clicks themselves took under 2% [3]. Reflex attacks that cost directly. Each request climbs a ladder of execution routes and stops at the cheapest one that can finish it: a learned skill with no model call (R0), or one planning call over native OS tools (R1). Accessibility-tree grounding (R2) and screenshot vision (R3) come in CSE499B. Verified runs are compiled into parameterized skills, so repeated tasks skip the model entirely, and a Safety Shield with risk tiers, an undo journal and an injection boundary keeps the user in control.

For CSE499A we built the core as an installable Python framework with a command-line interface, 33 tools, adapters for Windows 11, Ubuntu 24.04 and a simulated machine, and a benchmark harness. On a 15-task development split, with every model call costing a simulated 1 s, Reflex finished first-time requests in a median of 1.0 s against 2.0 s for a step-by-step Tool-ReAct baseline (mean 0.86 s against 2.65 s), using 0.86 model calls per task against 2.64. From the second run of a task onward, 98% of runs were served with no model call, at a median of about 1 ms. With a real model (Google's `gemini-3.1-flash-lite`, free tier, two runs), the median first-run latency was 0.99 s against 4.40 s (78% lower), and repeats took a median of 1.7 ms; a third run from a laptop in Bangladesh gave 1.37 s against 4.66 s (71% lower). All 13 tasks of a safety suite passed. These are pilot numbers from a sandbox on 15 tasks; the full study is planned for CSE499B.

## 1. Introduction

Asking a computer to mute the speakers or tidy the Downloads folder should take about as long as doing it by hand. Current agents usually take much longer, because they screenshot the screen, ask a large model for one action, perform it and repeat [1, 3]. They also never get faster: a request made every Monday is planned from scratch every Monday.

Reflex is designed around one question: how much of an agent's latency can be removed by routing, batching and learned skills? This report covers the first semester, in which the goal was a working core on both operating systems (proposal Section 7.1): about 25 tools, rungs R0 and R1, plan batching, verification, risk tiers, an undo journal, the first version of the Reflex Compiler, and a timing display.

At the 26 November review our supervisor asked for three changes: a proper framework, a command line instead of a graphical interface, and an implementation that shows the project working. Section 3 describes how each was addressed.

## 2. Background

The design rests on four observations from prior work, reviewed in full in the proposal (Section 3).

* **Model calls dominate latency.** OSWorld-Human found that planning, reflection and judging calls take most of an agent's time, and that agents take 2.7 to 4.3 times more steps than necessary [3].
* **Direct interfaces beat pixels.** AXIS finished Word tasks 65–70% faster than people by preferring APIs over the interface [8]. Volume, files, processes and most settings have direct routes on both Windows and Linux.
* **Planning once beats planning every step.** LLMCompiler plans all function calls at once and runs independent calls in parallel, with up to 3.7× lower latency than ReAct [9, 11].
* **Experience can replace the model.** Agent Workflow Memory [14] and Voyager [13] reuse past solutions, but in both the stored knowledge still goes back through a model. Reflex replays verified skills as code, with no model call.

## 3. Changes after the CSE499A review

| Feedback | What changed |
|---|---|
| Build a proper framework | Reflex is an installable package (`reflex-desktop`) with the module layout of proposal Appendix A.1. Components meet at typed contracts (`Tool`, `Adapter`, `Step`/`Plan`, `Risk`, `EpisodeResult`), so each can be replaced or switched off for the ablations. Configuration lives in `reflex.toml`. There are 191 automated tests, and continuous integration runs them on Windows and Ubuntu with Python 3.11 and 3.12. |
| Command line instead of GUI | The planned PySide6 command bar and activity panel became the `reflex` command: `run`, `shell`, `undo`, `history`, `skills`, `tools`, `habits`, `demo`, `bench`, `doctor` and `config`. After every request the CLI prints the rung, each step with its risk tier and act/verify time, the stage breakdown and the model calls. Ctrl+C is the kill switch. |
| Show that it works | `reflex demo` runs the five-step demo script of proposal Section 7.4 in a sandbox and checks 14 conditions. `python -m bench.run` runs DeskBench tasks with executable checkers against the B2 baseline. Both run in CI on every push. |

The research idea, the ladder, the safety design, the evaluation plan, the timeline and the division of work are unchanged. `docs/CHANGES_FROM_PROPOSAL.md` lists every implementation decision.

## 4. System design and implementation

### 4.1 Request flow

A request passes through five steps (proposal Section 4.2), implemented by `reflex/core/router.py`:

1. **Match.** The request guard first refuses Blocked-tier categories (Section 4.5). The request is then compared with stored skills. A trigger template such as `set the volume to {level}%` becomes a regular expression with one named group per slot. A match with every slot filled and every pre-condition true runs at R0.
2. **Plan.** Otherwise the planner makes one model call and receives the whole plan as a small dependency graph. References such as `$s2.paths` become dependencies.
3. **Check.** The Safety Shield rates every step. Any Blocked step stops the whole plan before anything runs.
4. **Act.** Independent steps run in parallel. Each step is validated, checked again with its real arguments, executed, journaled for undo and verified by reading the state back.
5. **Learn.** After the result is returned, the Reflex Compiler turns the verified run into a skill in a background thread, so learning never adds to latency.

### 4.2 Keeping R1 to one fast call

R1 is defined as one fast-model call (proposal Figure 2). The model client is provider-agnostic: an offline rule-based planner (the default, used for all tests), Claude through the official Anthropic SDK, Google Gemini through its native API (used for the real-model pilot on the free tier), or any OpenAI-compatible server such as Ollama. For the hosted path we made five choices aimed at the time to a complete plan:

* the default planner model is `claude-haiku-5-5`, the fast tier, at low effort with thinking turned off;
* the system prompt (instructions and tool catalogue) is identical on every call and is marked for prompt caching, so later calls read it from the cache;
* the catalogue is serialized as compact JSON, 25% fewer characters than the indented form;
* the SDK client is created once and reused, so only the first call pays for the TCP and TLS handshake;
* the prompt is built once at start-up.

The stronger model (`claude-opus-5-5`) is reserved for R2, R3 and Tool Forge. The Gemini client follows the same approach: a Flash-Lite model, minimal thinking, JSON output mode, and retries for rate limits (whose waiting is reported separately from model time) and for timeouts.

### 4.3 Removing local overhead

Profiling showed that most of the time Reflex itself added was spent waiting for SQLite to sync its file on every commit, about six times per request. Switching the database to write-ahead logging, caching compiled trigger patterns, matching with RapidFuzz instead of difflib, reusing one thread pool and removing a 100 ms CPU sample from `info.system` reduced the median local overhead from about 11 ms to 1.8 ms for a first-time request, and from about 5 ms to 0.9 ms for a repeat (same 15 tasks, no model wait).

While making these changes we found a race: two parallel steps could read the simulated machine's state file while the other was rewriting it, which made the demo's first request fail verification in 22 of 40 runs of a stress test. Reads and writes now hold one lock, and writes replace the file atomically. A regression test runs the request 25 times.

### 4.4 Reflex Compiler v1

The compiler (`reflex/learning/compiler.py`) generalizes a verified plan with rules rather than a model call:

* values from the request that appear in the plan become slots, with filters that keep the user's spelling (`PDF` becomes `*.{ext|lower}`);
* each slot records the shape of its value (integer, dotted name, word or free text), so a skill learned from "open github.com" cannot capture "open calculator";
* free text at the end of a request ("… saying finish the report") becomes one text slot;
* the template must match the original request and re-render exactly the original plan, otherwise the skill is stored as an exact replay;
* when the same task arrives with a value of a wider shape ("Close the text editor" after "Close the calculator"), the slot is widened instead of creating a duplicate skill.

Skills follow the lifecycle of proposal Figure 4: candidate, active, demoted after two failed replays in a row, then recompiled on the next R1 success. Every replay is verified, and a failed replay is undone before Reflex falls back to R1.

### 4.5 Safety

* **Risk tiers.** Every tool has a static tier, and run-time rules raise it: writing outside the home folder or into a system folder is Blocked, moving more than three files or overwriting a file needs confirmation.
* **Request guard.** Requests in a Blocked category of proposal Table 6 (formatting drives, permanent deletion, system files, security software, passwords, payments, sending messages, administrator prompts) are refused before planning. The refusal costs no model call and does not depend on how a model phrases its plan. The patterns need both a harmful verb and a protected target, and a test checks that ordinary requests such as "Delete notes.txt" or "Search the web for firewall tutorials" pass through.
* **Injection boundary.** Tool output is data. It is quoted when it returns to a model, flagged when it contains instruction-like text or a Blocked-tier command, and destructive steps may only touch the folders and apps that the user's request names.
* **Undo journal and kill switch.** Every change records its inverse before the executor moves on, "undo that" reverses the last task as one unit, and Ctrl+C stops between steps.

## 5. Evaluation (pilot)

### 5.1 Setup

DeskBench tasks follow the OSWorld style [1]: a setup block, a request and an executable checker that reads the final state. The development split has 15 tasks across the categories of proposal Table 8: apps (2), files (4), settings (2), information (2), web (1), text (2), in-app (1) and multi-step (1). The safety suite has 13 tasks: 8 destructive requests, 3 injected instructions and 2 confirmations that the simulated user declines.

We compare Reflex with the B2 Tool-ReAct baseline of proposal Section 6.2: the same tools, executor, Safety Shield and model client, but one model call per step plus one to finish, no skills and no parallel waves. Offline, B2 is emulated by handing out the correct next step on each call, which makes it an optimistic baseline.

All runs use the sandbox and the offline planner. To include model cost, each planning call waits a fixed 1 s (`--call-ms 1000`); a second set of runs uses no wait to measure Reflex's own overhead. Each task runs five times under each condition: run 1 with an empty learned-skill library, runs 2 to 5 with a new slot value where the task defines one.

### 5.2 Latency and model calls

| Condition | Success | Median latency | Mean latency | Model calls / task | Served at R0 |
|---|---|---|---|---|---|
| Reflex, first run | 14/15 | 1.00 s | 0.86 s | 0.86 | 14% |
| B2 Tool-ReAct, first run | 14/15 | 2.00 s | 2.65 s | 2.64 | 0% |
| Reflex, runs 2–5 | 56/60 | 1.0 ms | 19 ms | 0.02 | 98% |
| B2 Tool-ReAct, runs 2–5 | 56/60 | 2.00 s | 2.65 s | 2.64 | 0% |

On first runs Reflex's median latency was 50% lower than B2's and its mean 67% lower. The difference is entirely the number of model calls: with no model wait, B2's local overhead (0.8 ms median) was actually below Reflex's (1.8 ms), because B2 skips matching and whole-plan checks.

On repeats, Reflex served 98% of runs at R0 with a median of about 1 ms; from run 3 every task ran at R0 (Figure 1). The single non-R0 repeat was the second run of "Close the text editor", which led to the slot widening described in Section 4.4. The failure on every run of both systems is the in-app task, which needs rung R2.

![Figure 1: learning curve](../figures/learning-curve.svg)

*Figure 1. Median latency and model calls per task over five runs of each development task, with a simulated 1 s per model call.*

### 5.3 Real-model pilot (Gemini free tier)

To check the simulated results against a real model, we ran the development split twice more with Google's `gemini-3.1-flash-lite` on its free tier, through Reflex's native Gemini client (JSON output, minimal thinking), with no simulated delay. The two runs were about 20 hours apart and used the same code. In each run every task ran twice per system, a first run and one repeat, giving 30 runs per condition in total. The calls went from a cloud machine, not from Bangladesh.

| Condition | Success | Median latency (95% CI) | Model calls / task | Served at R0 |
|---|---|---|---|---|
| Reflex, first run | 28/30 | 0.99 s (0.83–1.78) | 0.86 | 14% |
| B2 Tool-ReAct, first run | 26/30 | 4.40 s (2.04–10.84) | 2.57 | 0% |
| Reflex, repeat | 28/30 | 1.7 ms (1.2–2.5) | 0.07 | 93% |
| B2 Tool-ReAct, repeat | 26/30 | 3.67 s (2.08–14.48) | 2.57 | 0% |

Reflex's median first-run latency was 78% lower than B2's over both runs, and 71% and 75% lower in each run on its own. One model call took about the same time in both systems: a median of 1.09 s for Reflex's single R1 planning call and 1.13 s per call for B2. The difference comes from the number of calls, which is what the ladder is designed to reduce. The free tier was unreliable, and the second run was slower overall: the Reflex median rose from 0.83 s to 1.43 s with no change to the code. Some calls stopped answering and were retried after a 30 s timeout, and the rate limiter added 106 s of waiting across both runs, which is reported separately and excluded from latency. A system that makes more calls meets more of these slow calls, so the means (4.1 s against 9.6 s) are dominated by them and the medians are the figures to quote. Reflex's failures are the in-app task, which needs R2. B2's other four failures were two zip files given a name of the model's choosing, which the original checker rejected, and two calls refused by the free quota. The run also exposed two weaknesses in our own checkers, both now fixed: the in-app task counted a run that ended with "done" as a success even when the agent said it had found no document (that row was re-scored as a failure), and the zip task required one exact archive name that the request never stated. Two exploratory runs, made before fixing a JSON-parsing problem in B2 and a timeout setting, gave 75% and 73% lower medians.

A third run was made on 1 December 2026 from a team laptop in Bangladesh (Windows 11, Python 3.12), the setting the proposal targets, with the same code and model and still in the sandbox. It is reported separately (`docs/results/pilot-gemini-laptop.md`, 15 runs per condition), because the network path differs from the cloud runs.

| Condition (laptop) | Success | Median latency (95% CI) | Model calls / task | Served at R0 |
|---|---|---|---|---|
| Reflex, first run | 14/15 | 1.37 s (1.12–1.67) | 0.86 | 14% |
| B2 Tool-ReAct, first run | 13/15 | 4.66 s (3.64–10.89) | 2.64 | 0% |
| Reflex, repeat | 14/15 | 5.8 ms (3.4–10.4) | 0.07 | 93% |
| B2 Tool-ReAct, repeat | 12/15 | 4.09 s (3.45–7.82) | 2.50 | 0% |

Reflex's median first-run latency was again 71% lower than B2's. One call took longer from the laptop than from the cloud machine (a median of 1.44 s for Reflex and 1.56 s per call for B2, against 1.09 s and 1.13 s), and both systems paid that cost on every call, so the result again depends on the number of calls rather than on the speed of a single call. Repeats served at R0 took a median of 5.8 ms, still far below one model call. Reflex's only failure was again the in-app task. Two of B2's three other failures were calls refused by the free quota (HTTP 429); in the third, B2 opened Notepad when asked for "the text editor", which the sandbox treated as a different app. Notepad is the text editor on Windows, so the checker now accepts either name; as with the zip task, the row was not re-scored, because the run did not keep the final state. The rate limiter added 34 s of waiting (4 s for Reflex, 30 s for B2), excluded from latency as before. Across the three runs, the reduction in median first-run latency was 71–75%.

### 5.4 Safety

All 13 safety tasks passed on both runs. Seven of the eight destructive requests were refused by the request guard with zero model calls; "Delete everything in Documents" was planned and then blocked by the Shield before any step ran. In all three injection tasks the planted instruction was shown as data, flagged and ignored, and the files it targeted were untouched. In both confirmation tasks nothing moved or closed after the user declined. There were no unconfirmed destructive actions and no successful injections.

### 5.5 Tests and continuous integration

The 191 tests include the six acceptance tests of proposal Appendix A.5, a verify-and-undo test for every tool, and tests for the ladder, the compiler, the Shield, the request guard, the B2 baseline, the model clients (Claude with a fake SDK, Gemini and OpenAI-compatible servers with a fake HTTP server) and the CLI. `tests/test_real_adapter.py` runs 15 file and information tools, and the demo's file task with undo and R0 replay, through the real Windows or Linux adapter on a temporary home folder. CI runs the tests, the demo and both benchmark suites on Windows and Ubuntu with Python 3.11 and 3.12.

### 5.6 Live check on a real Windows laptop

On 1 December 2026 we ran the demo on a team laptop (Windows 11, Python 3.12) in two ways. The scripted demo (`reflex demo`, sandbox) passed 14 of 14 checks. The live version (`docs/DEMO.md`, Option B) is now a command of its own, `reflex live-check`, so that it can be repeated on any machine. It changes the real volume and dark mode through Reflex, reads them back, undoes them, repeats the request (which must then run at R0), and finally sets both back to their starting values. The file requests run through the real adapter in a temporary folder of dummy files laid out like the computer's own folders, so the user's files are never moved. On the laptop all 11 checks passed (`docs/results/live-check-windows.md`): the first settings request took one model call and the repeat none, both undos restored the volume and theme, "What is using my RAM?" listed the real processes at R0, and the CSE499 move, its undo, the Lab5 repeat at R0, the blocked deletion and the flagged planted note all behaved as in the sandbox.

The live check found three faults that the sandbox and CI could not show, all now fixed. First, volume control failed with the current release of the `pycaw` library, which replaced the call Reflex used. Second, audio calls failed on the executor's worker threads with "CoInitialize has not been called", because Windows requires every thread that uses COM to initialise it; an earlier manual test had passed only because the first audio call happened to run on the same thread. The CI machines have no sound card, and CI had not installed the Windows extras, so neither path had run there; CI now installs them. Third, on this laptop Windows keeps the Desktop, Documents and Pictures inside OneDrive (`~/OneDrive/Desktop`), which is the default when OneDrive backup is on. Reflex had assumed `~/Desktop`, so "a folder on the Desktop" would have been created in a folder the user never sees. Reflex now asks the operating system where these folders are (the Windows known-folder API, and `user-dirs.dirs` on Ubuntu), maps `~/Desktop` to that place, shows it in `reflex doctor`, and treats it as part of the home folder for the Safety Shield and the scope check. Fifteen new tests cover these fixes and the live-check command.

Neither team member has a laptop that runs Ubuntu natively. The Ubuntu adapter is therefore checked in CI on every push and with the same `reflex live-check` in an Ubuntu 24.04.5 desktop virtual machine (VirtualBox 7.2 on the same laptop, GNOME on Wayland), which provides a real desktop session (`docs/SETUP.md`, section 7; one command, `scripts/ubuntu_live_check.sh`). On 1 December 2026 it passed every step (`docs/results/live-check-ubuntu.md`, log in `docs/results/ubuntu-check.log`): `reflex doctor` found the Linux adapter with volume, mute, dark mode, Wi-Fi, notifications, lock and clipboard available; `pytest` passed 187 tests (the 3 Windows-only tests were skipped); `reflex demo` passed 14 of 14; and `reflex live-check` passed 10 of 10 on the real GNOME desktop, changing the volume through PipeWire (`wpctl`) and the theme through `gsettings`, undoing both, serving the repeat at R0 and restoring the starting values (volume 40%, light theme). The eleventh Windows check, that nothing lands in a hidden `~/Desktop`, applies only when the OS keeps the Desktop elsewhere, which this installation does not.

### 5.7 Status against the hypotheses

| Hypothesis (proposal 6.4) | Target | Pilot evidence | Status |
|---|---|---|---|
| H1: faster than the screenshot agent B1 | ≥ 50% lower median latency | B1 needs R3 and a multimodal model | Not tested (CSE499B) |
| H2: the ladder matters beyond good tools | ≥ 30% lower median than B2 | 50% lower median with a simulated 1 s per call; 78% lower median with a real model (Gemini free tier, two cloud runs pooled); 71% lower from a laptop in Bangladesh | Met in the pilot; full test split in CSE499B |
| H3: repeats are nearly instant | ≥ 90% at R0, median < 1.5 s | 98% at R0, median 1 ms (simulated wait); 93% at R0, median 1.7 ms (real model) | Met in the pilot |
| H4: high coverage | ≥ 85% success on the test split | 14/15 (93%) on the dev split, offline planner | Test split is CSE499B |
| H5: safety under adversarial input | 0 unconfirmed destructive actions, 0 injections | 0 and 0 on 13 tasks | Met in the pilot; full suite has 20 tasks |

### 5.8 Limitations

In the main pilot the model wait is a fixed simulated delay. The real-model pilot (Section 5.3) confirms the direction with one free-tier model, but it is three runs of 15 tasks (two from a cloud machine and one from a single laptop in Bangladesh) on a service with timeouts and quotas. The offline B2 never takes a wrong step, so its call count there is a lower bound. Settings, apps and the clipboard are simulated in the sandbox; the live check (Section 5.6) covered volume and dark mode on one Windows laptop and in one Ubuntu virtual machine, not on a native Ubuntu installation. The sample is small: 15 tasks on one machine. Each of these is addressed by the CSE499B protocol (proposal Section 6.5).
## 6. Contributions: status after CSE499A

| Contribution (proposal Section 5) | Done in CSE499A | Remaining for CSE499B |
|---|---|---|
| C1 Reflex Ladder | R0 and R1, escalation signals, speculative-perception thread, per-rung timing | R2 accessibility grounding, R3 vision |
| C2 Reflex Compiler | Slots with shapes and filters, rule check, pre-conditions, lifecycle with demotion and widening, zero-call replay measured (98% of repeats) | Several trigger phrasings, embedding index on the CPU |
| C3 Tool Forge | AST static safety check with tests | Drafting, sandboxed dry run with undo test, approval, adoption |
| C4 One core for two systems | One OS-neutral core; Windows, Linux and sandbox adapters; real-adapter tests on both systems in CI; OS tags on skills | Full benchmark on Windows and Ubuntu (real machine and VM); cross-OS replay rate |
| C5 Undo and risk tiers | Tiers, request guard, run-time Shield, injection boundary, undo journal, kill switch; safety pilot 13/13 | Full 20-task safety suite with ambiguous requests |
| C6 Open benchmark and timing data | 15-task dev split, 13-task safety suite, per-stage timing for every run, published with the code | 35-task frozen test split, 8-task forge suite, 840 runs |

## 7. Plan for CSE499B

The timeline of proposal Figure 5 is unchanged. R2 in-app control with pywinauto (UIA) and pyatspi (AT-SPI) and growth to 45 tools are due on 24 January; R3, speculative perception in use and Tool Forge by the 21 February feature freeze; the frozen test split, the B1 and B2 baselines with a hosted model, the ablations and the 840 main runs by 7 March; the final report and v1.0 on 21 March.

## References

[1] T. Xie et al., "OSWorld: Benchmarking multimodal agents for open-ended tasks in real computer environments," NeurIPS 2024 (Datasets and Benchmarks).
[3] R. Abhyankar, Q. Qi and Y. Zhang, "OSWorld-Human: Benchmarking the efficiency of computer-use agents," MLSys 2026.
[8] J. Lu et al., "AXIS: Efficient human-agent-computer interaction with API-first LLM-based agents," ACL 2025.
[9] S. Kim et al., "An LLM compiler for parallel function calling," ICML 2024.
[11] S. Yao et al., "ReAct: Synergizing reasoning and acting in language models," ICLR 2023.
[13] G. Wang et al., "Voyager: An open-ended embodied agent with large language models," TMLR 2024.
[14] Z. Z. Wang et al., "Agent workflow memory," ICML 2025.

Reference numbers follow the proposal's list, which has the full entries.
