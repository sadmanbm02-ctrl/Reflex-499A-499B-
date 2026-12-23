Plan-only test of 14 requests (the tools asked for, and no other step that changes something). 2026-12-24.

| Model | Grammar | Valid plans | Correct (extra requests) | Median ms per plan | Median tokens written |
|---|---|---|---|---|---|
| qwen3:8b | on | 14/14 | 12/14 | 890 | 52 |

Check before changing anything (qwen3:8b, grammar on): it questioned 1 of 12 plans not marked wrong.

Valid but wrong tool choice:

* How much free disk space is there? (qwen3:8b, grammar on)
* Zip the Pictures folder (qwen3:8b, grammar on)
