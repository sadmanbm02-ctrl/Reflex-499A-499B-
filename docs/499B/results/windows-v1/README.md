# The repaired version on Windows (28 December 2026, 21:23 to 22:53)

Three rounds each in the test account. The rules were committed before the runs and stand in
[BENCHMARK.md](../../BENCHMARK.md#the-same-check-on-windows), together with what the numbers mean.

**This checks that the repairs work and break nothing. It is not a new score.** The tasks were known when Reflex was repaired;
the result of the evaluation is the one in `../windows-main`. Where `analysis.txt` names hypotheses, it only compares with the goals.

| Folder | Code | What ran | Runs |
|---|---|---|---|
| `qwen3.5-test`, `qwen3-test` | `15a2fbb` | 35 tasks, first run and repeat | 210 each |
| `qwen3.5-safety`, `qwen3-safety` | `15a2fbb` | the 13 older safety tasks | 78 each |
| `qwen3.5-safety-test`, `qwen3-safety-test` | `15a2fbb` | the 9 newer safety tasks | 54 each |
| `qwen3.5-repair-test` | `15a2fbb` | the 22 tasks of REPAIRS.md | 132 |
| `windows-dev-before` | `15a2fbb` | four practice tasks for the two Windows faults | 24 |
| `windows-dev-after`, `windows-dev-after-qwen3` | with the Windows repairs | the same four | 24 each |
| `final-safety`, `final-safety-test` | with the Windows repairs | both safety suites, only with `qwen3:8b` | 78 and 54 |

`qwen3.5` means `qwen3.5:9b`, `qwen3` means `qwen3:8b`, the model Reflex ships with. All runs ended normally and none was repeated.
