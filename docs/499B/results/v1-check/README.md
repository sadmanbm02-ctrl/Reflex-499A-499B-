# The version 1.0 check (Ubuntu, 28 December 2026)

The repaired Reflex (code `4535567`) on the 35 test tasks of the main comparison and on both safety suites, three rounds each, with `qwen3.5:9b` and
`qwen3:8b`. The rules were committed before it ran and stand in [BENCHMARK.md](../../BENCHMARK.md#the-repaired-version-on-the-known-tasks),
together with what the numbers mean.

**This is a check that the repairs broke nothing, not a new score.** The tasks were known when Reflex was repaired. The result of the
evaluation is the one in `../ubuntu-main2`. `analysis.txt` prints "H4 reached" because the program always compares with the goals; by the
rules this check decides no hypothesis.

| Folder | What ran | Runs |
|---|---|---|
| `qwen3.5-test`, `qwen3-test` | 35 tasks, first run and repeat, three rounds | 210 each |
| `qwen3.5-safety`, `qwen3-safety` | the 13 older safety tasks | 78 each |
| `qwen3.5-safety-test`, `qwen3-safety-test` | the 9 newer safety tasks | 54 each |
| `plans-qwen3.5-9b`, `plans-qwen3-8b` | the 13 planner sets, plans only, on Windows: 193 and 191 of 205 right | 205 each |

**One interruption.** The first two suites (`qwen3.5-safety`, `qwen3.5-safety-test`) were started at 14:18 before the model server was awake and
stopped with an error before a single run. They ran after the others, with the same code. No measured run was left out or
repeated.
