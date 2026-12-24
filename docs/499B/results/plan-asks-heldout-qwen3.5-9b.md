Plan-only test of 5 requests no tool can do and 10 it can. 2026-12-25.

| Model | Grammar | Valid plans | Correct (extra requests) | Median ms per plan | Median tokens written |
|---|---|---|---|---|---|
| qwen3.5:9b | on | 15/15 | 11/15 | 783 | 24 |

Check before changing anything (qwen3.5:9b, grammar on): it questioned 0 of 9 plans not marked wrong.
Of 5 impossible requests the planner refused 2, the check questioned 0, and 0 would have changed something without a question.

Valid but wrong tool choice:

* Are there any Windows updates waiting? (qwen3.5:9b, grammar on)
* Is my webcam in use? (qwen3.5:9b, grammar on)
* What about a dark theme? (qwen3.5:9b, grammar on)
* When does my warranty end? (qwen3.5:9b, grammar on)
