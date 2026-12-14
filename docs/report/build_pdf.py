"""Build CSE499A_Report.pdf from CSE499A_Report.md (Windows, Microsoft Edge).

    pip install markdown
    python docs/report/build_pdf.py
"""

import os
import subprocess
import tempfile
import time
from pathlib import Path

import markdown

HERE = Path(__file__).parent
CSS = """
@page { size: A4; margin: 18mm 17mm; @bottom-center { content: counter(page); font-size: 9pt } }
body { font: 10.5pt/1.45 Cambria, Georgia, serif; color: #111 }
h1 { font-size: 17pt; line-height: 1.25 } h2 { font-size: 13.5pt; margin-top: 16pt }
h3 { font-size: 11.5pt } h1, h2, h3 { break-after: avoid }
table { border-collapse: collapse; width: 100%; font-size: 9pt; margin: 8pt 0 }
th, td { border: 1px solid #888; padding: 3pt 5pt; text-align: left; vertical-align: top }
tr { break-inside: avoid } img { max-width: 100%; break-inside: avoid }
code { font: 9pt Consolas, monospace } blockquote { color: #444; margin-left: 0 }
"""

body = markdown.markdown((HERE / "CSE499A_Report.md").read_text(encoding="utf-8"),
                         extensions=["tables", "sane_lists"])
html = HERE / "_build.html"  # next to the report, so the figure's relative path resolves
html.write_text(f"<!doctype html><meta charset='utf-8'><style>{CSS}</style>{body}",
                encoding="utf-8")
pdf = HERE / "CSE499A_Report.pdf"
started = time.time()
edge = next(p for p in (Path(os.environ[v]) / "Microsoft/Edge/Application/msedge.exe"
                        for v in ("ProgramFiles(x86)", "ProgramFiles")) if p.exists())
try:
    subprocess.run([str(edge), "--headless=new", "--disable-gpu", "--no-first-run",
                    "--no-pdf-header-footer",
                    f"--user-data-dir={Path(tempfile.gettempdir()) / 'reflex-report-edge'}",
                    f"--print-to-pdf={pdf}", html.as_uri()],
                   check=True, capture_output=True, timeout=120)
    # Edge can hand the printing to a child process and return early.
    for _ in range(60):
        if pdf.exists() and pdf.stat().st_mtime >= started:
            break
        time.sleep(0.5)
    else:
        raise SystemExit("Edge did not write the PDF")
finally:
    html.unlink(missing_ok=True)
print(f"wrote {pdf}")
