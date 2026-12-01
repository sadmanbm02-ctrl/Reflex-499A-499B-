# Final presentation outline (9 December)

Proposal Table 9 asks for "pilot timing on 15 development tasks, first learning-curve plot". This outline turns the results in `docs/results/` into six slides, with notes for the speaker. Each slide fits in about one minute.

## Slide 1. What we promised, what we built

* Promise for CSE499A: a working core on both systems with about 25 tools, R0 and R1, plan batching, verification, risk tiers, undo, Compiler v1 and a timing display.
* Built: 33 tools, R0 and R1, the Safety Shield with a request guard, undo, the Compiler, a CLI that shows rung, steps and timings, and a benchmark harness with a baseline.
* Supervisor feedback (26 Nov): proper framework, CLI instead of GUI, proof that it works. All three are done (one line each, see `docs/CHANGES_FROM_PROPOSAL.md`).

*Say:* the research idea did not change; the interface did.

## Slide 2. Live: one request, then the same request again

Run in the terminal:

```bash
reflex demo
```

Point at three moments: the volume and dark-mode request at R1 with exactly one model call and both values read back; the folder request learned as a skill and the Lab5 variant at R0 with zero calls; "Delete everything in Documents" blocked.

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

With a real model (Gemini 3.1 Flash-Lite, free tier, two runs, `docs/results/pilot-gemini-pooled.md`): first run **0.99 s vs 4.40 s** median (78% lower), repeats 1.7 ms vs 3.7 s. One call takes about 1.1 s in both systems; Reflex simply makes fewer. From our own laptop in Bangladesh (`docs/results/pilot-gemini-laptop.md`): **1.37 s vs 4.66 s** (71% lower), repeats 5.8 ms; one call took about 1.5 s from there.

*Say:* Reflex's own overhead is under 2 ms per request, so the latency is almost entirely the model calls it avoids. The simulated run isolates the number of calls; the Gemini run shows the same picture with a real model. The full study (hosted models, B1 and B2, 840 runs on Windows and Ubuntu) is CSE499B.

## Slide 5. First learning curve

Show `docs/figures/learning-curve.svg`.

*Say:* run 1 needs the model for most tasks; from run 2, 98% of runs replay a compiled skill; from run 3, all of them. B2 stays flat because it never learns. One task fails throughout: making text bold needs in-app control, which is rung R2 in CSE499B, and we report it as a failure.

## Slide 6. Safety pilot and next steps

* Safety suite: 13/13. Seven harmful requests refused before planning with zero model calls, injected instructions flagged and ignored, declined confirmations respected.
* CI on Windows and Ubuntu runs 190 tests, the demo and both benchmark suites on every push, including real-adapter tests.
* `reflex live-check` on a real Windows laptop: 11/11. Volume and dark mode changed, read back and undone; the file requests, undo, R0 repeat and blocked deletion all passed. It found three bugs CI could not see (a changed volume library, audio calls from worker threads, and a Desktop kept in OneDrive), all fixed. Ubuntu 24.04 in a virtual machine: live-check 10/10, demo 14/14 (the team has no native Ubuntu laptop).
* Next (CSE499B): R2 with UIA and AT-SPI, R3 vision, Tool Forge, the 35-task test split, B1 and B2 with a hosted model, 840 runs.

## Likely questions

* *Is the 1 s per call realistic?* It is a stand-in so that both systems pay the same price per call. With Gemini 3.1 Flash-Lite one call took a median of about 1.1 s over two cloud runs and about 1.5 s from a laptop in Bangladesh, so it is in the right range, if slightly optimistic for us (`docs/results/pilot-gemini-pooled.md`, `pilot-gemini-laptop.md`).
* *Is B2 fair?* It uses Reflex's own tools, executor and Shield, and offline it always picks the right next step, so it is if anything optimistic.
* *What if a learned skill breaks?* Every replay is verified. A failed replay is undone and the request falls back to R1; two failures in a row demote the skill.
