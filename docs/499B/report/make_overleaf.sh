#!/usr/bin/env bash
# Make the two Overleaf projects in overleaf/ from the finished reports, and compile both as a test.
# Run build.sh for both reports first: the test compares the page count and the text with their PDFs.
# Windows: wsl -d Ubuntu-24.04 -- bash docs/499B/report/make_overleaf.sh
set -e
cd "$(dirname "$0")"
here="$PWD"
old="$(cd ../../report && pwd)"
mkdir -p overleaf

words() { # the words of every page, without the spacing
  pdftotext "$1" - | python3 -c 'import sys
for page in sys.stdin.read().split("\f"): print(*sorted(page.split()))'
}

project() { # report, zip, files beside main.tex...
  local name="$1" zip="$here/overleaf/$2" dir work
  shift 2
  dir="$(mktemp -d)" work="$(mktemp -d)"
  mkdir -p "$dir/figs/pdf"
  cp -r data screenshots "$dir/"
  cp figs/*.tex "$old/figs/style.tex" "$dir/figs/"
  cp "$@" "$dir/"
  python3 - "$name.tex" "$dir" <<'PY'
import re, sys
from pathlib import Path
text, out = Path(sys.argv[1]).read_text(encoding="utf-8"), Path(sys.argv[2])
text = "% Compile main.tex with pdfLaTeX.\n" + re.sub(r"\A(%.*\n)+", "", text)
line = "\\usetikzlibrary{arrows.meta,positioning,calc,shapes.geometric}\n"
assert text.count(line) == 1
text = text.replace(line, line + r"""% The diagrams are pre-built in figs/pdf/, so that the project compiles within the time limit of
% Overleaf's free plan. To redraw them from the sources in figs/, delete the next three lines.
\usetikzlibrary{external}
\tikzexternalize[prefix=figs/pdf/,mode=only graphics]
\tikzsetfigurename{diagram}
""")
(out / "main.tex").write_text(text, encoding="utf-8", newline="\n")
(out / "draw.tex").write_text(text.replace(",mode=only graphics", ""), encoding="utf-8", newline="\n")
for shot in (out / "screenshots").iterdir():
    if shot.stem not in text:
        shot.unlink()
diagrams, shots = text.count(r"\begin{tikzpicture}"), len(list((out / "screenshots").iterdir()))
diagrams += sum(p.read_text(encoding="utf-8").count(r"\begin{tikzpicture}")
                for p in (out / "figs").glob("*.tex"))
(out / "README.txt").write_text(f"""Upload this ZIP as a new Overleaf project. Set main.tex as the main document and select pdfLaTeX.
For a local build, run latexmk -pdf main.tex from this directory.

The {diagrams} diagrams are supplied as vector PDFs in figs/pdf/ for a faster build. To edit the diagrams, remove the three lines marked in main.tex and compile the TikZ sources instead. This takes longer. The {shots} screenshots are in screenshots/.
""", encoding="utf-8", newline="\n")
PY
  # draw the diagrams once (only this step may start other programs), then keep the PDFs alone
  (cd "$dir" && pdflatex -shell-escape -interaction=batchmode draw.tex >/dev/null || true
   find . -name '*.log' -o -name '*.aux' -o -name '*.dpth' -o -name '*.md5' -o -name '*.auxlock' \
     -o -name 'draw.*' -o -name '*.out' | xargs rm -f)
  python3 - "$dir" "$zip" <<'PY'
import sys, zipfile
from pathlib import Path
root = Path(sys.argv[1])
with zipfile.ZipFile(sys.argv[2], "w", zipfile.ZIP_DEFLATED) as z:
    for p in sorted(p for p in root.rglob("*") if p.is_file()):
        z.writestr(zipfile.ZipInfo(p.relative_to(root).as_posix(), (1980, 1, 1, 0, 0, 0)),
                   p.read_bytes(), zipfile.ZIP_DEFLATED)
PY
  # the test uses only what is in the ZIP
  (cd "$work" && python3 -m zipfile -e "$zip" . &&
   env -u TEXINPUTS -u BSTINPUTS -u BIBINPUTS latexmk -pdf -interaction=nonstopmode -halt-on-error main.tex >run.txt 2>&1 ||
     { tail -30 run.txt; exit 1; })
  grep -E "Warning.*(undefined|multiply)|^Overfull" "$work/main.log" || true
  cmp <(words "$work/main.pdf") <(words "$name.pdf")
  echo "$(basename "$zip"): compiles, same words on every page as $name.pdf"
  rm -rf "$dir" "$work"
}

project CSE499B_Report 2_CSE499B_G7_Reflex_Report_Overleaf.zip \
  "$old/tmlr.sty" "$old/tmlr.bst" "$old/references.bib" references_499b.bib
project CSE499B_Report_IEEE 4_CSE499B_G7_Reflex_Report_IEEE_Overleaf.zip references_ieee_499b.bib
