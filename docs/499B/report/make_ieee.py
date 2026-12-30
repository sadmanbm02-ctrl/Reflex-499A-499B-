"""Write the IEEE version of the report (conference style, one column) from CSE499B_Report.tex.

Both versions share one source, so their facts cannot drift apart. The helpers are those of CSE499A.
Edit CSE499B_Report.tex, then run from the repository root:

    python docs/499B/report/make_ieee.py
    wsl -d Ubuntu-24.04 -- bash docs/499B/report/build.sh CSE499B_Report_IEEE
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

HERE = Path(__file__).parent
OLD = HERE.parents[1] / "report"
sys.path.insert(0, str(OLD))

import make_ieee as old  # noqa: E402  (docs/report/make_ieee.py)
from make_ieee import between, swap, table, title_case  # noqa: E402

PREAMBLE = swap(old.PREAMBLE[: old.PREAMBLE.index(r"\title{")], "CSE499A", "CSE499B")
PREAMBLE = swap(PREAMBLE, "\\usepackage{array}\n", "\\usepackage{longtable}\n\\usepackage{array}\n")
PREAMBLE += r"""% table rows from a file (plain \input breaks before \bottomrule)
\makeatletter\newcommand{\rows}[1]{\@@input #1 }\makeatother
% a note under a table
\newcommand{\tnote}[1]{\par\vspace{3pt}%
  \begin{minipage}{\linewidth}\footnotesize\raggedright #1\end{minipage}}

\title{Reflex: A Self-Learning, Low-Latency Desktop Autopilot for Windows and Linux\\
\Large Part II: In-App Control, Tool Forge and the Main Evaluation%
\thanks{CSE499B Senior Design II, Section 11, Group 7. Draft, 30 December 2026.
Supervisor: Dr.\ Mohammad Ashrafuzzaman Khan (AzK).}}

""" + old.PREAMBLE[old.PREAMBLE.index(r"\author{") :]

KEYWORDS = r"""
\begin{IEEEkeywords}
Computer-use agents, desktop automation, evaluation, large language models (LLMs), latency,
skill reuse, tool generation.
\end{IEEEkeywords}
"""

BIBLIOGRAPHY = r"""
\bibliographystyle{IEEEtran}
\bibliography{references_ieee_499b}
"""

# IEEE wants figures and tables first cited in numerical order, so early mentions point to sections
FORWARD_REFS = [
    (r"Figures~\ref{fig:window} and~\ref{fig:windowubuntu} & Met", r"Section~\ref{sec:demo} & Met"),
    (
        r"Figure~\ref{fig:web}; web tasks in Appendix",
        r"Section~\ref{sec:demo}; web tasks in Appendix",
    ),
    (r"Figure~\ref{fig:dataset} & Met", r"Section~\ref{sec:demo} & Met"),
    (
        r"Figures~\ref{fig:tools} and~\ref{fig:live} & Met",
        r"Section~\ref{sec:demo} and Appendix~\ref{app:evidence} & Met",
    ),
    (r"Figures~\ref{fig:calculator} and~\ref{fig:web} & Met", r"Section~\ref{sec:demo} & Met"),
    (
        r"Figure~\ref{fig:forge}; Section~\ref{sec:forgesuite}",
        r"Sections~\ref{sec:demo} and~\ref{sec:forgesuite}",
    ),
    (r"Figure~\ref{fig:tools} & Met", r"Appendix~\ref{app:evidence} & Met"),
    (
        r"Tables~\ref{tab:main} and~\ref{tab:win} & Met",
        r"Sections~\ref{sec:results} and~\ref{sec:windows} & Met",
    ),
    (r"Table~\ref{tab:abl} & Done", r"Section~\ref{sec:ablation} & Done"),
    (r"list (Figure~\ref{fig:calculator})", r"list (Section~\ref{sec:demo})"),
    (r"(Tkinter, Figure~\ref{fig:window})", r"(Tkinter, Section~\ref{sec:demo})"),
    (
        r"(Figures~\ref{fig:testswin} and~\ref{fig:testslinux}; the",
        r"(Appendix~\ref{app:evidence}; the",
    ),
]

WORDING = [
    ("the statement on AI tools", "the Acknowledgment"),
    ("under ``Use of AI tools''", "in the Acknowledgment"),
    # IEEE run-in headings end with a colon, so this one cannot be a question
    ("Was the benchmark at fault?", "A fault in the benchmark as a possible cause."),
    (
        r"\textbf{It solved one of the eight tasks.}",
        "It solved one of the eight tasks.",
    ),  # a lone heading
    (r"\citealp{", r"\cite{"),
]


def common(text: str) -> str:
    """Changes that the body, the appendix and the closing statements share."""
    text = text.replace(r"\citep{", r"\cite{")
    text = text.replace("Figures~", "Figs.~").replace("Figure~", "Fig.~")
    text = re.sub(
        r"(?m)^\\((?:sub)?section)\{(.*)\}$", lambda m: rf"\{m[1]}{{{title_case(m[2])}}}", text
    )
    return re.sub(r"\\begin\{table\}.*?\\end\{table\}", lambda m: table(m[0]), text, flags=re.S)


def convert(body: str) -> str:
    for source, new in FORWARD_REFS:
        body = swap(body, source, new)
    for source, new in WORDING:
        body = swap(body, source, new, None)
    for key, name in old.CITET.items():
        body = body.replace(rf"\citet{{{key}}}", rf"{name}~\cite{{{key}}}")
    body = common(body)
    body = swap(
        body, "Part Switched off (", "Part Switched Off ("
    )  # part of the verb, so capitalized
    # run-in paragraph heads become IEEE third-level headings, other bold sentence openings italics
    body = re.sub(
        r"(?m)^\\textbf\{([^{}]+)\.\} ",
        lambda m: rf"\subsubsection{{{title_case(m[1])}}}" + "\n",
        body,
    )
    body = re.sub(r"(?m)^\\textbf\{", r"\\emph{", body)
    body = re.sub(
        r"(\\begin\{description\})\[[^]]*\]", r"\1[\\IEEEsetlabelwidth{Reflex, first run}]", body
    )
    body = re.sub(r"(\\begin\{(?:table|figure)\})\[(?:H|!htb)\]", r"\1[!tb]", body)
    if r"\citet" in body or r"\citealp" in body:
        raise SystemExit("make_ieee: a citation command of natbib is left")
    return body


def convert_appendix(appendix: str) -> str:
    appendix = swap(
        appendix,
        r"(Figures~\ref{fig:verdictsubuntu} and~\ref{fig:verdictswin}; the",
        r"(Appendix~\ref{app:evidence}; the",
    )
    appendix = common(appendix)
    # one page holds the list; a longtable runs over the page when a float stands above it
    appendix = swap(
        appendix,
        "\\input{data/tasks}\n\\addtocounter{table}{-1}% the list has no caption\n",
        "\\let\\longtable\\tabular\\let\\endlongtable\\endtabular\\let\\endhead\\relax\n"
        "\\begin{center}\n\\input{data/tasks}\n\\end{center}\n",
    )
    appendix = swap(
        appendix, "\\label{app:evidence}\n", "\\label{app:evidence}\n\\suppressfloats[t]\n"
    )
    # no "!" here: it would override \suppressfloats and lift screenshots above their heading
    appendix = appendix.replace(r"\begin{figure}[H]", r"\begin{figure}[htb]").replace(
        r"\shot[H]", r"\shot[htb]"
    )
    return appendix.replace(r"\begin{table}[H]", r"\begin{table}[!tb]")


def acknowledgment(statements: str) -> str:
    """IEEE has one Acknowledgment: thanks first, then the responsibilities and the use of AI."""
    parts = re.split(r"\\subsubsection\*\{[^}]*\}\n", statements)
    if len(parts) != 4 or parts[0].strip():
        raise SystemExit(
            "make_ieee: expected author contributions, use of AI tools, acknowledgments"
        )
    roles, tools, thanks = (p.strip() for p in parts[1:])
    return "\\section*{Acknowledgment}\n" + "\n\n".join([thanks, roles, tools]) + "\n"


def main() -> None:
    source = (HERE / "CSE499B_Report.tex").read_text(encoding="utf-8")
    body = between(source, r"\begin{abstract}", r"\subsubsection*{Author contributions}")
    statements = between(source, r"\subsubsection*{Author contributions}", r"\bibliography{")
    appendix = between(source, r"\section{Test tasks}", r"\end{document}")

    body = swap(body, r"\end{abstract}" + "\n", r"\end{abstract}" + "\n" + KEYWORDS)
    out = (
        PREAMBLE
        + "\n"
        + convert(body)
        + "\\FloatBarrier\n\\appendices\n\n"
        + convert_appendix(appendix)
        + "\\FloatBarrier\n"
        + acknowledgment(statements)
        + BIBLIOGRAPHY
        + "\n\\end{document}\n"
    )
    (HERE / "CSE499B_Report_IEEE.tex").write_text(out, encoding="utf-8", newline="\n")

    # the control entry and the references of CSE499A come from its own IEEE file
    bib = (HERE / "references_499b.bib").read_text(encoding="utf-8")
    bib = re.sub(r"howpublished = \{\\url\{([^}]*)\}\}", r"url          = {\1}", bib)
    first = (OLD / "references_ieee.bib").read_text(encoding="utf-8")
    (HERE / "references_ieee_499b.bib").write_text(
        first + "\n" + bib, encoding="utf-8", newline="\n"
    )
    print("wrote CSE499B_Report_IEEE.tex and references_ieee_499b.bib")


if __name__ == "__main__":
    main()
