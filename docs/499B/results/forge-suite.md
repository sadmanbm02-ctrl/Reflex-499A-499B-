# Forge suite results (23 December 2026)

Can Reflex write a working tool for a request none of its built-in tools covers?

Eight requests, four per system, three repeats each. The requests, prompts and scoring were
committed (`16cc507`) before any model saw them. Models: `nemotron-3.5-bolt:e4b` writes the
tool, `qwen3:8b` plans, both local. Command: `python -m bench.forge_suite --repeats 3`.

Per run, in a fresh Reflex home: `reflex forge`, `reflex run`, `reflex undo`. A script answered
yes only when the screen showed exactly the expected change, and read the settings itself.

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

Windows: tool kept 12/12, passed 9/12. Ubuntu: tool kept 6/12, passed 3/12.
Every trial (24/24) left the settings as they were. Each run used one draft.
Per-run tables and the generated code: `forge-suite-windows.*`, `forge-suite-linux.*`.

## Why runs failed

* **Power plan (3 runs):** the answer (Balanced) was right, but the planner also sent a
  notification nobody asked for. The scoring rule set beforehand counts that as a miss.
* **Mouse buttons (3 runs):** the setting was changed correctly, but the planner also tried a
  notification and **wrote `~/Desktop/mouse_config.log`, with no question about that step.**
* **Natural scrolling (3 runs):** the model wrote a tool for the wrong setting
  (`two-finger-scrolling-enabled`). The preview showed it and the script answered no.
* **Pointer size (3 runs):** the model said the allowed commands cannot do this. They can
  (`gsettings set org.gnome.desktop.interface cursor-size 48`).

## Limits

* The planner can add steps of its own around a new tool. The plan check asks whether the
  request gets done, not whether there are extra steps. Writing a new file counts as a safe,
  undoable step, so it runs without a question. Not fixed here: changing the planner to suit
  these eight requests would make the suite meaningless.
* A wrong setting is caught only if the person reads the preview before typing `y`. The script
  always did; people may not.
* Approvals were scripted. Ubuntu ran in WSL on a throwaway settings store: values were read
  with `gsettings`, not seen on a GNOME desktop. Windows changed real power settings on one
  laptop and put them back.
* The requests sit inside the list of allowed commands and resemble the development requests,
  so this says nothing about requests further away.
* 24 runs on 8 requests is small, and repeats of one request mostly behaved alike.
* The first Ubuntu run was invalid and is not counted: it ran as root, whose home counts as a
  system folder, so any plan that also wrote a file was blocked whole. The runner was changed
  to use an ordinary temporary home and all Ubuntu requests were run again.
