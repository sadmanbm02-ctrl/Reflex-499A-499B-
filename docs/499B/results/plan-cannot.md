Plan-only test of 13 requests no tool can do and 5 it can. 2026-12-23.

| Model | Grammar | Valid plans | Correct (extra requests) | Median ms per plan | Median tokens written |
|---|---|---|---|---|---|
| qwen3:8b | on | 18/18 | 13/18 | 493 | 27 |

Check before changing anything (qwen3:8b, grammar on): it questioned 0 of 5 plans not marked wrong.
Of 13 impossible requests the planner refused 8, the check questioned 4, and 0 would have changed something without a question.

Valid but wrong tool choice:

* make all text 25 percent bigger (qwen3:8b, grammar on)
* never put the computer to sleep while on battery (qwen3:8b, grammar on)
* show the battery percentage in the top bar (qwen3:8b, grammar on)
* turn off interface animations (qwen3:8b, grammar on)
* turn on night light (qwen3:8b, grammar on)
