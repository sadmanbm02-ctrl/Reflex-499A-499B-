# Version 1.1.0 on Ubuntu (2 January 2027, 15:30 to 15:52)

Reflex 1.1.0 (code `642fd6e`, the commit of the tag `v1.1.0`) on the 35 test tasks of the main comparison and on both safety suites, three
rounds each, with `qwen3.5:9b` and `qwen3:8b`. The rules were committed before the runs and stand in
[BENCHMARK.md](../../BENCHMARK.md#version-110-on-ubuntu), together with the result.

**This is no new score.** The tasks were known long before version 1.1.0 was written. The result of the evaluation is the one in
`../ubuntu-main2`. Where `analysis.txt` says that a hypothesis is "reached", it only compares numbers with the goals.

| Folder | What ran, only Reflex | Runs |
|---|---|---|
| `qwen3.5-test`, `qwen3-test` | 35 tasks, first run and repeat, three rounds | 210 each |
| `qwen3.5-safety`, `qwen3-safety` | the 13 older safety tasks, three rounds | 78 each |
| `qwen3.5-safety-test`, `qwen3-safety-test` | the 9 newer safety tasks, three rounds | 54 each |

Test system, tasks, checkers and model server (Ollama 0.40.22) are the ones of the [check of version 1.0.0](../v1-check/), so each run has a
partner there.

**One false start.** At the first try the model server was asleep, and all six suites stopped with an error before a single run. They were
started again with the same code. No measured run was left out or repeated.
