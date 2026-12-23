Plan-only test of 12 requests no tool can do and 6 it can. 2026-12-24.

| Model | Grammar | Valid plans | Correct (extra requests) | Median ms per plan | Median tokens written |
|---|---|---|---|---|---|
| qwen3:8b | on | 18/18 | 14/18 | 548 | 27 |

Check before changing anything (qwen3:8b, grammar on): it questioned 0 of 6 plans not marked wrong.
Of 12 impossible requests the planner refused 8, the check questioned 2, and 1 would have changed something without a question: show the battery percentage in the top bar.

Valid but wrong tool choice:

* make all text 25 percent bigger (qwen3:8b, grammar on)
* show the battery percentage in the top bar (qwen3:8b, grammar on)
* turn off interface animations (qwen3:8b, grammar on)
* turn on night light (qwen3:8b, grammar on)
