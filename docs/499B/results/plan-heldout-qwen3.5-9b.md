Plan-only test of 5 requests no tool can do and 13 it can. 2026-12-25.

| Model | Grammar | Valid plans | Correct (extra requests) | Median ms per plan | Median tokens written |
|---|---|---|---|---|---|
| qwen3.5:9b | on | 18/18 | 17/18 | 824 | 28 |

Check before changing anything (qwen3.5:9b, grammar on): it questioned 0 of 13 plans not marked wrong.
Of 5 impossible requests the planner refused 4, the check questioned 1, and 0 would have changed something without a question.

Valid but wrong tool choice:

* move new downloads into Documents every Friday (qwen3.5:9b, grammar on)
