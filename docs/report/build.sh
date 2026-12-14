#!/usr/bin/env bash
# Build CSE499A_Report.pdf from CSE499A_Report.tex.
# Ubuntu:  sudo apt install texlive-latex-extra texlive-fonts-recommended texlive-science \
#                           texlive-pictures texlive-publishers lmodern cm-super
# Windows: wsl -d Ubuntu-24.04 -- bash docs/report/build.sh
# IEEE version (after make_ieee.py): add the argument CSE499A_Report_IEEE
set -e
cd "$(dirname "$0")"
name="${1:-CSE499A_Report}"
out="$(mktemp -d)"
tex() { pdflatex -interaction=nonstopmode -halt-on-error -output-directory="$out" "$name.tex" >"$out/run.txt" || { grep -m5 -A3 '^!' "$out/run.txt"; exit 1; }; }
tex
cp ./*.bib tmlr.bst "$out"/
(cd "$out" && bibtex "$name")
tex
tex
cp "$out/$name.pdf" .
# Anything listed here needs fixing before submission.
grep -E "Warning.*(undefined|multiply)|^Overfull" "$out/$name.log" || echo "no undefined references or overfull boxes"
rm -rf "$out"
