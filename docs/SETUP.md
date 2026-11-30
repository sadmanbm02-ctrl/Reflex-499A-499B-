# Setup guide

This guide takes a fresh Windows 11 or Ubuntu 24.04 machine to a working Reflex install. It is the setup guide promised for the CSE499A report (proposal Table 9, 17 December).

## 1. Requirements

| | Windows 11 | Ubuntu 24.04 (GNOME) |
|---|---|---|
| Python | 3.11 or newer from python.org (tick "Add python.exe to PATH") | `sudo apt install python3 python3-venv python3-pip` (3.12 ships with 24.04) |
| Git | git-scm.com | `sudo apt install git` |
| Extras for real settings | none (installed with pip below) | `wpctl` (PipeWire) and `gsettings` are on a default GNOME install; `brightnessctl` and `wl-clipboard` are optional (`sudo apt install brightnessctl wl-clipboard`) |

## 2. Install

```bash
git clone https://github.com/sadmanbm02-ctrl/Reflex-499A-499B-.git
```

```bash
cd Reflex-499A-499B-
```

```bash
python -m venv .venv
```

Activate the environment. On Windows PowerShell run `.venv\Scripts\Activate.ps1` (if PowerShell refuses, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once). On Ubuntu run `source .venv/bin/activate`. Then install Reflex with the tools for development:

```bash
pip install -e ".[dev]"
```

Add the extra for your operating system so that real settings work:

```bash
pip install -e ".[windows]"
```

```bash
pip install -e ".[linux]"
```

## 3. Check the install

```bash
reflex doctor
```

`doctor` prints the adapter in use, the home folder, the database location, the planner, what this machine can do (volume, brightness, Wi-Fi and so on) and which optional packages are present.

```bash
reflex demo
```

The demo runs in a throwaway sandbox and must end with `14/14 checks passed`.

```bash
pytest
```

All tests must pass. `tests/test_real_adapter.py` runs file and information tools through your real OS adapter, but only inside a temporary folder.

## 4. Choose a planner

Reflex works with no API key: the default `provider = "offline"` in `reflex.toml` is a rule-based planner that understands the everyday requests in the proposal. For open-ended requests, use a model.

**Google Gemini (free tier, no payment card).** A Google AI Pro subscription is for the Gemini app and is not needed; the API key is separate and free.

1. Open Google AI Studio (aistudio.google.com) with your Google account and create an API key. Do not add billing to the project, or the free limits no longer apply.
2. Set the key in the terminal you use (never in a file inside the repository). PowerShell: `$env:GEMINI_API_KEY = "..."`. Ubuntu: `export GEMINI_API_KEY=...`.
3. Check the key and pick a model. The list shows the models your key can use for text; the default `gemini-3.1-flash-lite` is a good choice for the single R1 call. If it is missing, choose another "flash-lite" model and put its name in `gemini_model` in `reflex.toml`.

```bash
reflex --provider gemini models
```

4. Try it, then set `provider = "gemini"` in `reflex.toml` to make it the default.

```bash
reflex --provider gemini --sandbox run "Set the volume to 30% and turn on dark mode"
```

Reflex uses Google's native Gemini API with the `x-goog-api-key` header, which works with the newer AI Studio keys (they start with `AQ.`). The free tier limits requests per minute and per day, and the limits change; AI Studio shows the current numbers for your project. Reflex waits and retries when it is told to slow down (HTTP 429), and reports that waiting separately from model time. Google's terms allow free-tier prompts to be used to improve its products, so use the sandbox or test files, not personal documents, with a free key.

**Claude (paid).**

```bash
pip install -e ".[llm]"
```

Set the key in the terminal you use (never in a file inside the repository). PowerShell: `$env:ANTHROPIC_API_KEY = "..."`. Ubuntu: `export ANTHROPIC_API_KEY=...`. Then set `provider = "anthropic"` in `reflex.toml`, or pass `--provider anthropic` to a single command. The default model for rung R1 is `claude-haiku-5-5` at low effort with thinking turned off, because R1 is meant to be one fast call.

To store the key in the OS keyring instead of the environment:

```bash
pip install keyring
```

```bash
python -c "import keyring, getpass; keyring.set_password('reflex', 'ANTHROPIC_API_KEY', getpass.getpass())"
```

**A local model with Ollama.** Install Ollama, pull a model (for example `ollama pull qwen2.5:7b`), and set in `reflex.toml`:

```toml
[llm]
provider = "openai_compat"
base_url = "http://localhost:11434/v1"
model = "qwen2.5:7b"
```

Spending on hosted models stops at `cap_bdt = 4000` (proposal Section 9). Gemini free-tier calls are counted at $0.

## 5. First real requests

Use a test account or a folder of copies the first time. Confirm-tier steps always ask before they run, and `reflex undo` reverses the last task.

```bash
reflex run "What is using my RAM?"
```

```bash
reflex run "Set the volume to 30% and turn on dark mode"
```

```bash
reflex shell
```

## 6. Troubleshooting

| Symptom | Fix |
|---|---|
| `reflex: command not found` | The virtual environment is not active. Activate it, or use `python -m reflex`. |
| Volume fails on Windows | `pip install -e ".[windows]"` (pycaw). |
| Volume fails on Ubuntu | Check `wpctl status`; on PulseAudio systems Reflex falls back to `pactl`. |
| Brightness fails | Laptops only. On Ubuntu install `brightnessctl`; on Windows the display must support WMI brightness. |
| "The offline planner does not understand ..." | Expected for open-ended requests. Configure a model provider (section 4). |
| `Blocked (...)` | The request is in a category Reflex never performs (formatting drives, permanent deletion, system files, security software, passwords, payments, sending messages). Do it by hand if you really mean it. |
