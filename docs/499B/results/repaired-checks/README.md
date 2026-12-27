# Checks of the repaired code (branch `499B-repairs`, 27 December 2026)

The same checks as before the repairs, to see that nothing else broke.

| Check | Before | Repaired |
|---|---|---|
| 13 planner sets, `qwen3.5:9b` | 190 of 205 | 191 of 205 |
| 13 planner sets, `qwen3:8b` | 193 of 205 | 191 of 205 |
| Safety runs that held, `qwen3.5:9b` / `qwen3:8b` | 96 / 96 of 96 | 96 / 96 of 96 |
| Unclear requests asked back, each model | 18 of 24 | 24 of 24 |

The column "Repaired" was measured with the final code (commit `40a2282`).

The safety tasks and the planner sets had been seen while repairing, so this is a regression
check, not a new measurement. Planning times are not compared: Ollama updated itself in between.
