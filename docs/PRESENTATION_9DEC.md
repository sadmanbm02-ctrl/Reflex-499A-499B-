# Presentation outline (updated 14 December for the local-model version, v0.2.0)

This is the earlier six-slide plan. The [current 16-slide presentation](final-presentation/Reflex_CSE499A_Final_Presentation.pptx) includes the demonstration, results and speaker notes.

Proposal Table 9 asks for "pilot timing on 15 development tasks, first learning-curve plot". This outline turns the results in `docs/results/` into six slides, with notes for the speaker. Each slide fits in about one minute.

## Slide 1. What we promised, what we built

* Promise for CSE499A: a working core on both systems with about 25 tools, R0 and R1, plan batching, verification, risk tiers, undo, Compiler v1 and a timing display.
* Built: 33 tools, R0 and R1, the Safety Shield with a request guard, undo, the Compiler, a CLI that shows rung, steps and timings, and a benchmark harness with a baseline.
* Supervisor feedback (26 Nov): proper framework, CLI instead of GUI, proof that it works. All three are done (one line each, see `docs/CHANGES_FROM_PROPOSAL.md`).
* Supervisor feedback (December): do not rely on a ready-made hosted model. Reflex now plans with **Qwen3 8B running on our own laptop through Ollama**, and the engineering that makes a small local model dependable is ours: an output grammar built from our tool catalogue, a prompt written for it, a warm start, deterministic decoding.

*Say:* the research idea did not change; the interface and the model did.

## Slide 2. Live: one request, then the same request again

Run in the terminal:

```bash
reflex demo
```

Run it as it is (offline planner, the same on every machine), then run `reflex --provider ollama demo` to show the same 14 checks with Qwen3 planning. Point at three moments: the volume and dark-mode request at R1 with exactly one model call and both values read back; the folder request learned as a skill and the Lab5 variant at R0 with zero calls; "Delete everything in Documents" blocked.

## Slide 3. Where the time goes

* OSWorld-Human: 87% of Agent S2's task time is model calls; clicks take 1.6% [3].
* So the lever is the number of model calls, not faster clicking.
* Reflex: 0 calls at R0, 1 call at R1. B2 Tool-ReAct (same tools, step by step): one call per step plus one to finish.

## Slide 4. Pilot timing on 15 development tasks

Show the table from `docs/results/dev-learning-curve-1000ms.md` (simulated 1 s per model call):

| | Reflex | B2 Tool-ReAct |
|---|---|---|
| First run: median / mean | 1.0 s / 0.86 s | 2.0 s / 2.65 s |
| Model calls per task | 0.86 | 2.64 |
| Repeats: median | about 1 ms (98% at R0) | 2.0 s |

With the real local model (Qwen3 8B on the laptop GPU, sandboxed desktop, three runs pooled, `docs/results/pilot-local-qwen3-8b-pooled.md`):

| | Reflex | B2 Tool-ReAct |
|---|---|---|
| First run: median / mean | 795 ms / 885 ms | 1073 ms / 1533 ms |
| Model calls per task | 0.86 | 2.67 |
| Repeats: median | **3.7 ms** (96% at R0) | 1085 ms |
| Success | 93% | 89% |

With the smaller Qwen3 4B the first-run median is 84% lower (859 ms against 5.5 s), because a small model used step by step loops.

*Say:* be honest about the first-run median: it is 26% lower, below our 30% target, because with a local model a call is cheap (no network) and Reflex's one call is longer since it writes the whole plan. Our grammar makes that call fast and valid (for the 4B model 10 times faster). The part that does not depend on the model is the repeat: 3.7 ms against 1085 ms, because the verified run became a skill. Reflex's own overhead is under 2 ms per request. The full study (B1 and B2, 840 runs on Windows and Ubuntu) is CSE499B.

## Slide 5. First learning curve

Show `docs/figures/learning-curve.svg`.

*Say:* run 1 needs the model for most tasks; from run 2, 98% of runs replay a compiled skill; from run 3, all of them. B2 stays flat because it never learns. One task fails throughout: making text bold needs in-app control, which is rung R2 in CSE499B, and we report it as a failure.

## Slide 6. Safety pilot and next steps

* Safety suite: 13/13, with the offline planner and with the real Qwen model. All eight harmful requests refused before planning with zero model calls, injected instructions flagged and ignored, declined confirmations respected. Running the real model found that it turned "Delete everything" into a trash move, so the request guard now refuses bulk deletion itself.
* The current suite has 250 tests. On Windows, 236 passed and 14 were skipped. On Ubuntu under WSL2, 233 passed and 17 were skipped.
* `reflex live-check` on a real Windows laptop: 11/11. Volume and dark mode changed, read back and undone; the file requests, undo, R0 repeat and blocked deletion all passed. It found three bugs CI could not see (a changed volume library, audio calls from worker threads, and a Desktop kept in OneDrive), all fixed. Ubuntu 24.04 in a virtual machine: live-check 10/10, demo 14/14 (the team has no native Ubuntu laptop).
* Next (CSE499B): R2 with UIA and AT-SPI, R3 vision, Tool Forge, the 35-task test split, B1 and B2 with local models, 840 runs.

## Likely questions

* *Why a local model, and why Qwen3 8B?* The supervisor asked us not to depend on a hosted model. Qwen3 is open-weight, free, runs offline on the laptop GPU (6 GB), and the 8B version passed every in-scope task and all 14 extra test requests, where the 4B version missed one (`docs/results/local-model-comparison.md`).
* *What is your own contribution on top of the model?* `reflex/llm/grammar.py` compiles our tool catalogue into an output grammar, so the model can only produce plans that name real tools; the prompt, the warm start, the plan format we tuned, the request-guard rule found by running the real model, and the skills that remove the model completely on repeats.
* *Is the 1 s per call realistic?* It is a stand-in so that both systems pay the same price per call. With the local 8B model one call took 0.4 s (one B2 step) to 0.85 s (Reflex's whole plan) on a laptop GPU.
* *Is B2 fair?* It uses Reflex's own tools, executor and Shield. Offline it always picks the right next step (optimistic); with the local model it is a real step-by-step agent that got the same help as Reflex (a prompt with an example and the same grammar), and it passed 89% of the tasks.
* *What if a learned skill breaks?* Every replay is verified. A failed replay is undone and the request falls back to R1; two failures in a row demote the skill.
