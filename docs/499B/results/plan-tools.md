Plan-only test of 3 requests no tool can do and 18 it can. 2026-12-24.

| Model | Grammar | Valid plans | Correct (extra requests) | Median ms per plan | Median tokens written |
|---|---|---|---|---|---|
| qwen3:8b | on | 21/21 | 19/21 | 618 | 31 |

Check before changing anything (qwen3:8b, grammar on): it questioned 1 of 17 plans not marked wrong.
Of 3 impossible requests the planner refused 2, the check questioned 1, and 0 would have changed something without a question.

Valid but wrong tool choice:

* Make the computer sleep after 30 minutes (qwen3:8b, grammar on)
* Zip the Documents folder and then shut down the PC (qwen3:8b, grammar on)
