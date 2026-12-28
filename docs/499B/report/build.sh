#!/usr/bin/env bash
# Build CSE499B_Report.pdf. The style files, the diagrams' styles and the old references come from docs/report/.
# Windows: wsl -d Ubuntu-24.04 -- bash docs/499B/report/build.sh
set -e
cd "$(dirname "$0")"
old="$(cd ../../report && pwd)"
export TEXINPUTS=".:$old:" BSTINPUTS="$old:" BIBINPUTS="$PWD:$old:"
name=CSE499B_Report
out="$(mktemp -d)"
tex() { pdflatex -interaction=nonstopmode -halt-on-error -output-directory="$out" "$name.tex" >"$out/run.txt" || { grep -m5 -A3 '^!' "$out/run.txt"; exit 1; }; }
tex
(cd "$out" && bibtex "$name")
tex
tex
cp "$out/$name.pdf" .
grep -E "Warning.*(undefined|multiply)|^Overfull" "$out/$name.log" || echo "no undefined references or overfull boxes"
echo "gaps still open: $(grep -c '\\pending{' "$name.tex")"
rm -rf "$out"
