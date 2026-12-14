#!/usr/bin/env bash
# Ubuntu 24.04 live check for Reflex (docs/DEMO.md, Option B), in one command.
#
# Run it in a terminal *inside the Ubuntu desktop session* (GNOME), on a real
# Ubuntu machine or in a virtual machine (docs/SETUP.md, section 7):
#
#   wget -qO- https://raw.githubusercontent.com/sadmanbm02-ctrl/Reflex-499A-499B-/main/scripts/ubuntu_live_check.sh | bash
#
# It installs git and Python tools with apt (asks for your password once),
# clones or updates the repository in ~/Reflex-499A-499B-, installs Reflex in a
# virtual environment, then runs reflex doctor, pytest, reflex demo,
# reflex live-check and a check of every tool on the real desktop. Settings are
# changed for a few seconds and put back; files are only touched in a temporary
# test folder. The tool check opens Calculator and two browser tabs, and locks
# the screen at the very end.
#
# Set REFLEX_WITH_MODEL=1 to also install Ollama and qwen3:4b and test the local model
# (CPU only in a VM; about 4 GB of downloads).
#
# The results go to docs/results/live-check-ubuntu.md and the full log to
# ~/reflex-ubuntu-check.log. If a VirtualBox shared folder named
# "reflex-results" is attached (docs/SETUP.md, section 7), both are also
# copied there so they appear on the Windows side.
set -uo pipefail

REPO_URL="https://github.com/sadmanbm02-ctrl/Reflex-499A-499B-.git"
REPO_DIR="${REFLEX_REPO_DIR:-$HOME/Reflex-499A-499B-}"
LOG="$HOME/reflex-ubuntu-check.log"
REPORT="docs/results/live-check-ubuntu.md"
TOOLS="docs/results/tool-check-ubuntu.txt"
status=0

exec > >(tee "$LOG") 2>&1
echo "== Reflex Ubuntu live check, $(date '+%Y-%m-%d %H:%M') =="
echo "session: ${XDG_SESSION_TYPE:-unknown} / ${XDG_CURRENT_DESKTOP:-unknown}"

echo "== 1. System packages =="
sudo apt-get update -qq
# curl, zstd: Ollama's installer; wl-clipboard, libnotify-bin: clipboard and notification tools.
sudo apt-get install -y -qq git python3-venv python3-pip curl zstd wl-clipboard libnotify-bin >/dev/null

echo "== 2. Repository =="
if [ -d "$REPO_DIR/.git" ]; then
  # A report left by an earlier run blocks the pull once the repository tracks that file.
  [ -f "$REPO_DIR/$REPORT" ] && mv "$REPO_DIR/$REPORT" "$HOME/live-check-ubuntu.previous.md"
  [ -f "$REPO_DIR/$TOOLS" ] && mv "$REPO_DIR/$TOOLS" "$HOME/tool-check-ubuntu.previous.txt"
  git -C "$REPO_DIR" checkout -q -- docs/results 2>/dev/null || true
  # Never test old code by accident: stop if the update fails.
  git -C "$REPO_DIR" pull --ff-only || { echo "== could not update the repository =="; exit 1; }
else
  git clone "$REPO_URL" "$REPO_DIR"
fi
cd "$REPO_DIR" || exit 1
git log --oneline -1

echo "== 3. Install =="
python3 -m venv .venv
.venv/bin/python -m pip install -q --upgrade pip
.venv/bin/python -m pip install -q -e ".[dev,linux]"

echo "== 4. reflex doctor =="
.venv/bin/reflex --no-color doctor || status=1

echo "== 5. pytest =="
.venv/bin/python -m pytest -q -o addopts="" || status=1

echo "== 6. reflex demo (sandbox) =="
.venv/bin/reflex --no-color demo | tail -n 3 || status=1

echo "== 7. reflex live-check (real desktop) =="
.venv/bin/reflex --no-color live-check --yes --report "$REPORT" || status=1

echo "== 8. Every tool on the real desktop =="
REFLEX_REAL_DESKTOP=1 REFLEX_REAL_LOCK=1 .venv/bin/python -m pytest tests/test_real_adapter.py \
  -v -rs --color=no -o addopts="" | tee "$TOOLS" || status=1  # the last test locks the screen
extra="$TOOLS"

# Optional: the local model on this machine (REFLEX_WITH_MODEL=1). Installs Ollama and
# the small Qwen3 4B model (about 4 GB in all), then runs the demo with the real model and
# the benchmark's Reflex condition. A VM has no GPU, so this runs on the CPU and is slow.
if [ "${REFLEX_WITH_MODEL:-0}" = "1" ]; then
  echo "== 9. Local model (Ollama + qwen3:4b, CPU) =="
  if ! command -v ollama >/dev/null 2>&1; then
    curl -fsSL https://ollama.com/install.sh | sh || status=1
  fi
  # A freshly installed service needs a few seconds before it answers.
  for _ in $(seq 1 30); do ollama list >/dev/null 2>&1 && break; sleep 2; done
  ollama pull qwen3:4b || status=1
  # reflex.toml names the 8B model; point this run at 4B and allow for a slow CPU.
  cfg="$HOME/reflex-4b.toml"
  printf '[llm]\nprovider = "ollama"\nollama_model = "qwen3:4b"\ntimeout_s = 300\n' >"$cfg"
  .venv/bin/reflex --no-color --config "$cfg" doctor | grep -E "Planner|Local model" || status=1
  .venv/bin/reflex --no-color --config "$cfg" --provider ollama demo | tail -n 14 || status=1
  .venv/bin/python -m bench.run --config "$cfg" --provider ollama --conditions reflex \
    --repeats 1 --out docs/results/pilot-local-ubuntu-cpu-qwen3-4b.json --no-color || status=1
  .venv/bin/python -m bench.analyze docs/results/pilot-local-ubuntu-cpu-qwen3-4b.json \
    --markdown docs/results/pilot-local-ubuntu-cpu-qwen3-4b.md || status=1
  extra="$extra docs/results/pilot-local-ubuntu-cpu-qwen3-4b.json docs/results/pilot-local-ubuntu-cpu-qwen3-4b.md"
fi

# Copy the results to the Windows side when a VirtualBox shared folder exists.
share=""
for candidate in /media/sf_reflex-results /mnt/reflex-results; do
  [ -d "$candidate" ] && [ -w "$candidate" ] && share="$candidate" && break
done
in_virtualbox=0
if [ "$(cat /sys/class/dmi/id/product_name 2>/dev/null)" = "VirtualBox" ]; then
  in_virtualbox=1
fi
if [ -z "$share" ] && [ "$in_virtualbox" -eq 1 ]; then
  # mount.vboxsf comes with virtualbox-guest-utils; the vboxsf driver is in the kernel.
  sudo apt-get install -y -qq virtualbox-guest-utils >/dev/null 2>&1 || true
  sudo mkdir -p /mnt/reflex-results
  if sudo mount -t vboxsf -o "uid=$(id -u),gid=$(id -g)" reflex-results /mnt/reflex-results \
      2>/dev/null; then
    share=/mnt/reflex-results
  fi
fi
if [ -n "$share" ]; then
  echo "results will be copied to the shared folder ($share)"
else
  echo "no shared folder found: copy $REPO_DIR/$REPORT by hand, or paste this output into the chat"
fi

echo "== Report =="
cat "$REPORT" 2>/dev/null
if [ "$status" -eq 0 ]; then echo "== ALL STEPS PASSED =="; else echo "== SOME STEPS FAILED (see above) =="; fi

# Copy last, so the log in the shared folder includes the final status line.
if [ -n "$share" ]; then
  sleep 1  # let tee flush the last lines
  # Drop download progress bars and terminal colour codes from the copied log.
  cp "$REPORT" "$share/" &&
    sed -e 's/.*\r\(.\)/\1/' -e 's/\x1b\[[0-9;?]*[A-Za-z]//g' "$LOG" >"$share/ubuntu-check.log"
  for f in $extra; do cp "$f" "$share/"; done
fi
exit "$status"
