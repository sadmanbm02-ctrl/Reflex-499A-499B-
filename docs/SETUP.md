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
git clone -b 499B https://github.com/sadmanbm02-ctrl/Reflex-499A-499B-.git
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

For the dataset and model tools add `pip install -e ".[ml]"`. To click and type on web pages add `pip install -e ".[web]"` and `playwright install chromium` (on Ubuntu `playwright install --with-deps chromium`). To click things that only the screen shows, add `pip install -e ".[vision]"` and `ollama pull lfm3-vl:2b` (see `docs/CLI.md`). On Ubuntu this compiles a small package, so first run `sudo apt install gcc python3-dev linux-libc-dev`. To read receipts and other papers into a table add `pip install -e ".[papers]"` (about 11 MB) and `ollama pull qwen3.5:9b`. For the window add `pip install -e ".[gui]"` (about 80 MB). For voice add `pip install -e ".[voice]"`, on Ubuntu also `sudo apt install libportaudio2`, and download the speech model once with `reflex listen --setup` (488 MB). The plain window without extra packages needs `sudo apt install python3-tk` on Ubuntu. To click inside apps on Ubuntu, install `sudo apt install python3-gi gir1.2-atspi-2.0 at-spi2-core` and create the environment with `python3 -m venv --system-site-packages .venv`.

After an update of this folder (`git pull`) run `pip install -e .` once more, so that the `reflex` command fits the new version.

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

All tests must pass. `tests/test_real_adapter.py` runs file and information tools through your real OS adapter, but only inside a temporary folder. The tools that need a desktop (settings, clipboard, notification, web, apps) are skipped unless you ask for them; they change settings and put them back, and open Calculator and two browser tabs:

```powershell
$env:REFLEX_REAL_DESKTOP = "1"; .venv\Scripts\python -m pytest tests/test_real_adapter.py -rs -v
```

```bash
REFLEX_REAL_DESKTOP=1 python -m pytest tests/test_real_adapter.py -rs -v
```

Add `REFLEX_REAL_LOCK=1` to include screen lock (you must unlock it afterwards). A control the computer does not have is reported as skipped, with the reason. Wi-Fi is switched like in the Wi-Fi menu, so it needs no administrator rights (if Windows refuses, Reflex names the page where it can be allowed). After a run from an administrator prompt, a normal `pytest` may fail with "Access is denied" on `%TEMP%\pytest-of-<you>`: rename that folder.

```bash
reflex live-check
```

The demo on the real computer (`docs/DEMO.md`, Option B). It asks first, changes the volume and dark mode for a few seconds, reads them back, undoes them and restores the starting values; the file requests run through the real adapter in a temporary test folder laid out like your own folders (for example a Desktop inside OneDrive). `--no-settings` checks only the file part, and `--report FILE.md` saves the results.

## 4. Choose a planner

Reflex plans with an open-weight model that runs on your own computer: **Qwen3 through Ollama**. There is no cloud, no API key and no cost, and your requests never leave the machine. The shipped `provider = "auto"` uses the local model when Ollama is running and falls back to the built-in rule-based planner when it is not, so a fresh clone (and CI) still works.

**Windows 11.**

1. Install Ollama (about 1 GB, free):

```powershell
winget install --id Ollama.Ollama -e
```

2. Download the model (Qwen3.5 9B, 6.6 GB). It plans and it reads receipts and scans, so no second model has to be loaded in between:

```powershell
ollama pull qwen3.5:9b
```

It takes 7.4 GB of graphics memory with the settings of Reflex (measured on a card with 12 GB). On a card with 8 GB that is tight or too much, because the screen needs some of it as well: take `qwen3:4b` there (a download of 2.5 GB, 5.2 GB while it works, and more mistakes). Nothing has to be set: if `qwen3.5:9b` is not there, Reflex uses the one that is. `qwen3:8b`, the default of version 1.0.1, still works, but it takes as much memory (7.7 GB) and can not read pictures. `qwen3:4b` can not either, so photos of receipts need `qwen3.5:9b` or the small `lfm3-vl:2b`.

3. Check that Reflex sees it:

```powershell
reflex doctor
```

The "Local model" line must show a tick. `reflex models` lists the downloaded models. To make sure the model runs on the GPU, run `ollama ps` while a request is running: the PROCESSOR column should say `100% GPU`.

**Optional, for `reflex forge` (writing new tools, 7.9 GB).** `ollama pull nemotron-3.5-bolt:e4b`. Without it the planner's model writes the tools, and in our tests it did much worse (`docs/499B/results/forge-drafting.md`). The setting is `forge_model` in `reflex.toml`.

**Optional, for speed.** Reflex asks the model twice for a new request: once for the plan and once to check it. Two settings of the model server keep both instructions loaded. With `qwen3:8b` a request was then about 0.13 s faster on our Windows laptop and 0.3 s faster on Ubuntu, for 1.2 GB more graphics memory. On Windows run these two lines, then quit Ollama in the taskbar and start it again:

```powershell
setx OLLAMA_NUM_PARALLEL 2
setx LLAMA_ARG_CACHE_IDLE_SLOTS 0
```

On Ubuntu run `sudo systemctl edit ollama`, add the lines `[Service]` and `Environment="OLLAMA_NUM_PARALLEL=2" "LLAMA_ARG_CACHE_IDLE_SLOTS=0"`, then `sudo systemctl restart ollama`.

**Optional, for faster plans.** The model server can guess the next words from the text it has already seen and let the model check the guess. A plan is mostly names of tools and files that stand in that text, so many guesses are right. Median planning time on our Windows laptop (Ollama 0.40.26), for the 111 of 120 practice requests that reach the model:

| Model | Without | With |
|---|---|---|
| `qwen3:8b` | 880 ms | 380 ms |
| `qwen3.5:9b` | 630 ms | 510 ms |

It is not quite free: 3 to 5 of the 120 results came out differently. We read them and found them as good as the others, and each model passed and failed the same 42 practice tasks with and without it. The scores in `docs/499B` were measured without it. Run this line, then quit Ollama in the taskbar and start it again:

```powershell
setx LLAMA_ARG_SPEC_TYPE ngram-cache
```

It works for every program that uses this Ollama. To take it back, run the next line and start Ollama again:

```powershell
[Environment]::SetEnvironmentVariable("LLAMA_ARG_SPEC_TYPE", $null, "User")
```

On Ubuntu add `"LLAMA_ARG_SPEC_TYPE=ngram-cache"` to the `Environment=` line above (not measured there).

**Ubuntu 24.04.** `curl -fsSL https://ollama.com/install.sh | sh`, then `ollama pull qwen3.5:9b`. Without a GPU the model runs on the CPU, which works but is several times slower; choose `qwen3:4b` there.

**Linux benchmarks on a Windows laptop (WSL2).** WSL2 can use the NVIDIA GPU, which VirtualBox cannot. In PowerShell run `wsl --install --no-distribution`, restart, then `wsl --install -d Ubuntu-24.04` (if the download hangs, add `--web-download`). Inside Ubuntu install `git`, `python3-venv` and Ollama, clone the repository and run `bash scripts/linux_benchmark.sh`.

Try it, forcing the local model:

```bash
reflex --provider ollama --sandbox run "Set the volume to 30% and make a folder called Notes on the Desktop"
```

What Reflex adds on top of the model (all our own code, `reflex/llm/grammar.py`):

* **Schema-constrained decoding.** Reflex compiles its own tool catalogue into a JSON Schema and gives it to Ollama as the output grammar, so the model can only produce plans that name real tools with real arguments. `ollama_constrain = false` in `reflex.toml` switches it off, which is how the benchmark measures what it adds.
* **Warm start.** The model is loaded into GPU memory and the long system prompt is pre-read in the background when `reflex run` or `reflex shell` starts, so the first plan does not pay for loading.
* **Repeatability.** Temperature 0 and a fixed seed: the same request gives the same plan.

Settings are in the `[llm]` section of `reflex.toml` (`ollama_model`, `ollama_num_ctx`, `ollama_keep_alive`, ...). Another local OpenAI-compatible server (llama.cpp, LM Studio, vLLM) works with `provider = "openai_compat"` and `base_url`. Claude is still available as an optional hosted comparison (`pip install -e ".[llm]"`, key in `ANTHROPIC_API_KEY`, `provider = "anthropic"`), but no result in this repository uses it. Spending on a hosted provider stops at `cap_bdt = 4000` (proposal Section 9); local calls cost nothing.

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
| "A folder on the Desktop" does not appear on the Desktop | Run `reflex doctor`. It lists standard folders that the OS keeps elsewhere, such as `~/OneDrive/Desktop` when OneDrive backup is on; Reflex uses those locations. |
| Volume: "CoInitialize has not been called" | Fixed in this version (each worker thread now initialises COM). Update the repository and reinstall. |

## 7. Ubuntu in a virtual machine

The team has no laptop that runs Ubuntu natively, so the Ubuntu adapter is checked in two ways: on every push in CI (`ubuntu-latest`), and in an Ubuntu 24.04 desktop virtual machine on a Windows laptop. A virtual machine gives a real GNOME session, so dark mode (`gsettings`), volume (PipeWire, `wpctl`) and the XDG folders behave as on a real installation.

1. Install VirtualBox (free) on Windows, for example with `winget install Oracle.VirtualBox`, and download the Ubuntu 24.04 LTS desktop image from ubuntu.com.
2. Create a virtual machine with about 8 GB of memory, 4 processors and a 40 GB disk. Keep audio enabled. Optionally add a shared folder named `reflex-results` that points to the repository's `docs/results` folder on Windows (automount on), so the results appear there directly.
3. Install Ubuntu with the default options and log in to the desktop.
4. Open a terminal in the Ubuntu desktop and run:

```bash
wget -qO- https://raw.githubusercontent.com/sadmanbm02-ctrl/Reflex-499A-499B-/main/scripts/ubuntu_live_check.sh | bash
```

The script installs the system packages it needs, clones the repository, installs Reflex, and runs `reflex doctor`, `pytest`, `reflex demo` and `reflex live-check`. It writes `docs/results/live-check-ubuntu.md` and a log to `~/reflex-ubuntu-check.log`, and copies both to the shared folder if there is one. Otherwise, copy the report out by hand or paste the terminal output to a teammate.

To test the local model in the VM as well (Ollama and the small `qwen3:4b`, about 4 GB of downloads; the VM has no GPU, so it runs on the CPU and is slow), set a variable before `bash`:

```bash
wget -qO- https://raw.githubusercontent.com/sadmanbm02-ctrl/Reflex-499A-499B-/main/scripts/ubuntu_live_check.sh | REFLEX_WITH_MODEL=1 bash
```

It then also runs `reflex --provider ollama demo` and the benchmark's Reflex condition with the real model, and copies `pilot-local-ubuntu-cpu-qwen3-4b.*` to the shared folder.
