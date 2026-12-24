Plan-only test of 12 requests no tool can do and 6 it can. 2026-12-25.

| Model | Grammar | Valid plans | Correct (extra requests) | Median ms per plan | Median tokens written |
|---|---|---|---|---|---|
| qwen3.5:9b | on | 18/18 | 14/18 | 847 | 25 |

Check before changing anything (qwen3.5:9b, grammar on): it questioned 0 of 6 plans not marked wrong.
Of 12 impossible requests the planner refused 8, the check questioned 3, and 0 would have changed something without a question.

Valid but wrong tool choice:

* make all text 25 percent bigger (qwen3.5:9b, grammar on)
* show the battery percentage in the top bar (qwen3.5:9b, grammar on)
* turn on night light (qwen3.5:9b, grammar on)
* turn the screen off after 7 minutes when plugged in (qwen3.5:9b, grammar on)
