# Repair tasks (Ubuntu, `qwen3.5:9b`)

The 22 tasks of `bench/tasks/repair-test` were written after the first comparison, to hit the
faults it had shown, and frozen before any agent saw them. They are harder for Reflex than an
ordinary mix on purpose: compare **before** with **after**, not with the 35 test tasks.

- `before/`: the code of commit `75943fd` (what the main comparison measured), 3 rounds, Reflex and
  the step-by-step baseline B2. 27 December 2026.
- `after/`: the repaired code (tag `repairs-final`, commit `c9e89bd`), 3 rounds, Reflex and B2, run
  **once**. 27 December 2026.

Reflex's first runs: 45% before, 77% after. B2: 73% and 77%. What this means, what got worse and
what still fails: [REPAIRS.md](../../REPAIRS.md).

The 13 tasks of `repair-dev` (`../ubuntu-repair-dev`) were free to use while repairing.
