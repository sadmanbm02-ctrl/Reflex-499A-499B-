# Does a rung R2 call slow down the next plan? (22 December 2026)

Qwen3 8B, warm, 9 repeats over three two-step requests. The R2 (`ui.md`) call read a real Word
window with 112 controls (about 1500 prompt tokens). Medians from Ollama's own timings.

| Call | Total ms | Reading the prompt ms | Writing the reply ms |
|---|---|---|---|
| Plan after another plan | 873 | 52 | 780 |
| R2 call | 594 | 16 | 428 |
| Plan after an R2 call | 955 | 50 | 797 |

The next plan is about 80 ms slower (9%). The planner prompt is not read again (50 ms either way),
so Ollama keeps both prompts cached; the timings it reports do not explain most of the 80 ms.
Small enough to leave as it is. The R2 call repeats one window here, so its 16 ms is a cache hit;
a window it has not seen takes longer to read.
