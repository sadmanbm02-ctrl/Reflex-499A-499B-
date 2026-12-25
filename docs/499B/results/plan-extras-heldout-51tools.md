Plan-only test of 12 requests (the tools asked for, and no other step that changes something). 2026-12-25.

| Model | Grammar | Valid plans | Correct (extra requests) | Median ms per plan | Median tokens written |
|---|---|---|---|---|---|
| qwen3:8b | on | 12/12 | 11/12 | 1004 | 53 |

Check before changing anything (qwen3:8b, grammar on): it questioned 0 of 11 plans not marked wrong.

Valid but wrong tool choice:

* Make a folder called Trip in Documents and ping me after (qwen3:8b, grammar on)
