# Does a rung R2 call slow down the next plan? (22 December 2026)

Qwen3 8B, warm, sandbox, 9 repeats over three two-step requests. The R2 (`ui.md`) call uses a
different system prompt, so Ollama cannot reuse the cached planner prompt right after it.

| Call | Median ms | Min | Max |
|---|---|---|---|
| Plan after another plan | 873 | 822 | 1000 |
| R2 call on the simulated editor (3 controls) | 571 | 540 | 639 |
| Plan after an R2 call | 952 | 890 | 1036 |

About 80 ms slower (9%). Small enough to leave as it is. Real windows list more controls, so
their R2 call takes longer than the 571 ms here.
