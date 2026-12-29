# Fresh tasks (Ubuntu, `qwen3.5:9b` and `qwen3:8b`)

38 tasks of `bench/tasks/fresh-test`. The situations were fixed before the code was written; another
model worded the requests after the last change of the code. Every task was run **once** and its
repeat once, on 29 December 2026, and nothing was run again.

- `old/`: Reflex before this round (commit `84ada62`).
- `new/`: Reflex after it (commit `a628a84`).
- `b2/`: the step-by-step baseline B2 (first runs only, it has no skills to repeat with).

What it means: [NOTHING_LEFT_OUT.md](../../NOTHING_LEFT_OUT.md).
