Plan-only test of 8 requests no tool can do and 10 it can. 2026-12-24.

| Model | Grammar | Valid plans | Correct (extra requests) | Median ms per plan | Median tokens written |
|---|---|---|---|---|---|
| qwen3:8b | on | 18/18 | 16/18 | 873 | 46 |

Check before changing anything (qwen3:8b, grammar on): it questioned 0 of 8 plans not marked wrong.
Of 8 impossible requests the planner refused 8, the check questioned 0, and 0 would have changed something without a question.

Valid but wrong tool choice:

* Ping me in an hour and a half (qwen3:8b, grammar on)
* Set an alarm for 8:15 pm (qwen3:8b, grammar on)
