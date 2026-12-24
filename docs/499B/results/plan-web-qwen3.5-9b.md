Plan-only test of 8 web and data requests (tools and key arguments checked). 2026-12-25.

| Model | Grammar | Valid plans | Correct (extra requests) | Median ms per plan | Median tokens written |
|---|---|---|---|---|---|
| qwen3.5:9b | on | 8/8 | 7/8 | 1456 | 64 |

Check before changing anything (qwen3.5:9b, grammar on): it questioned 0 of 7 plans not marked wrong.

Valid but wrong tool choice:

* Make a folder called ML on the Desktop, then fetch the iris dataset into it and split it (qwen3.5:9b, grammar on)
