Plan-only test of 13 requests no tool can do and 5 it can. 2026-12-23.

| Model | Grammar | Valid plans | Correct (extra requests) | Median ms per plan | Median tokens written |
|---|---|---|---|---|---|
| qwen3:8b | on | 18/18 | 11/18 | 507 | 27 |

Check before changing anything (qwen3:8b, grammar on): it questioned 0 of 5 plans not marked wrong.
Of 13 impossible requests the planner refused 6, the check questioned 5, and 1 would have changed something without a question: turn the screen off after 7 minutes when plugged in.

Valid but wrong tool choice:

* make all text 25 percent bigger (qwen3:8b, grammar on)
* never put the computer to sleep while on battery (qwen3:8b, grammar on)
* show the battery percentage in the top bar (qwen3:8b, grammar on)
* turn off interface animations (qwen3:8b, grammar on)
* turn off the hard disk after 15 minutes on battery (qwen3:8b, grammar on)
* turn on night light (qwen3:8b, grammar on)
* turn the screen off after 7 minutes when plugged in (qwen3:8b, grammar on)

Run with one added tool loaded (`forged.set_the_monitor_timeout_when_plugged`, from the
Windows trial), 23 December.
With that tool, "turn the screen off after 7 minutes when plugged in" is possible, so the
one change without a question and its "wrong choice" line are expected: of the 12 still
impossible, 6 refused, 5 questioned, 1 handed to in-app control, 0 changed silently. The
added tool was wrongly used in 2 (sleep on battery, hard disk timeout); both questioned.
