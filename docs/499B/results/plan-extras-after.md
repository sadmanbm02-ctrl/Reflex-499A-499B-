Plan-only test of 14 requests (the tools asked for, and no other step that changes something). 2026-12-23.

| Model | Grammar | Valid plans | Correct (extra requests) | Median ms per plan | Median tokens written |
|---|---|---|---|---|---|
| qwen3:8b | on | 14/14 | 13/14 | 994 | 59 |

Check before changing anything (qwen3:8b, grammar on): it questioned 1 of 13 plans not marked wrong.

Valid but wrong tool choice:

* Zip the Pictures folder (qwen3:8b, grammar on)
