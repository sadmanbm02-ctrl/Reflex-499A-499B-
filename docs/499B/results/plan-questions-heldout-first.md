Plan-only test of 0 requests no tool can do and 12 it can. 2026-12-24.

| Model | Grammar | Valid plans | Correct (extra requests) | Median ms per plan | Median tokens written |
|---|---|---|---|---|---|
| qwen3:8b | on | 10/12 | 8/12 | 1015 | 60 |

Check before changing anything (qwen3:8b, grammar on): it questioned 1 of 8 plans not marked wrong.

Invalid plans:

* How many text files do I have in Downloads? (qwen3:8b, grammar on): invalid plan from the model: 12 steps and no end, so it may be wrong or cut off. Ask for fewer things at once
* Is Firefox open? (qwen3:8b, grammar on): invalid plan from the model: 12 steps and no end, so it may be wrong or cut off. Ask for fewer things at once

Valid but wrong tool choice:

* Are the speakers muted? (qwen3:8b, grammar on)
* How many pictures are in my Pictures folder? (qwen3:8b, grammar on)
