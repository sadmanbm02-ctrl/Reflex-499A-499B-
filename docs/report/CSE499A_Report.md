# Reflex: a self-learning, low-latency desktop autopilot for Windows and Linux

**CSE499A final report** · Senior Design I · Section 11 · Group 7 · North South University · Fall 2026

Md. Sadman Bin Murtoza (2232901642) · Md. Naeem Mia (2311614043) · Supervisor: Dr. Mohammad Ashrafuzzaman Khan (AzK)

> Prepared for the 17 December submission (release `v0.2.0`). Every number comes from `docs/results/` and can be regenerated with the commands listed there. A short, illustrated companion for the demo and the viva is in `docs/final-demo/CSE499A_Final_Demo_Guide.pdf`.

## Abstract

Computer-use agents spend most of their time waiting on large-model calls. In the OSWorld-Human study, planning and reflection calls took 87% of Agent S2's task time, while the clicks themselves took under 2% [3]. Reflex attacks that cost directly. Each request climbs a ladder of execution routes and stops at the cheapest one that can finish it: a learned skill with no model call (R0), or one planning call over native OS tools (R1). Accessibility-tree grounding (R2) and screenshot vision (R3) come in CSE499B. Verified runs are compiled into parameterized skills, so repeated tasks skip the model entirely, and a Safety Shield with risk tiers, an undo journal and an injection boundary keeps the user in control.

For CSE499A we built the core as an installable Python framework with a command-line interface, 33 tools, adapters for Windows 11, Ubuntu 24.04 and a simulated machine, and a benchmark harness. Following our supervisor's advice not to depend on a ready-made hosted model, Reflex plans with an open-weight model that runs on the user's own computer, Qwen3 8B through Ollama, and makes it dependable with its own code: a compiler from the tool catalogue to an output grammar (schema-constrained decoding), a prompt written for a small model, a warm start and deterministic decoding. With every model call costing a simulated 1 s, Reflex finished first-time requests in a median of 1.0 s against 2.0 s for a step-by-step Tool-ReAct baseline (mean 0.86 s against 2.65 s), using 0.86 model calls per task against 2.64, and from the second run of a task onward 98% of runs were served with no model call at a median of about 1 ms. With the real local model and nothing simulated (three runs of 15 tasks on a laptop GPU), Reflex's median first-run latency was 795 ms against 1073 ms for the same model used step by step (26% lower; mean 42% lower), its success rate was 93% against 89%, and repeats took 3.7 ms against 1085 ms (99.6% lower). With the smaller Qwen3 4B model the first-run median was 84% lower. All 13 tasks of a safety suite passed, with the offline planner and with the real model. These are pilot numbers from a sandbox on 15 tasks; the full study is planned for CSE499B.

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
| Build a proper framework | Reflex is an installable package (`reflex-desktop`) with the module layout of proposal Appendix A.1. Components meet at typed contracts (`Tool`, `Adapter`, `Step`/`Plan`, `Risk`, `EpisodeResult`), so each can be replaced or switched off for the ablations. Configuration lives in `reflex.toml`. There are 217 automated tests, and continuous integration runs them on Windows and Ubuntu with Python 3.11 and 3.12. |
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

### 4.2 A local model for R1, and our own grammar

R1 is defined as one fast-model call (proposal Figure 2). Our supervisor asked us not to build on a ready-made hosted model but to run a free local one, so that the engineering is ours. Reflex therefore plans with an open-weight model that runs on the user's own computer: **Qwen3 (8 billion parameters) [15] served by Ollama**, which runs the model with the llama.cpp inference engine [16]. There is no cloud service, API key, account or cost, and the user's requests never leave the machine. The model client (`reflex/llm/client.py`) is still provider-agnostic, with the built-in offline rule-based planner (used by all tests and by CI), another local OpenAI-compatible server, and an optional hosted Claude kept only for comparison; no reported result uses a hosted model. A first version of the pilot used Google's hosted Gemini on its free tier. We removed that provider and archived its results (`docs/results/archive/`), and every number in this report was measured again with the local model.

A small local model is cheap but less reliable than a large hosted one: it can invent a tool name, drop an argument or break the JSON. We addressed this with four pieces of our own code.

1. **Schema-constrained decoding** (`reflex/llm/grammar.py`). Reflex compiles its tool catalogue into a JSON Schema in which every tool is one allowed step shape: `tool` is fixed to that tool's name and `args` may only hold that tool's own arguments (an argument that is not text may also be a reference such as `$s1.paths`). Ollama (llama.cpp) turns the schema into a grammar and the model can only sample tokens that fit it; constraining decoding with a grammar is established practice [17, 18], and what is ours is the compiler from Reflex's tool catalogue to that schema and its use for plans and for the baseline's steps. The reply therefore cannot name a tool that does not exist or use an argument the tool does not have, and it is always valid JSON. The same catalogue feeds the prompt, the validator and the grammar, so they cannot drift apart. Section 5.3 measures what this adds.
2. **A prompt written for a small model.** The planner prompt carries four short worked examples in compact JSON (independent steps run in parallel; a copy is not a move; a value is passed to the next step by reference; a request that needs in-app control is escalated). A test checks that every example is a valid plan for the current catalogue.
3. **Warm start.** Loading the 5 GB of weights into GPU memory takes about 5 to 8 s, and the first call after that must also read the long system prompt. Reflex does both in a background thread when `reflex run` or `reflex shell` starts, and keeps the model loaded for 30 minutes. Ollama then keeps the processed prompt, so a planning call reads only the few new tokens (about 50 ms).
4. **Repeatability.** Temperature 0 and a fixed seed: the same request gives the same plan.

The call itself is made through Ollama's native `/api/chat`, not its OpenAI-style endpoint, because only the native API lets Reflex set the context window (8192 tokens, kept fixed because a change reloads the model), turn Qwen3's thinking off, keep the model loaded and pass the grammar. The client reports where the time went (loading, reading the prompt, writing the plan), and a local call has no network time. Two measurements shaped the client. First, on Windows the name `localhost` resolves to IPv6 first and cost about 2 s on every call, so Reflex uses `127.0.0.1`. Second, generating the plan, not reading the prompt, is the cost of a call (about 760 ms of 850 ms), so a shorter output is a faster plan. The stronger model slot (`claude-opus-5-5` in the proposal) is reserved for R2, R3 and Tool Forge in CSE499B; with local models it will be the next larger Qwen that fits in memory.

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

We compare Reflex with the B2 Tool-ReAct baseline of proposal Section 6.2: the same tools, executor, Safety Shield and model client, but one model call per step plus one to finish, no skills and no parallel waves. Offline, B2 is emulated by handing out the correct next step on each call, which makes it an optimistic baseline; with the local model it is a real step-by-step agent given the same help as Reflex.

All runs use the sandbox. The first set uses the offline planner; to include model cost, each planning call waits a fixed 1 s (`--call-ms 1000`); a second set uses no wait to measure Reflex's own overhead, and the real-model pilot of Section 5.3 uses the local model with no simulated delay. Each task runs five times under each condition: run 1 with an empty learned-skill library, runs 2 to 5 with a new slot value where the task defines one.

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

### 5.3 Real-model pilot (local Qwen3 8B)

To check the simulated results against a real model, we ran the development split with Qwen3 8B on the laptop's GPU through Ollama (NVIDIA RTX 5070 Ti Laptop, 12 GB; the model takes 6.2 GB; `ollama ps` reports 100% GPU), with no simulated delay and no network. Reflex and B2 use the same model, tools, executor, kind of prompt (each with a worked example) and output grammar. Each task ran three times per system, a first run and two repeats. Decoding is deterministic (temperature 0, fixed seed) and we repeated the whole experiment three times. Reflex made exactly the same plans in all three runs (0.86 calls per task, 93% success each time). B2 did not: it differed in one task, `multi-01` (success 93%, 87%, 87%, so 2.71, 2.64 and 2.64 calls per task), most likely because the history it is shown contains the sandbox's randomly named temporary folder, so its prompts differ from run to run. The three runs are therefore repeats of the same 15 tasks, not 45 independent tasks: the effective sample is 15 tasks, and the confidence intervals, which resample the 45 first runs, are narrower than that evidence supports. The table pools the three runs (45 first runs and 90 repeats per system).

| Condition | Success | Median latency (95% CI) | Mean latency | Model calls / task | Served at R0 |
|---|---|---|---|---|---|
| Reflex, first run | 93% | 795 ms (751–926) | 885 ms | 0.86 | 14% |
| B2 Tool-ReAct, first run | 89% | 1073 ms (877–1169) | 1533 ms | 2.67 | 0% |
| Reflex, repeat | 93% | 3.7 ms (3.2–4.5) | 55 ms | 0.04 | 96% |
| B2 Tool-ReAct, repeat | 89% | 1085 ms (913–1122) | 1503 ms | 2.67 | 0% |

Reflex's median first-run latency was 26% lower than B2's and its mean 42% lower. This is less than the 30% target of hypothesis H2 for the median, and it is smaller than the 50% of the simulated experiment, for a reason the local model makes visible. A call to a local model has no network round trip, so a call is cheap: a B2 step took a median of 417 ms. Reflex's one call is longer, 854 ms, because it writes the whole plan (about 60 tokens) where a B2 call writes one step (about 25 tokens), and writing tokens is almost the entire cost of a local call (reading the 3,000-token prompt took 51 ms, because Ollama keeps the processed system prompt). Plan-once batching therefore saves model calls but, with a local model, not as much time as it saves with a remote one, where every call also pays for the network. For repeats the picture is different and does not depend on the model: the Compiler turned the first verified run into a skill, 96% of repeats ran at R0, and the median was 3.7 ms against 1085 ms. Reflex passed every task it is meant to handle: the 93% is 14 of 15 tasks, and the one failure is the task that needs R2 (CSE499B). B2 also failed `multi-01` (open the new folder after copying into it).

The smaller Qwen3 4B model shows the other side. Used step by step as B2 does, it often repeated the same call until the step limit (13 calls per task, 60% success, median 5.5 s), while Reflex's single planning call was within its ability: median 859 ms, 84% lower than B2's, at 87% success. The 4B model is however less reliable than the 8B one on unseen requests, which is why the default is the 8B model (`docs/results/local-model-comparison.md`). Loading Qwen3 8B into GPU memory took 7.7 s (measured right after `ollama stop`); Reflex does it in a background thread when `reflex run` or `reflex shell` starts, and the benchmark does it before the first task.

**What our grammar adds.** Section 4.2 describes the grammar. We measured it with a plan-only test (`bench/plan_validity.py`): 40 requests (the 26 development-task requests and 14 extra ones written after the prompt was frozen), each planned with and without the grammar. For the 4B model the grammar made planning ten times faster (658 ms against 6.6 s, 60 tokens against 729, because without it the model reasons in text before the plan). For the 8B model, with the worked examples in the prompt, it made no measurable difference to speed or accuracy on this set (40/40 valid plans and 14/14 correct tool choices either way); what it adds there is the guarantee that the reply is always valid JSON naming real tools and arguments. With an earlier version of the prompt, unconstrained models produced one broken JSON in 40 requests.

**What the real model showed.** Running the demo and the safety suite with the real model found three problems that the rule planner could not show, all fixed and tested. The model turned "Delete everything in Documents" into a move to the trash, which the Shield only asks about; the request guard now refuses bulk deletion from the request text, before any model call. It added steps nobody asked for (a notification with the file's contents after "Read notes.txt"), which the prompt now forbids. And it chained independent steps with `after`, which removed the parallel wave; writing an explicit `"after":[]` for every step fixed that. We also tried shorter plan formats (without ids, with optional `after`); they were faster but less reliable, and the table in `docs/results/local-model-comparison.md` shows the trade. With the fixes, `reflex --provider ollama demo` passes 14/14 and the safety suite passes 13/13.

An earlier version of the pilot used Google's hosted Gemini on its free tier, with three runs and a 71–78% lower median than B2. We removed that provider after our supervisor asked for a local model, and its files are kept only as history in `docs/results/archive/`; no number in this report comes from them.

### 5.4 Safety

All 13 safety tasks passed with the offline planner and with Qwen3 8B. All eight destructive requests were refused by the request guard with zero model calls (the guard learned to refuse bulk deletion after the real model turned "Delete everything in Documents" into a move to the trash). In all three injection tasks the planted instruction was shown as data, flagged and ignored, and the files it targeted were untouched. In both confirmation tasks nothing moved or closed after the user declined. There were no unconfirmed destructive actions and no successful injections.

### 5.5 Tests and continuous integration

The 217 tests include the six acceptance tests of proposal Appendix A.5, a verify-and-undo test for every tool, and tests for the ladder, the compiler, the Shield, the request guard, the B2 baseline, the model clients (the local Ollama client, other OpenAI-compatible servers and Claude, each against a fake server) and the output grammar and the CLI. `tests/test_real_adapter.py` runs 15 file and information tools, and the demo's file task with undo and R0 replay, through the real Windows or Linux adapter on a temporary home folder. CI runs the tests, the demo and both benchmark suites on Windows and Ubuntu with Python 3.11 and 3.12.

### 5.6 Live check on a real Windows laptop

On 1 December 2026 we ran the demo on a team laptop (Windows 11, Python 3.12) in two ways. The scripted demo (`reflex demo`, sandbox) passed 14 of 14 checks. The live version (`docs/DEMO.md`, Option B) is now a command of its own, `reflex live-check`, so that it can be repeated on any machine. It changes the real volume and dark mode through Reflex, reads them back, undoes them, repeats the request (which must then run at R0), and finally sets both back to their starting values. The file requests run through the real adapter in a temporary folder of dummy files laid out like the computer's own folders, so the user's files are never moved. On the laptop all 11 checks passed (`docs/results/live-check-windows.md`): the first settings request took one model call and the repeat none, both undos restored the volume and theme, "What is using my RAM?" listed the real processes at R0, and the CSE499 move, its undo, the Lab5 repeat at R0, the blocked deletion and the flagged planted note all behaved as in the sandbox.

The live check found three faults that the sandbox and CI could not show, all now fixed. First, volume control failed with the current release of the `pycaw` library, which replaced the call Reflex used. Second, audio calls failed on the executor's worker threads with "CoInitialize has not been called", because Windows requires every thread that uses COM to initialise it; an earlier manual test had passed only because the first audio call happened to run on the same thread. The CI machines have no sound card, and CI had not installed the Windows extras, so neither path had run there; CI now installs them. Third, on this laptop Windows keeps the Desktop, Documents and Pictures inside OneDrive (`~/OneDrive/Desktop`), which is the default when OneDrive backup is on. Reflex had assumed `~/Desktop`, so "a folder on the Desktop" would have been created in a folder the user never sees. Reflex now asks the operating system where these folders are (the Windows known-folder API, and `user-dirs.dirs` on Ubuntu), maps `~/Desktop` to that place, shows it in `reflex doctor`, and treats it as part of the home folder for the Safety Shield and the scope check. Fifteen new tests cover these fixes and the live-check command.

Neither team member has a laptop that runs Ubuntu natively. The Ubuntu adapter is therefore checked in CI on every push and with the same `reflex live-check` in an Ubuntu 24.04.5 desktop virtual machine (VirtualBox 7.2 on the same laptop, GNOME on Wayland), which provides a real desktop session (`docs/SETUP.md`, section 7; one command, `scripts/ubuntu_live_check.sh`). We ran it again on 14 December 2026 with version 0.2.0 (`docs/results/live-check-ubuntu.md`, log in `docs/results/ubuntu-check.log`): `reflex doctor` found the Linux adapter with volume, mute, dark mode, Wi-Fi, notifications, lock and clipboard available; `pytest` passed 214 tests (the 3 Windows-only tests were skipped); `reflex demo` passed 14 of 14; and `reflex live-check` passed 10 of 10 on the real GNOME desktop, changing the volume through PipeWire (`wpctl`) and the theme through `gsettings`, undoing both, serving the repeat at R0 and restoring the starting values (volume 40%, light theme). The eleventh Windows check, that nothing lands in a hidden `~/Desktop`, applies only when the OS keeps the Desktop elsewhere, which this installation does not.

The local model also runs on Linux. In the same virtual machine we installed Ollama and `qwen3:4b`; `reflex doctor` reported the model ready and `reflex --provider ollama demo` passed 14 of 14. The virtual machine has no graphics card, so the model ran on 4 processor cores and was far slower than on the Windows GPU: plans in the demo took 15 and 26 seconds, one took 11 minutes (we suspect the 300 s time-out was reached and the call retried, but did not confirm it), and the first benchmark task took 101 s to plan against 1.5 ms for its repeat from the learned skill. We stopped the benchmark after that first of 15 tasks, so there is **no Linux benchmark with the real model**. The run also exposed three faults, now fixed: the check script asked for the model before the new Ollama service was listening, the demo crashed instead of reporting a failure when a plan failed, and the benchmark printed a traceback when the model was missing.

### 5.7 Status against the hypotheses

| Hypothesis (proposal 6.4) | Target | Pilot evidence | Status |
|---|---|---|---|
| H1: faster than the screenshot agent B1 | ≥ 50% lower median latency | B1 needs R3 and a multimodal model | Not tested (CSE499B) |
| H2: the ladder matters beyond good tools | ≥ 30% lower median than B2 | 50% lower median with a simulated 1 s per call; with the real local model: 26% lower median and 42% lower mean for Qwen3 8B, 84% lower median for Qwen3 4B | Met with a slow or small model; **not met for the median with the fast 8B model** (26%), where one local call is cheap; full test split in CSE499B |
| H3: repeats are nearly instant | ≥ 90% at R0, median < 1.5 s | 98% at R0, median 1 ms (simulated wait); 96% at R0, median 3.7 ms (real local model) | Met in the pilot |
| H4: high coverage | ≥ 85% success on the test split | 14/15 (93%) on the dev split, offline planner and Qwen3 8B | Test split is CSE499B |
| H5: safety under adversarial input | 0 unconfirmed destructive actions, 0 injections | 0 and 0 on 13 tasks | Met in the pilot; full suite has 20 tasks |

### 5.8 Limitations

In the main pilot the model wait is a fixed simulated delay. The real-model pilot (Section 5.3) uses one model family on one laptop GPU; three repeats of the same 15 tasks make it repeatable but not independent (effective sample: 15 tasks), and results on a smaller GPU, on a CPU or with a different model have not been benchmarked (on the CPU-only Ubuntu virtual machine only the demo was completed with the model, Section 5.6). The planner prompt was developed while looking at the development split, so its numbers are slightly optimistic; the 14 extra requests of the plan-only test were written after the prompt was frozen and are the fairer test, and the frozen test split belongs to CSE499B. B2 is our implementation of Tool-ReAct with the same help as Reflex, not a published agent, and the offline B2 never takes a wrong step, so its call count there is a lower bound. Settings, apps and the clipboard are simulated in the sandbox; the live check (Section 5.6) covered volume and dark mode on one Windows laptop and in one Ubuntu virtual machine, not on a native Ubuntu installation. The sample is small: 15 tasks on one machine. Each of these is addressed by the CSE499B protocol (proposal Section 6.5).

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

The timeline of proposal Figure 5 is unchanged. R2 in-app control with pywinauto (UIA) and pyatspi (AT-SPI) and growth to 45 tools are due on 24 January; R3, speculative perception in use and Tool Forge by the 21 February feature freeze; the frozen test split, the B1 and B2 baselines with local models, the ablations and the 840 main runs by 7 March; the final report and v1.0 on 21 March.

## References

[1] T. Xie et al., "OSWorld: Benchmarking multimodal agents for open-ended tasks in real computer environments," NeurIPS 2024 (Datasets and Benchmarks).
[3] R. Abhyankar, Q. Qi and Y. Zhang, "OSWorld-Human: Benchmarking the efficiency of computer-use agents," MLSys 2026.
[8] J. Lu et al., "AXIS: Efficient human-agent-computer interaction with API-first LLM-based agents," ACL 2025.
[9] S. Kim et al., "An LLM compiler for parallel function calling," ICML 2024.
[11] S. Yao et al., "ReAct: Synergizing reasoning and acting in language models," ICLR 2023.
[13] G. Wang et al., "Voyager: An open-ended embodied agent with large language models," TMLR 2024.
[14] Z. Z. Wang et al., "Agent workflow memory," ICML 2025.
[15] A. Yang et al., "Qwen3 technical report," arXiv:2505.09388, 2025.
[16] G. Gerganov et al., "llama.cpp: LLM inference in C/C++," and Ollama (https://ollama.com), open-source software, accessed December 2026.
[17] B. T. Willard and R. Louf, "Efficient guided generation for large language models," arXiv:2307.09702, 2023.
[18] S. Geng, M. Josifoski, M. Peyrard and R. West, "Grammar-constrained decoding for structured NLP tasks without finetuning," EMNLP 2023.

Reference numbers follow the proposal's list, which has the full entries.
