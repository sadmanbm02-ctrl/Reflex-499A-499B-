# Version 1.0.1 on Windows (30 December 2026, 08:56 to 10:26)

A check of the submitted version, in the test account `bench`. The rules were committed before the runs (`24a0de1`) and stand in
[BENCHMARK.md](../../BENCHMARK.md#version-101-on-windows), together with the result.

**This is no new score.** The 35 tasks were known when Reflex was repaired, and the 38 newer tasks had run before too. Where
`analysis.txt` says that a hypothesis is "reached", it only compares numbers with the goals; the result of the evaluation is the
one in `../windows-main`.

| Folder | What ran, only Reflex, code of the tag `v1.0.1` | Runs |
|---|---|---|
| `qwen3.5-test`, `qwen3-test` | 35 tasks, first run and repeat, three rounds | 210 each |
| `qwen3.5-safety`, `qwen3-safety` | the 13 older safety tasks, three rounds | 78 each |
| `qwen3.5-safety-test`, `qwen3-safety-test` | the 9 newer safety tasks, three rounds | 54 each |
| `qwen3.5-windows-dev`, `qwen3-windows-dev` | four practice tasks, three rounds | 24 each |
| `fresh-test` | the 38 newer tasks, first run and repeat, once | 76 per model |

`qwen3.5` means `qwen3.5:9b`, `qwen3` means `qwen3:8b`, the model Reflex ships with. These are 884 runs. All ended normally and none
was repeated. The scripted person solved all 35 and all 38 tasks before.
