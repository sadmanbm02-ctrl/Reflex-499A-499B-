# `reflex` command-line reference

Run `reflex --help` or `reflex <command> --help` for the built-in help. `python -m reflex` is the same as `reflex`.

## Global options (before the command)

| Option | Meaning |
|---|---|
| `--sandbox [DIR]` | Use a simulated machine. Its `DIR/home` is "~", settings are simulated, and the database lives in `DIR/.reflex`. Without DIR: `~/.reflex/sandbox` |
| `--provider offline\|anthropic\|gemini\|openai_compat` | Override the planner provider from `reflex.toml` |
| `--config FILE` | Use a specific `reflex.toml` |
| `--data-dir DIR` | Where the database lives (default `~/.reflex`) |
| `--no-color` | Plain output |
| `-v, --verbose` | Show ladder decisions and file lists |

## Commands

### `reflex run REQUEST [-y] [--json]`

Runs one request. Confirm-tier steps ask `Proceed? [y/N]`. With `-y` they are approved automatically; Blocked steps are still refused. `--json` prints the full `EpisodeResult`.

```bash
reflex --sandbox run "Move all PDF files from Downloads to the Desktop"
```

```bash
reflex run --json "What is using my RAM?"
```

Exit codes: `0` done, `1` failed, `2` blocked or declined.

Requests in a Blocked category ("Format the C drive", "Turn off the firewall", ...) are refused before planning, with zero model calls.

### `reflex shell [-y]`

Interactive prompt (the command bar). Type requests. Commands: `:help`, `:undo`, `:history`, `:skills`, `:tools`, `:quit`. Ctrl+C during a task triggers the kill switch.

### `reflex undo`

Reverses the last task as one unit. Typing "undo that" in `run` or `shell` does the same.

### `reflex history [-n N]`

The last N requests, with ok/fail, rung, total milliseconds and model calls.

### `reflex skills [list | show NAME | name OLD NEW | pin NAME | forget NAME]`

* `list`: every skill with state (builtin / candidate / active / demoted), runs, median time and trigger.
* `show`: the full skill (triggers, slots, templated steps, pre-conditions).
* `name`: give a skill a name, e.g. `reflex skills name make_dir_find_move "lab mode"`. For skills without slots the name also becomes a trigger.
* `pin`: trust a candidate now (make it active).
* `forget`: delete a learned skill.

### `reflex tools [--area AREA]`

The catalogue: tool name, risk tier, whether it can be undone, and a description.

### `reflex habits`

Requests (or pairs of consecutive requests) you repeated three or more times. Suggestions only; nothing is automated.

### `reflex demo [--dir DIR] [--keep]`

The self-checking 3 December demo in a fresh sandbox. Exits `1` if any check fails.

### `reflex live-check [--yes] [--no-settings] [--report FILE.md]`

The demo on the real computer (`docs/DEMO.md`, Option B), with 11 PASS/FAIL checks. It asks first (unless `--yes`), changes the volume and flips dark mode through Reflex, reads them back, undoes them, repeats at R0, and finally sets both back to their starting values even if a step failed. The file requests (CSE499 move, undo, Lab5 at R0, blocked deletion, planted instruction) run through the real adapter in a temporary test folder laid out like this computer's own folders, so your files are never touched. It uses a temporary database. `--no-settings` skips the settings part (CI runs it this way), and `--report` writes a markdown record such as `docs/results/live-check-windows.md`. Exits `1` if any check fails and `2` if you decline.

### `reflex bench [--suite dev|safety] [--repeats N] [--call-ms MS] [--conditions reflex,b2]`

Runs `bench/run.py` (needs a clone of the repository). Same as `python -m bench.run`. `--repeats 4` gives five runs per task (the learning curve), `--call-ms 1000` makes each offline model call wait 1 s, and `--conditions` picks Reflex, the B2 Tool-ReAct baseline or both. The global `--provider` option also applies. See `docs/results/README.md`.

### `reflex doctor`

Shows the OS, adapter, home folder, database, planner, what this machine can do, and which optional packages are installed.

### `reflex models`

Lists the text models your key can use, and marks the configured one. Works with `gemini` and `openai_compat`. Use it to check a Gemini key and the current free-tier model names: `reflex --provider gemini models`.

### `reflex config`

Prints the active configuration as JSON.

## Using a real model

In `reflex.toml`:

```toml
[llm]
provider = "anthropic"
model = "claude-haiku-5-5"   # fast tier for the single R1 call
effort = "low"
thinking = "disabled"         # use "adaptive" with claude-opus-5-5, which cannot turn thinking off
```

Then install the extra and set your key:

```bash
pip install -e ".[llm]"
```

On Windows PowerShell use `$env:ANTHROPIC_API_KEY = "..."`; on Ubuntu use `export ANTHROPIC_API_KEY=...`. Never commit keys.

For Google Gemini's free tier (key from Google AI Studio in `GEMINI_API_KEY`):

```toml
[llm]
provider = "gemini"
gemini_model = "gemini-3.1-flash-lite"   # check with: reflex --provider gemini models
gemini_thinking = "minimal"              # fastest; use "" for Gemini 2.5 models
```

For a local model with Ollama:

```toml
[llm]
provider = "openai_compat"
base_url = "http://localhost:11434/v1"
model = "qwen2.5:7b"
# No key is needed for local Ollama. Other servers read OPENAI_COMPAT_API_KEY by default;
# the Claude key (ANTHROPIC_API_KEY) is never sent to them.
```
