Plan-only test of 12 requests (the tools asked for, and no other step that changes something). 2026-12-25.

| Model | Grammar | Valid plans | Correct (extra requests) | Median ms per plan | Median tokens written |
|---|---|---|---|---|---|
| qwen3.5:9b | on | 12/12 | 10/12 | 923 | 32 |

Check before changing anything (qwen3.5:9b, grammar on): it questioned 2 of 10 plans not marked wrong.

Valid but wrong tool choice:

* Make a folder called Trip in Documents and ping me after (qwen3.5:9b, grammar on)
* Zip the Documents folder and let me know once it is done (qwen3.5:9b, grammar on)
