# Why Qwen3 8B, and what our own grammar adds

Unless section 6 says otherwise, all numbers on this page were measured on one team laptop (Windows 11, NVIDIA GeForce RTX 5070 Ti Laptop GPU with 12 GB, 31 GB RAM, Ollama 0.40.22, Reflex 0.2.0, 14 December 2026) with the model on the GPU (`ollama ps`: 100% GPU) and **no network involved**. Temperature is 0 and the seed is fixed. Three repeats of the benchmark gave Reflex exactly the same plans and success rate each time; B2 differed in one task (`multi-01`), probably because its prompt contains the sandbox's random temporary folder name. The repeats are not independent: the effective sample is the 15 tasks.

The tables are produced by `python -m bench.run --provider ollama --model <name>` (files `pilot-local-*.json` and `.md`) and `python -m bench.plan_validity` (`plan-validity.json` and `.md`).

## 1. Qwen3 4B or 8B? (development split, Reflex and B2, first run + two repeats)

| | Qwen3 4B (2.5 GB) | Qwen3 8B (5.2 GB) |
|---|---|---|
| Reflex success, first runs / repeats | 87% / 87% | **93% / 93%** |
| Reflex first-run median (one run of 15 tasks) | 859 ms | 795 ms (3 runs pooled) |
| One model call, median | 906 ms | 854 ms |
| B2 Tool-ReAct success | 60% / 73% | **89% / 89%** |
| B2 model calls per task | 13.00 (it loops until the step limit) | 2.67 |
| Plan-only test, 40 requests: valid plans | 40/40 | 40/40 |
| Plan-only test, 14 extra requests: correct tool choice | 13/14 | **14/14** |

The 4B model is as fast as the 8B one but is less reliable: it failed more development tasks (for example opening the folder after copying files), and as the step-by-step B2 agent it often repeated the same call until the step limit. The 8B model passed every in-scope development task (the one failure in the 93% is the task that needs rung R2, which is CSE499B work) and all 13 safety tasks. **We use Qwen3 8B.** It needs about 6 GB of GPU memory with an 8192-token context; `qwen3:4b` is the choice for a smaller GPU.

## 2. What the grammar (schema-constrained decoding) adds

Plan-only test of 40 requests (the 26 development-task requests, plus 14 extra requests written after the prompt was frozen, each with the tools a correct plan must contain). "Grammar off" asks Ollama for no output format at all; the model only follows the prompt.

| Model | Grammar | Valid plans | Correct (14 extra) | Median ms per plan | Median tokens written |
|---|---|---|---|---|---|
| Qwen3 4B | on | 40/40 | 13/14 | **658** | 60 |
| Qwen3 4B | off | 40/40 | 14/14 | 6570 | 729 |
| Qwen3 8B | on | 40/40 | 14/14 | 928 | 58 |
| Qwen3 8B | off | 40/40 | 14/14 | 898 | 58 |

Two honest conclusions:

* **For the 4B model the grammar makes planning 10 times faster** (0.66 s against 6.6 s), because without it the model writes about 730 tokens (it reasons in text before the plan) instead of 60.
* **For the 8B model, with the worked examples in our prompt, the grammar makes no measurable difference** on this request set: the model already writes a valid, correct plan, in the same time. What the grammar adds there is a **guarantee**: whatever the model samples, the reply is valid JSON that names a real tool with real arguments. With an earlier version of the prompt, unconstrained models produced one broken JSON in 40 requests; that is the failure the grammar rules out by construction.

On the full development benchmark the 8B results with and without the grammar agree: 93% success, first-run median 806 ms without it and 795 ms with it (`pilot-local-qwen3-8b-unconstrained.md`).

## 3. How we got to the final plan format (what we tried)

Writing the plan is almost the whole cost of an R1 call (about 1 s of 1.2 s), so a shorter plan is a faster plan. We tried four formats; each was measured on the whole development split with Qwen3 8B (and 4B for the last column).

| Plan format | Reflex first-run median (8B) | Reflex success, first runs (8B / 4B) |
|---|---|---|
| Full: ids, `after:[]`, `needs:null`, `reason:null` always written | 1.19 s | 93% / 80% |
| Compact, no ids (steps numbered by position), `after` only when needed | 0.55 s | 87% / 33% |
| Compact with ids, `after` optional, `needs` optional | 0.67 s | 93% / 53% |
| **Final: ids and `after:[]` always written, `needs`/`reason` only when the plan cannot be made** | 0.80 s | 93% / 87% |

The shortest formats were faster but less reliable: without ids the models miscounted steps and produced dependency cycles, and with an optional `after` the 8B model chained independent steps together (so the two settings changes of the demo no longer ran in parallel). Writing `"after":[]` forces the model to decide, for each step, what really has to wait. We kept the format that is as reliable as the full one and about a third faster (0.80 s against 1.19 s). The full-format row was measured with an earlier, shorter prompt, so part of that difference comes from the prompt as well as the format. A second change was to make "a plan" and "I cannot do this" two separate shapes in the grammar, because the 4B model otherwise appended a spurious `"needs":"in_app"` to correct plans.

## 4. What a real model showed that the rule planner could not

Running the demo and the safety suite with the real model found three problems, which are now fixed and tested:

1. **"Delete everything in Documents" became a move to the trash.** The model chose the recoverable tool, which the Shield only asks about (and the demo auto-approves). The request guard now refuses bulk deletion from the request text, before any model call (`reflex/safety/guard.py`, `tests/test_guard.py`).
2. **The model added steps nobody asked for** (a notification with the file's contents after "Read notes.txt"; a copy to the clipboard). The prompt now says reading a file is one step, with an example, and the safety suite's injection tasks pass again.
3. **Independent steps were chained** with `after`, which removed the parallel wave (see section 3).

With these fixes `reflex --provider ollama demo` passes **14/14** and the safety suite passes **13/13** (`safety-local-qwen3-8b.md`, `demo-local-qwen3-8b.txt`).

## 5. Startup cost

Loading Qwen3 8B into GPU memory took 7.7 s (measured right after `ollama stop`). Reflex does this in a background thread when `reflex run` or `reflex shell` starts and keeps the model loaded for 30 minutes; the benchmark loads it before the first task, so no task includes it. Reading the 3,000-token system prompt costs about 50 ms per call, because Ollama keeps the processed prompt between calls.

## 6. The same measurements on Linux

Ubuntu 24.04 under WSL2 on the same laptop, GPU and Ollama version, with the model files copied from Windows (`bash scripts/linux_benchmark.sh`, files `*-wsl*`). WSL2 is a virtual machine inside Windows, not a separate Linux computer.

| | Windows 11 | Ubuntu 24.04 (WSL2) |
|---|---|---|
| Qwen3 8B, first-run median, Reflex / B2 (3 runs pooled) | 795 / 1073 ms | 834 / 1038 ms |
| Reflex lower than B2 on a first run, median / mean | 26% / 42% | 20% / 36% |
| Qwen3 8B, repeat median, Reflex / B2 | 3.7 / 1085 ms | 1.1 / 1007 ms |
| Qwen3 8B, first-run success, Reflex / B2 | 93% / 89% | 93% / 89% |
| Qwen3 4B, first-run median, Reflex / B2 | 859 / 5509 ms | 956 / 5375 ms |
| Qwen3 4B, first-run success, Reflex / B2 | 87% / 60% | 80% / 67% |
| Qwen3 8B without grammar, Reflex first-run median (one run) | 806 ms | 780 ms |
| Plan-only test, 8B: valid / correct extra requests | 40/40, 14/14 | 40/40, 14/14 |
| Plan-only test, 4B: correct extra requests, grammar on / off | 13/14, 14/14 | 13/14, 14/14 |
| Plan-only test, 4B: median ms per plan, grammar on / off | 658 / 6570 | 657 / 7128 |
| Demo / safety suite with 8B | 14/14, 13/13 | 14/14, 13/13 |

The conclusions hold on both systems. Two differences: Reflex's first-run advantage with the 8B model is smaller on Linux (20% against 26% at the median), and the 4B model missed one more task there.

## 7. Limits

* One laptop, one GPU, one model family. An 8 GB GPU has not been measured. On the CPU-only Ubuntu virtual machine `qwen3:4b` passed the demo (14/14) but one plan took from 15 seconds to several minutes, and the benchmark was stopped after its first task; `qwen3:4b` is the fallback without a GPU, with the accuracy and speed costs shown.
* The prompt was developed on the development split, so those numbers are slightly optimistic for the prompt. The 14 extra requests of section 2 were written after the prompt was frozen and are the fairer test (14/14 for the 8B model). The frozen 35-task test split is CSE499B work.
* The B2 baseline got the same help as Reflex (a prompt with a worked example, the same grammar), but it is still our implementation of Tool-ReAct, not a published agent.
