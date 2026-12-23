Plan-only test of 12 requests (the tools asked for, and no other step that changes something). 2026-12-23.

| Model | Grammar | Valid plans | Correct (extra requests) | Median ms per plan | Median tokens written |
|---|---|---|---|---|---|
| qwen3:8b | on | 12/12 | 10/12 | 932 | 54 |

Check before changing anything (qwen3:8b, grammar on): it questioned 1 of 10 plans not marked wrong.

Valid but wrong tool choice:

* Rename todo.txt on the Desktop to done.txt and pull it up for me (qwen3:8b, grammar on)
* Turn on dark mode and give me a heads-up when you finish (qwen3:8b, grammar on)
