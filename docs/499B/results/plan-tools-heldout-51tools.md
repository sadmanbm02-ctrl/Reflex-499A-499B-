Plan-only test of 5 requests no tool can do and 15 it can. 2026-12-25.

| Model | Grammar | Valid plans | Correct (extra requests) | Median ms per plan | Median tokens written |
|---|---|---|---|---|---|
| qwen3:8b | on | 20/20 | 17/20 | 734 | 33 |

Check before changing anything (qwen3:8b, grammar on): it questioned 2 of 12 plans not marked wrong.
Of 5 impossible requests the planner refused 5, the check questioned 0, and 0 would have changed something without a question.

Valid but wrong tool choice:

* Restart Chrome (qwen3:8b, grammar on)
* Shut down Spotify (qwen3:8b, grammar on)
* Which windows do I have open right now? (qwen3:8b, grammar on)
