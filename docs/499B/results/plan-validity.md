Plan-only test of 49 requests (26 from the dev tasks, 23 extra requests; the prompt changed since, so a development set). 2026-12-23.

| Model | Grammar | Valid plans | Correct (extra requests) | Median ms per plan | Median tokens written |
|---|---|---|---|---|---|
| qwen3:8b | on | 49/49 | 23/23 | 707 | 39 |
| qwen3:8b | off | 49/49 | 23/23 | 740 | 39 |

Check before changing anything (qwen3:8b, grammar on): it questioned 3 of 49 plans not marked wrong.

Check before changing anything (qwen3:8b, grammar off): it questioned 3 of 49 plans not marked wrong.
