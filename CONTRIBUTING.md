# Working on Reflex (team guide)

## Setup

```bash
python -m venv .venv
```

Activate it (`.venv\Scripts\activate` on Windows, `source .venv/bin/activate` on Ubuntu), then:

```bash
pip install -e ".[dev]"
```

## Before every push

```bash
ruff check .
```

```bash
pytest
```

```bash
reflex demo
```

```bash
python -m bench.run
```

CI runs the same commands, plus `python -m bench.run --suite safety`, on Windows and Ubuntu. A red CI run means the change is not ready.

## Branches and reviews (proposal §7.3: "code review of each other's pull requests")

* `main` always works. Do your work on a branch named after the change, e.g. `sadman/r2-uia` or `naeem/linux-volume`.
* Open a pull request and ask the other person to review. Merge only when CI is green.
* Keep pull requests small: one tool, one adapter method or one feature.

## Code style

* Every module starts with a docstring that says what it is for and which proposal section it implements.
* Comment the *why*, not the obvious. Write comments so the other person can follow the code without asking.
* New tools need `verify()` (read the state back) and, if the change is reversible, `undo()`. Add sample arguments in `tests/test_tools.py`. See `docs/ARCHITECTURE.md` §3.
* OS-specific code goes only in `reflex/adapters/`. The core stays OS-neutral.
* Never commit API keys, `.reflex/` folders or databases. `.gitignore` already covers them.

## Who owns what

| Area | Lead | Reviewer |
|---|---|---|
| `core/`, `llm/`, `learning/`, `safety/`, `memory/`, `adapters/`, `perception/`, `ml/`, `cli/`, `gui.py`, `baselines/`, `bench/` | Sadman | Naeem |
| Safety-suite cases, benchmark tasks and checkers, hands-on testing, demonstration | Naeem | Sadman |
| `tools/`, `tests/`, docs | Sadman | Naeem |
