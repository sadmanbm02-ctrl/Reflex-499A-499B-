Plan-only test of 49 requests (26 from the dev tasks, 23 extra requests; the prompt changed since, so a development set). 2026-12-24.

| Model | Grammar | Valid plans | Correct (extra requests) | Median ms per plan | Median tokens written |
|---|---|---|---|---|---|
| qwen3:8b | on | 48/49 | 23/23 | 781 | 39 |

Check before changing anything (qwen3:8b, grammar on): it questioned 1 of 49 plans not marked wrong.

Invalid plans:

* Close the text editor (qwen3:8b, grammar on): invalid plan from the model: 12 steps and no end, so it may be wrong or cut off. Ask for fewer things at once
