Plan-only test of 5 requests no tool can do and 13 it can. 2026-12-25.

| Model | Grammar | Valid plans | Correct (extra requests) | Median ms per plan | Median tokens written |
|---|---|---|---|---|---|
| qwen3:8b | on | 18/18 | 18/18 | 594 | 28 |

Check before changing anything (qwen3:8b, grammar on): it questioned 0 of 13 plans not marked wrong.
Of 5 impossible requests the planner refused 5, the check questioned 0, and 0 would have changed something without a question.
