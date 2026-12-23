Plan-only test of 5 requests no tool can do and 15 it can. 2026-12-24.

| Model | Grammar | Valid plans | Correct (extra requests) | Median ms per plan | Median tokens written |
|---|---|---|---|---|---|
| qwen3:8b | on | 18/20 | 14/20 | 786 | 42 |

Check before changing anything (qwen3:8b, grammar on): it questioned 1 of 12 plans not marked wrong.
Of 5 impossible requests the planner refused 2, the check questioned 1, and 1 would have changed something without a question: Switch the Wi-Fi off in 10 minutes.

Invalid plans:

* Never let the PC go to sleep (qwen3:8b, grammar on): invalid plan from the model: only one of sleep, restart and shut down can be in a plan
* Wake me up at 6:30 (qwen3:8b, grammar on): invalid plan from the model: step s1: invalid arguments for notify.timer: : Value error, give either minutes or at

Valid but wrong tool choice:

* Restart Chrome (qwen3:8b, grammar on)
* Shut down Spotify (qwen3:8b, grammar on)
* Switch the Wi-Fi off in 10 minutes (qwen3:8b, grammar on)
* Turn off the screen (qwen3:8b, grammar on)
