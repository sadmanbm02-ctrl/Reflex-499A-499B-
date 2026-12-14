#!/usr/bin/env bash
# Build CSE499A_Report.pdf from CSE499A_Report.tex.
# Ubuntu:  sudo apt install texlive-latex-extra texlive-fonts-recommended texlive-science \
#                           texlive-pictures lmodern cm-super
# Windows: wsl -d Ubuntu-24.04 -- bash docs/report/build.sh
set -e
cd "$(dirname "$0")"
out="$(mktemp -d)"
tex() { pdflatex -interaction=nonstopmode -halt-on-error -output-directory="$out" CSE499A_Report.tex >"$out/run.txt" || { grep -m5 -A3 '^!' "$out/run.txt"; exit 1; }; }
tex
cp references.bib tmlr.bst "$out"/
(cd "$out" && bibtex CSE499A_Report)
tex
tex
cp "$out/CSE499A_Report.pdf" .
# Anything listed here needs fixing before submission.
grep -E "Warning.*(undefined|multiply)|^Overfull" "$out/CSE499A_Report.log" || echo "no undefined references or overfull boxes"
rm -rf "$out"
