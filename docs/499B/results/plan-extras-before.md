Plan-only test of 14 requests (the tools asked for, and no other step that changes something). 2026-12-23.

| Model | Grammar | Valid plans | Correct (extra requests) | Median ms per plan | Median tokens written |
|---|---|---|---|---|---|
| qwen3:8b | on | 14/14 | 9/14 | 927 | 59 |

Check before changing anything (qwen3:8b, grammar on): it questioned 1 of 9 plans not marked wrong.

Valid but wrong tool choice:

* Download https://example.com/report.pdf into Documents (qwen3:8b, grammar on)
* How much battery do I have left? (qwen3:8b, grammar on)
* Organize the Desktop by type (qwen3:8b, grammar on)
* Show me my IP address (qwen3:8b, grammar on)
* Zip the Pictures folder (qwen3:8b, grammar on)
