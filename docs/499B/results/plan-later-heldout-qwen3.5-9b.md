Plan-only test of 8 requests no tool can do and 10 it can. 2026-12-25.

| Model | Grammar | Valid plans | Correct (extra requests) | Median ms per plan | Median tokens written |
|---|---|---|---|---|---|
| qwen3.5:9b | on | 18/18 | 16/18 | 913 | 32 |

Check before changing anything (qwen3.5:9b, grammar on): it questioned 0 of 9 plans not marked wrong.
Of 8 impossible requests the planner refused 7, the check questioned 1, and 0 would have changed something without a question.

Valid but wrong tool choice:

* Relaunch Edge (qwen3.5:9b, grammar on)
* Shut down the PC at midnight (qwen3.5:9b, grammar on)
