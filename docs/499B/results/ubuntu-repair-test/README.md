# Repair tasks (Ubuntu, `qwen3.5:9b`)

The 22 tasks of `bench/tasks/repair-test` were written after the first comparison, to hit the
faults it had shown, and frozen before any agent saw them. They are harder for Reflex than an
ordinary mix on purpose: compare **before** with **after**, not with the 35 test tasks.

- `before/`: the code of commit `75943fd` (what the main comparison measured), 3 rounds, and
  the step-by-step baseline B2 on the same tasks. 27 December 2026.
- `after/`: the repaired code, run once when the repairs were finished.

The 13 tasks of `repair-dev` (`../ubuntu-repair-dev`) were free to use while repairing.
