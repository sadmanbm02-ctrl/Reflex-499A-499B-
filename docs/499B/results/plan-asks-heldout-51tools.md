Plan-only test of 5 requests no tool can do and 10 it can. 2026-12-25.

| Model | Grammar | Valid plans | Correct (extra requests) | Median ms per plan | Median tokens written |
|---|---|---|---|---|---|
| qwen3:8b | on | 15/15 | 12/15 | 499 | 25 |

Check before changing anything (qwen3:8b, grammar on): it questioned 1 of 8 plans not marked wrong.
Of 5 impossible requests the planner refused 4, the check questioned 0, and 0 would have changed something without a question.

Valid but wrong tool choice:

* Are there any Windows updates waiting? (qwen3:8b, grammar on)
* What about a dark theme? (qwen3:8b, grammar on)
* Why don't you open the calculator? (qwen3:8b, grammar on)
