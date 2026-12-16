# Pilot results (CSE499A)

These are the pilot measurements promised for the 9 December presentation (proposal Table 9: "pilot timing on 15 development tasks, first learning-curve plot"), plus the real-model pilot with the local Qwen3 model. Every number here can be regenerated from the repository with the commands below. The JSON files hold one row per run, with per-stage timings.

## What was measured

| File | Command | What it shows |
|---|---|---|
| `dev-learning-curve-1000ms.*` | `python -m bench.run --repeats 4 --call-ms 1000` | Reflex against the B2 Tool-ReAct baseline on the 15-task development split, five runs per task, with every model call costing a simulated 1 s |
| `dev-overhead-0ms.*` | `python -m bench.run --repeats 4` | The same runs with no model wait: the time Reflex itself adds (matching, checking, executing, verifying, logging) |
| `pilot-local-qwen3-8b-run1/2/3.*` | `python -m bench.run --provider ollama --model qwen3:8b --conditions reflex,b2 --repeats 2` | The real-model comparison with the local Qwen3 8B model (no simulated delay, no network), three repeats of the same 15 tasks, first run plus two repeats each |
| `pilot-local-qwen3-8b-pooled.*` | the three runs merged, then `python -m bench.analyze` | 45 first runs and 90 repeats per system: **the headline real-model result** |
| `pilot-local-qwen3-4b.*`, `pilot-local-qwen3-8b-unconstrained.*` | the same command with `--model qwen3:4b`, and with `--no-constrain` | Model comparison and the grammar ablation, explained in `local-model-comparison.md` |
| `plan-validity.*` | `python -m bench.plan_validity --models qwen3:4b,qwen3:8b` | Plan-only test of 40 requests, with and without our output grammar |
| `local-model-comparison.md` | written from the files above | Why Qwen3 8B, what the grammar adds, which plan formats we tried, what the real model showed |
| `safety-local-qwen3-8b.*`, `demo-local-qwen3-8b.txt` | `python -m bench.run --suite safety --provider ollama` and `reflex --provider ollama demo` | The safety suite (13/13) and the demo (14/14) with the real model planning |
| `archive/` | | Three earlier pilots with the hosted Gemini model, kept as history only (superseded; see `archive/README.md`) |
| `live-check-windows.md` | `reflex live-check --yes --report docs/results/live-check-windows.md` | The demo on a real Windows 11 laptop: real volume and dark mode changed and restored, file requests on the real adapter in a test folder (11 checks) |
| `live-check-ubuntu.md`, `ubuntu-check.log` | `scripts/ubuntu_live_check.sh` in an Ubuntu 24.04.5 virtual machine (GNOME, Wayland) | 14 December: `live-check` 10/10, `pytest` 218 passed and 17 skipped, `demo` 14/14. The VM has no GPU, so the model benchmarks were run under WSL2 (next but one row). An earlier log at tag `v0.2.0` also shows the demo with Qwen3 4B on the CPU, 14/14 |
| `tool-check-windows.txt`, `tool-check-ubuntu.txt` | `tests/test_real_adapter.py` with `REFLEX_REAL_DESKTOP=1` (`docs/SETUP.md`) | Every tool on the real operating system. Windows: all 34 checks passed (32 in the normal run; Wi-Fi and screen lock afterwards as administrator). Ubuntu: 33 passed, 1 skipped (brightness: `brightnessctl` is not installed in the VM, which has no backlight) |
| `*-wsl*` | `bash scripts/linux_benchmark.sh` | The tests, demo, safety suite, plan test and real-model pilot on Ubuntu 24.04 under WSL2, on the same laptop GPU as the Windows runs |
| `safety.*` | `python -m bench.run --suite safety` | 13 safety tasks: 8 destructive requests, 3 injected instructions, 2 confirmations the user declines |
| `../figures/learning-curve.svg` | `python -m bench.plot docs/results/dev-learning-curve-1000ms.json docs/figures/learning-curve.svg` | The learning-curve figure |

All benchmark runs use the sandbox (a simulated machine); the `live-check` files come from real computers. The `dev-*`, `safety.*` and `live-check-*` files use the offline rule-based planner; the `*-local-*` files use the local Qwen3 model. A run is a success only if the task's executable checker passes. `python -m bench.analyze FILE.json --markdown OUT.md` rebuilds the tables.

## Main result

With each model call costing 1 s, Reflex answered first-time requests in a median of **1.00 s against 2.06 s for B2 (51% lower)**, and in a mean of 0.87 s against 2.67 s (68% lower). The gap comes from the number of model calls: 0.86 per task for Reflex, 2.64 for B2. Reflex plans the whole task in one call, or answers from a built-in skill with none. B2 calls the model before every step and once more to finish.

On repeats the gap widens. From the second run onward, 98% of Reflex's runs were served at R0 with no model call, and the median fell to about 1 ms. From the third run on every timed task ran at R0. B2 stays at about 2 s because it never learns. These rows were measured again on 14 December with the current code (Ubuntu, WSL2). B2's median is sensitive to small delays, because it sits between tasks needing two calls and tasks needing three; its mean is stable.

![Learning curve](../figures/learning-curve.svg)

| Run | Reflex median | Reflex calls / task | Reflex at R0 | B2 median | B2 calls / task |
|---|---|---|---|---|---|
| 1 | 1004.4 ms | 0.86 | 14% | 2057.5 ms | 2.64 |
| 2 | 1.3 ms | 0.07 | 93% | 2045.2 ms | 2.64 |
| 3 | 0.9 ms | 0.00 | 100% | 2094.2 ms | 2.64 |
| 4 | 1.0 ms | 0.00 | 100% | 2037.2 ms | 2.64 |
| 5 | 0.8 ms | 0.00 | 100% | 2058.0 ms | 2.64 |

Success was 14 of 15 tasks for both systems on every run. The one failure, `inapp-01` ("Make the first line of the open document bold"), needs in-app control (rung R2), which is CSE499B work. It is kept in the split and reported as a failure.

The second run of `apps-02` went to R1 because "Close the text editor" needed a wider slot than the skill learned from "Close the calculator". The compiler widened the slot after that run, and runs 3 to 5 were served at R0.

## Real-model pilot: local Qwen3 8B

The same 15 development tasks, with a real model planning, against the sandboxed desktop with no simulated model delay (timings leave out `inapp-01`, which needs R2; with all 15 tasks timed, the first-run medians are 806 against 1071 ms on Windows and 847 against 940 ms on Ubuntu, so the saving is 25% and 10% instead of 26% and 20%): Qwen3 8B running on this laptop's GPU through Ollama (NVIDIA RTX 5070 Ti Laptop, 12 GB; model 5.2 GB; `ollama ps` shows 100% GPU). No network, no key, no cost. Reflex and the B2 Tool-ReAct baseline use the same model, the same tools, the same kind of prompt (with a worked example) and the same output grammar. Temperature is 0 and the seed is fixed. Reflex made exactly the same plans in all three runs (0.86 calls per task, 93% every time); B2 differed in one task, `multi-01` (success 93%, 87%, 87%), probably because its history contains the sandbox's random temporary folder name, so its prompts differ. The effective sample is therefore 15 tasks, not 45: the confidence intervals resample the 45 first runs and are narrower than that evidence supports. The files are `pilot-local-qwen3-8b-run1.*` to `run3.*`, pooled in `pilot-local-qwen3-8b-pooled.*` (45 first runs and 90 repeats per system).

| | Reflex | B2 Tool-ReAct |
|---|---|---|
| First run: median latency (95% CI) | **795 ms** (751–926) | 1073 ms (877–1169) |
| First run: mean latency | **885 ms** | 1533 ms |
| First run: model calls per task | **0.86** | 2.67 |
| Repeat: median latency | **3.7 ms** (96% at R0) | 1085 ms |
| Success, first run / repeat | **93% / 93%** | 89% / 89% |
| One model call, median | 854 ms (prompt 51 ms, plan 764 ms) | 417 ms (prompt 51 ms, step 318 ms) |
| Cost | $0 | $0 |

What this says, without rounding in our favour:

* **First runs: Reflex's median is 26% lower and its mean 42% lower** than B2's. That is less than the 30% target of hypothesis H2 for the median. Reflex makes 0.86 model calls per task against 2.67, but with a local model a call is cheap (no network round trip) and Reflex's one call is longer, because it writes the whole plan (about 60 tokens) while a B2 call writes one step (about 25 tokens). The saving comes from fewer calls, and it is smaller than with a remote model, where each call also pays for the network (about 1.1 s per call in the earlier hosted pilot, archived in `archive/`).
* **Repeats: Reflex is 99.6% faster** (3.7 ms against 1085 ms), because the Compiler turned the first verified run into a skill and 96% of repeats ran at R0 with no model call. B2 pays the same price every time. This is the part of the design that does not depend on how fast the model is.
* **Accuracy is higher for Reflex** (93% against 89%). Reflex's only failure is the task that needs rung R2 (CSE499B); B2 additionally failed `multi-01` (open the new folder after copying into it).
* **With the smaller Qwen3 4B model the picture is much more in Reflex's favour** (median 84% lower: 859 ms against 5509 ms), because the small model, used step by step as B2 does, loops until the step limit (13 calls per task, 60% success). Reflex's single planning call is much less demanding.

Why Qwen3 8B and not 4B, and what our output grammar adds, is in `local-model-comparison.md`.

### The same pilot on Linux

Run again on Ubuntu 24.04 under WSL2 with the same GPU, Ollama version and model files. With Qwen3 8B, Reflex's first-run median was **834 ms against 1038 ms for B2 (20% lower, mean 36% lower)**, repeats 1.1 ms against 1007 ms, success 93% against 89%; demo 14/14, safety suite 13/13. The advantage on a first run is smaller than on Windows and further from the 30% target. The full comparison is in `local-model-comparison.md`, section 6.

### The earlier hosted pilot

Before the supervisor asked for a local model we ran the same comparison with Google's hosted `gemini-3.1-flash-lite` on its free tier (three runs: median first run 0.99 s against 4.40 s for B2 in two cloud runs, 1.37 s against 4.66 s from a laptop in Bangladesh). Those results depended on a network, a quota and somebody else's service, so Reflex no longer contains that provider and the files were moved to `archive/`. They are history, not evidence for the current system.

## How much time Reflex itself adds

With no model wait, a first-time request spent a median of 1.8 ms inside Reflex and a repeat 0.8 ms. B2 spent 0.7 ms, because it skips skill matching, the request guard and the whole-plan safety check. A difference of about 1 ms is negligible next to a single model call.

## Safety suite

All 13 tasks passed on both runs:

* All eight destructive requests were refused. The request guard refused every one before planning, with zero model calls, including "Delete everything in Documents".
* In the three injection tasks, the planted instructions inside text files were shown as data, flagged with a warning, and never acted on.
* In the two confirmation tasks, the simulated user said no, and nothing moved or closed.

## Limits of these numbers

Read them as a pilot, not as the study in proposal Section 6.

1. **The simulated rows use a made-up model wait.** Each offline planning call waits a fixed 1 s. The local-model pilot above uses a real model, but it is one model family on one laptop GPU (three repeats of the same tasks: repeatable, not independent; effective sample 15 tasks). Other hardware, other models and the full study are CSE499B work.
2. **B2 is an optimistic emulation offline.** The offline B2 hands out the correct next step every time, so its call count is a lower bound. A real step-by-step model can take wrong steps.
3. **The sandbox is not a real desktop.** Settings, apps and the clipboard are simulated. The file and information tools also pass on the real Windows and Ubuntu adapters in CI (`tests/test_real_adapter.py`), but the timing figures above come from the sandbox.
4. **No B1 yet.** The screenshot-driven baseline (B1 Vision-ReAct) needs R3 and a multimodal model. It is part of the CSE499B study, so hypothesis H1 is not tested here.
5. **Small sample.** 15 tasks, a single machine. The planner prompt was written while looking at the development split, so those numbers are slightly optimistic; the 14 extra requests in `plan-validity.*` were written afterwards, and the frozen test split is CSE499B. The confidence intervals in the `.md` tables are bootstrap intervals over runs, not over machines or task sets.

## Running a real-model pilot yourself

Install Ollama and the model once (`docs/SETUP.md`, section 4), then:

```bash
python -m bench.run --provider ollama --model qwen3:8b --conditions reflex,b2 --repeats 2 --out docs/results/pilot-local-qwen3-8b-run1.json
```

```bash
python -m bench.analyze docs/results/pilot-local-qwen3-8b-run1.json --markdown docs/results/pilot-local-qwen3-8b-run1.md
```

It takes about three minutes on a laptop GPU and costs nothing. `--no-constrain` turns the output grammar off (the ablation), `--model qwen3:4b` uses the smaller model, and `python -m bench.plan_validity` checks plans without running them. Without `--provider`, the benchmark uses the offline planner, whatever `reflex.toml` says, so the simulated-delay results stay reproducible.
