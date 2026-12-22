# Which local vision model can find a control on screen (22 December 2026)

Script: `python -m bench.vision_grounding [model]`. Five windows the script opens itself (Calculator, Character
Map, Paint, File Explorer on a made-up folder, Reflex's window), native resolution up to
2558x1526, UI Automation rectangles as ground truth. 50 controls that are there, 30 names taken
from the other windows ("absent"). Screenshots stay in memory. One run, one laptop (RTX 5070 Ti
12 GB). The windows open at default size, so numbers move a little between runs.

| Model (Ollama) | Right place, of 50 | Gave a place for an absent one, of 30 | Median per call |
|---|---|---|---|
| `lfm3-vl:2b` | 40 | 17 | 0.51 s |
| `lfm3-vl:2b` + second look | 39 | 5 | two calls |
| the shipped `perception/screen.locate` (rerun) | 39 | 6 | 0.84 s per control |
| `mimo-v2.6:9b` | 4 | 7 | 1.79 s |
| `nemotron-3.5-bolt:e4b` | 5 | 0 | 0.36 s |

* The other rows come from a first comparison script that also tried the rejected checks.
* "Second look": point again inside a 480x300 crop (enlarged 2x) round the first answer, accept
  only if both agree within 30x20 pixels.
* A yes/no question about a crop ("is this X?") was tried and rejected: it kept 17 of 41 right
  answers in the first run, or 17 of 40 with a larger crop.
* Fitting a separate scale per axis does not rescue `mimo` or `nemotron`.
* Some of the 5 "absent" answers may be real: names such as Close or Clear can exist in a window
  as controls the script did not list.
* `lfm3-vl:2b` (1.4 GB) stays on the GPU together with `qwen3:8b` (7.3 GB together).
* Not tested: canvas-drawn apps (see the R3 acceptance test), dark themes, other scaling.

## The whole rung, end to end (22 December)

A Tk window with three drawn buttons (`tests/canvas_app.py`), planner `qwen3:8b`, approval given at once. UI Automation sees only the title bar buttons there.

* Windows 11: "Export", "Export all", "Delete" and "press Export" clicked the right button (4 of 4). "Print", which is not there, was not found. With the models warm a click took 3.8 to 3.9 s, of which 1.2 s is the pause that shows the pointer.
* `tests/test_real_adapter.py::test_r3_clicks_a_drawn_button` passes on Windows 11 and on Xvfb in WSL Ubuntu 24.04: it clicks "Export", and does not click after a no, under another window, or for a button that is not there.
* This is one easy window. The 39 of 50 and 6 of 30 above are the better guide to other apps.
