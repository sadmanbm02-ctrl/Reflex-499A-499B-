#!/usr/bin/env bash
# Tests and real-model benchmarks on Linux with an NVIDIA GPU (Ubuntu 24.04, also under WSL2).
#
#   bash scripts/linux_benchmark.sh      (from a clone of the repository)
#
# Needs: python3-venv and Ollama (https://ollama.com/download/linux). Downloads Qwen3 8B and 4B
# (about 8 GB) once. Result files get the suffix "wsl" under WSL2 and "linux" elsewhere, so
# the Windows results are never overwritten. It does not touch your desktop or files.
set -euo pipefail
cd "$(dirname "$0")/.."

if grep -qi microsoft /proc/version; then TAG=wsl; else TAG=linux; fi
R=docs/results
PY=.venv/bin/python

python3 -m venv .venv
$PY -m pip install -q --upgrade pip
$PY -m pip install -q -e ".[dev,linux]"
ollama pull qwen3:8b
ollama pull qwen3:4b

# Stop before an hour of CPU timings that could not be compared with the GPU ones.
curl -sf http://127.0.0.1:11434/api/generate \
  -d '{"model":"qwen3:8b","prompt":"hi","stream":false,"think":false}' >/dev/null
ollama ps
ollama ps | grep -q "100% GPU" || [ "${ALLOW_CPU:-0}" = "1" ] || {
  echo "The model is not fully on the GPU (ALLOW_CPU=1 to run anyway)."; exit 1; }

{
  echo "$(date '+%Y-%m-%d %H:%M'), $(. /etc/os-release && echo "$PRETTY_NAME"), kernel $(uname -r)"
  ollama --version
  nvidia-smi --query-gpu=name,memory.total --format=csv,noheader || true
  git log --oneline -1
  $PY -m pytest -q -o addopts="" -rs
  $PY -m ruff check .
  .venv/bin/reflex --no-color demo | tail -n 3
} 2>&1 | tee "$R/tests-$TAG.txt"

.venv/bin/reflex --no-color --provider ollama demo | tee "$R/demo-$TAG-qwen3-8b.txt"

scratch=$(mktemp -d "$R/.benchmark.XXXXXXXX")
trap 'rm -f "$scratch/run.json" "$scratch/run.md"; rmdir "$scratch"' EXIT
bench() {  # bench NAME [bench.run options]
  local name=$1 status=0
  shift
  # Exit 1 can mean a scored failure OR a missing model. Never analyze an old checkout file.
  "$PY" -m bench.run --provider ollama --no-color "$@" --out "$scratch/run.json" || status=$?
  if (( status > 1 )) || [[ ! -s "$scratch/run.json" ]]; then
    echo "Benchmark $name did not finish (exit $status). Previous results kept." >&2
    return 1
  fi
  "$PY" -m bench.analyze "$scratch/run.json" --markdown "$scratch/run.md" >/dev/null
  mv "$scratch/run.json" "$R/$name.json"
  mv "$scratch/run.md" "$R/$name.md"
}

bench "safety-$TAG-qwen3-8b" --suite safety --model qwen3:8b
$PY -m bench.plan_validity --models qwen3:4b,qwen3:8b --out "$R/plan-validity-$TAG"
for i in 1 2 3; do
  bench "pilot-$TAG-qwen3-8b-run$i" --model qwen3:8b --conditions reflex,b2 --repeats 2
done
bench "pilot-$TAG-qwen3-4b" --model qwen3:4b --conditions reflex,b2 --repeats 2
bench "pilot-$TAG-qwen3-8b-unconstrained" --model qwen3:8b --no-constrain \
  --conditions reflex,b2 --repeats 2

# Pool the three 8B runs, as for the Windows headline result.
$PY - "$R" "$TAG" <<'EOF'
import json
import sys
from pathlib import Path

folder, tag = Path(sys.argv[1]), sys.argv[2]
runs = [json.loads((folder / f"pilot-{tag}-qwen3-8b-run{i}.json").read_text(encoding="utf-8"))
        for i in (1, 2, 3)]
meta = runs[0]["meta"] | {"note": "three repeats of the same command pooled: only 15 distinct "
                                  "tasks, so the confidence intervals are narrower than the "
                                  "evidence supports"}
rows = [row for run in runs for row in run["rows"]]
(folder / f"pilot-{tag}-qwen3-8b-pooled.json").write_text(
    json.dumps({"meta": meta, "rows": rows}, indent=1), encoding="utf-8")
EOF
$PY -m bench.analyze "$R/pilot-$TAG-qwen3-8b-pooled.json" \
  --markdown "$R/pilot-$TAG-qwen3-8b-pooled.md"
echo "== DONE: results are in $R (*$TAG*) =="
