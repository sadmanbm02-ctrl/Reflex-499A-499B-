Plan-only test of 0 requests no tool can do and 18 it can. 2026-12-24.

| Model | Grammar | Valid plans | Correct (extra requests) | Median ms per plan | Median tokens written |
|---|---|---|---|---|---|
| qwen3:8b | on | 14/18 | 14/18 | 968 | 58 |

Check before changing anything (qwen3:8b, grammar on): it questioned 0 of 14 plans not marked wrong.

Invalid plans:

* How many PDFs are in Documents? (qwen3:8b, grammar on): invalid plan from the model: 12 steps and no end, so it may be wrong or cut off. Ask for fewer things at once
* How many files are on my Desktop? (qwen3:8b, grammar on): invalid plan from the model: 12 steps and no end, so it may be wrong or cut off. Ask for fewer things at once
* Is Chrome running? (qwen3:8b, grammar on): invalid plan from the model: 12 steps and no end, so it may be wrong or cut off. Ask for fewer things at once
* Is my sound muted? (qwen3:8b, grammar on): invalid plan from the model: 12 steps and no end, so it may be wrong or cut off. Ask for fewer things at once
