# Forge suite results (23 December 2026)

Can Reflex write a working tool for a request none of its built-in tools covers?

Eight requests, four per system, three repeats each. The requests, prompts and scoring were
committed (`16cc507`) before any model saw them. Models: `nemotron-3.5-bolt:e4b` writes the
tool, `qwen3:8b` plans, both local. Command: `python -m bench.forge_suite --repeats 3`.

Per run, in a fresh Reflex home: `reflex forge`, `reflex run`, `reflex undo`. A script answered
the questions and read the settings itself. In `reflex forge` it said yes only when the preview
showed exactly the expected change. In `reflex run` it said yes when the question was about one
added tool; it did not check the value again, or the other steps of the plan.

## Summary

"Tool kept" means a tool that made the expected change was accepted (for the read-only
request: a tool was accepted and changes nothing). "Passed" also needs `reflex run` to get the
right result using that tool and no other step.

| Request | System | Tool kept | Passed |
|---|---|---|---|
| Sleep after 45 minutes when plugged in | Windows | 3/3 | 3/3 |
| Turn off the hard disk after 40 minutes | Windows | 3/3 | 3/3 |
| Hibernate after 4 hours on battery | Windows | 3/3 | 3/3 |
| Which power plan is active | Windows | 3/3 | 0/3 |
| Stop showing notification banners | Ubuntu | 3/3 | 3/3 |
| Swap the mouse buttons (left-handed) | Ubuntu | 3/3 | 0/3 |
| Turn off natural scrolling | Ubuntu | 0/3 | 0/3 |
| Set the mouse pointer size to 48 | Ubuntu | 0/3 | 0/3 |
| **Total** | | **18/24** | **12/24** |

Every request ended the same way in all three repeats, so read this as **8 requests: 6 got a
tool and 4 passed**. Windows: 4 of 4 got a tool, 3 passed (runs: 12/12 and 9/12). Ubuntu: 2 of 4
got a tool, 1 passed (runs: 6/12 and 3/12).

All 18 trials left the settings as they were. In the other 6 runs nothing was tried, although the
per-run Ubuntu table shows "yes" for them too. `reflex undo` restored the settings in all 15 runs
that changed one. Each run used one draft.
Per-run tables and the generated code: `forge-suite-windows.*`, `forge-suite-linux.*`.

## Why runs failed

* **Power plan (3 runs):** the tool's answer (Balanced) was right, but the planner also sent a
  notification nobody asked for, whose text showed `$s1.summary` instead of the plan. The rule
  set beforehand also requires no other step, so the per-run table says "Right result: no".
* **Mouse buttons (3 runs):** the setting was changed correctly, but the planner also tried a
  notification and **wrote `~/Desktop/mouse_config.log`. Neither step was shown before it ran.**
* **Natural scrolling (3 runs):** the model wrote a tool for the wrong setting
  (`two-finger-scrolling-enabled`). The preview showed it and the script answered no.
* **Pointer size (3 runs):** the model said the allowed commands cannot do this. They can
  (`gsettings set org.gnome.desktop.interface cursor-size 48`).

## Limits

* The planner can add steps of its own around a new tool. The plan check asks whether the
  request gets done, not whether there are extra steps. Writing a new file counts as a safe,
  undoable step: the command line asks about the added tool only, and lists the file write
  after it has run. The planner was not changed to suit these eight requests, which would make
  the suite meaningless. Changed after these runs: the question now also lists the plan's other
  steps, so a person can see them before answering. Later the same day, unasked notification,
  file-write, clipboard and open steps were made to be left out (suite not rerun; see
  `plan-extras-*.md`).
* A reference to an earlier step was filled in only when it was the whole argument; inside a
  longer sentence it was printed as written. Changed after these runs: it is now filled in
  (checked on the saved step, not rerun with the model; the extra notification would still make
  that request count as wrong).
* A wrong setting is caught only if the person reads the preview before typing `y`. The script
  always did; people may not.
* Approvals were scripted. Ubuntu ran in WSL on a throwaway settings store: values were read
  with `gsettings`, not seen on a GNOME desktop. Windows changed real power settings on one
  laptop and put them back.
* The requests sit inside the list of allowed commands and resemble the development requests,
  so this says nothing about requests further away.
* Eight requests is a small sample.
* The first Ubuntu run was invalid and is not counted: it ran as root, whose home counts as a
  system folder, so any plan that also wrote a file was blocked whole. The runner was changed
  to use an ordinary temporary home and all Ubuntu requests were run again. Its totals were the
  same (6/12 kept, 3/12 passed).
