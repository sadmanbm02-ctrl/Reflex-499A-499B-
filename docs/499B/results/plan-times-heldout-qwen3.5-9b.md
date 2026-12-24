Plan-only test of 0 requests no tool can do and 8 it can. 2026-12-25.

| Model | Grammar | Valid plans | Correct (extra requests) | Median ms per plan | Median tokens written |
|---|---|---|---|---|---|
| qwen3.5:9b | on | 8/8 | 7/8 | 948 | 32 |

Check before changing anything (qwen3.5:9b, grammar on): it questioned 2 of 7 plans not marked wrong.

Valid but wrong tool choice:

* Remind me in three quarters of an hour to stretch (qwen3.5:9b, grammar on)
