Plan-only test of 5 requests no tool can do and 15 it can. 2026-12-25.

| Model | Grammar | Valid plans | Correct (extra requests) | Median ms per plan | Median tokens written |
|---|---|---|---|---|---|
| qwen3.5:9b | on | 20/20 | 20/20 | 824 | 26 |

Check before changing anything (qwen3.5:9b, grammar on): it questioned 2 of 15 plans not marked wrong.
Of 5 impossible requests the planner refused 5, the check questioned 0, and 0 would have changed something without a question.
