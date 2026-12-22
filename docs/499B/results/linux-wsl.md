# Linux check (CSE499B)

22 December 2026, Ubuntu 24.04 under WSL 2, Python 3.12.3, branch `499B`.

* `pytest`: exit 0. Skipped: the window test (no `python3-tk` installed yet), tests that
  need a real desktop, and Windows-only tests.
* `reflex demo`: 14/14. `reflex live-check --no-settings`: 5/5.
* Qwen3 8B: "Fetch the wine dataset, split it 80/10/10 and train a random forest on it"
  finished in one model call (8.7 s with a cold model).

Not yet checked: the window on Linux, and Ubuntu 26.04.
