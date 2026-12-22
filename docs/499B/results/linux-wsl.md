# Linux check (CSE499B)

22 December 2026, Ubuntu 24.04 under WSL 2, Python 3.12.3, branch `499B`.

* `pytest`: exit 0. Skipped: tests that need a real desktop, and Windows-only tests. The
  window test (`tests/test_gui.py`) passes under `xvfb-run` and on the WSL display after
  installing `python3-tk`.
* `reflex demo`: 14/14. `reflex live-check --no-settings`: 5/5.
* Qwen3 8B: "Fetch the wine dataset, split it 80/10/10 and train a random forest on it"
  finished in one model call (8.7 s with a cold model).

Not yet checked: the window on a real Ubuntu desktop, and Ubuntu 26.04.
