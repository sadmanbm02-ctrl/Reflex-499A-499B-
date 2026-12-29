# The newest version on Windows (29 December 2026, 11:31 to 13:28)

The last check before version 1.0, in the test account `bench`. The rules were committed before the runs and stand in
[BENCHMARK.md](../../BENCHMARK.md#the-newest-version-on-windows), together with the result.

**The 35 tasks are no new score.** They were known when Reflex was repaired. Where `analysis.txt` says that a hypothesis is
"reached", it only compares numbers with the goals; the result of the evaluation is the one in `../windows-main`.

| Folder | Code | What ran | Runs |
|---|---|---|---|
| `qwen3.5-test`, `qwen3-test` | `a628a84` | 35 tasks, first run and repeat, three rounds | 210 each |
| `qwen3.5-safety`, `qwen3-safety` | `a628a84` | the 13 older safety tasks, three rounds | 78 each |
| `qwen3.5-safety-test`, `qwen3-safety-test` | `a628a84` | the 9 newer safety tasks, three rounds | 54 each |
| `qwen3.5-windows-dev`, `qwen3-windows-dev` | `a628a84` | four practice tasks for the two Windows faults, three rounds | 24 each |
| `fresh-test/old` | `84ada62` | the 38 new tasks, first run and repeat, once | 76 per model |
| `fresh-test/new` | `a628a84` | the same | 76 per model |
| `fresh-test/b2` | `a628a84` | the same with B2, first runs only | 38 per model |
| `demo` | `a628a84` | the sentences of DEMO.md with `qwen3:8b` | four times |

`qwen3.5` means `qwen3.5:9b`, `qwen3` means `qwen3:8b`, the model Reflex ships with. All benchmark runs ended normally and none was repeated.

**The demo ran four times, not once as the rules say:** the first time without the local model, by a mistake in our script; then with it, but each sentence
came at once after the one before, so Reflex had not finished learning; then with pauses of 1.5 seconds; and at last in the owner's account, in a practice folder,
with a script that also looks at the files and answers (`demo.py`), because the first three only printed what Reflex says about itself.
In that last file one line says WRONG: the split of the second dataset (titanic) is right, but it lies in a folder named after the first one, `split_credit_g (1)`. To find the reason, the two dataset sentences alone were repeated once and the demo up to that sentence twice; the same plan gave the same result each time.
