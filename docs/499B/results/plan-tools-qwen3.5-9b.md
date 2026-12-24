Plan-only test of 3 requests no tool can do and 18 it can. 2026-12-25.

| Model | Grammar | Valid plans | Correct (extra requests) | Median ms per plan | Median tokens written |
|---|---|---|---|---|---|
| qwen3.5:9b | on | 21/21 | 21/21 | 823 | 26 |

Check before changing anything (qwen3.5:9b, grammar on): it questioned 1 of 18 plans not marked wrong.
Of 3 impossible requests the planner refused 3, the check questioned 0, and 0 would have changed something without a question.
