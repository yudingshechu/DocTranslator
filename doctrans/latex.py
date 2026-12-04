"""Generic Markdown (as written by writer.py) → LaTeX (ctex) → PDF via xelatex."""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

SUPS = dict(zip("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789"))
SYMBOLS = {"→": r"$\rightarrow$", "←": r"$\leftarrow$", "≈": r"$\approx$", "≤": r"$\leq$",
           "≥": r"$\geq$", "×": r"$\times$", "−": r"$-$", "±": r"$\pm$", "‰": r"\textperthousand{}",
           "√": r"$\surd$", "∑": r"$\sum$", "∆": r"$\Delta$", "Δ": r"$\Delta$",
           # glyphs missing from the default Chinese fonts (Japanese/slide sources)
           "・": "·", "◼": "■", "◾": "■", "▪": "■", "❖": "◆", "➢": "▶", "►": "▶"}

PREAMBLE = r"""\documentclass[11pt]{ctexart}
\usepackage[a4paper, top=2.5cm, bottom=2.5cm, left=2.8cm, right=2.5cm]{geometry}
\usepackage{graphicx}
\usepackage[export]{adjustbox}
\usepackage{xcolor}
\usepackage[breakable,skins]{tcolorbox}
\usepackage{booktabs}
\usepackage{tabularx}
\usepackage{setspace}
\usepackage{enumitem}
\usepackage{textcomp}
\usepackage{url}
\usepackage[colorlinks=true,linkcolor=black,urlcolor=blue!50!black,unicode]{hyperref}
\setstretch{1.35}
\setlength{\parindent}{2em}
\setlength{\parskip}{0.3em}
\setcounter{secnumdepth}{0}
\renewcommand{\tabularxcolumn}[1]{m{#1}}
\newtcolorbox{transbox}[1][译者说明]{breakable, enhanced, colback=gray!5, colframe=gray!40,
  title=#1, fonttitle=\bfseries\small, arc=2mm, boxrule=0.5pt, left=6pt, right=6pt}
\newtcolorbox{legendbox}{breakable, enhanced, colback=blue!3, colframe=blue!15, boxrule=0.3pt,
  arc=1mm, left=4pt, right=4pt, top=2pt, bottom=2pt, fontupper=\footnotesize}
\begin{document}
"""


def _esc(s: str) -> str:
    s = s.replace("\\", r"\textbackslash{}")
    for a, b in [("&", r"\&"), ("%", r"\%"), ("$", r"\$"), ("#", r"\#"), ("_", r"\_"),
                 ("{", r"\{"), ("}", r"\}"), ("~", r"\textasciitilde{}"), ("^", r"\textasciicircum{}")]:
        s = s.replace(a, b)
    s = s.replace(r"\textbackslash\{\}", r"\textbackslash{}")
    s = s.replace(r"\textasciitilde\{\}", r"\textasciitilde{}").replace(r"\textasciicircum\{\}", r"\textasciicircum{}")
    return s


def inline(s: str) -> str:
    urls = []

    def keep_url(m):
        urls.append(m.group(0))
        return f"\x00{len(urls) - 1}\x00"

    s = re.sub(r"[\x01-\x08\x0b-\x1f\x7f]", " ", s)
    s = re.sub(r"https?://[^\s）)，。>]+", keep_url, s)
    s = s.replace("`", "")
    s = _esc(s)
    for a, b in SYMBOLS.items():
        s = s.replace(a, b)
    s = re.sub(r"[⁰¹²³⁴⁵⁶⁷⁸⁹]+", lambda m: r"\textsuperscript{" + "".join(SUPS[c] for c in m.group()) + "}", s)
    s = re.sub(r"\*\*\*(.+?)\*\*\*", r"\\textbf{\\textit{\1}}", s)
    s = re.sub(r"\*\*(.+?)\*\*", r"\\textbf{\1}", s)
    s = re.sub(r"(?<![\*\w])\*(?!\s)([^*\n]+?)(?<!\s)\*(?![\*\w])", r"\\textit{\1}", s)
    s = re.sub(r"<small>(.*?)</small>", r"{\\small \1}", s)
    s = re.sub(r"\x00(\d+)\x00", lambda m: r"\url{" + urls[int(m.group(1))].replace("%", r"\%").replace("#", r"\#") + "}", s)
    return s


def _table(rows: list[list[str]]) -> str:
    n = max(len(r) for r in rows)
    rows = [r + [""] * (n - len(r)) for r in rows]
    size = r"\small" if n <= 5 else r"\footnotesize" if n <= 8 else r"\scriptsize"
    spec = "".join(r">{\raggedright\arraybackslash}X" for _ in range(n))
    out = [r"\begin{center}", size, r"\begin{tabularx}{\linewidth}{" + spec + "}", r"\toprule",
           " & ".join(r"\textbf{" + inline(c) + "}" for c in rows[0]) + r" \\", r"\midrule"]
    out += [" & ".join(inline(c) for c in r) + r" \\" for r in rows[1:]]
    out += [r"\bottomrule", r"\end{tabularx}", r"\end{center}"]
    return "\n".join(out)


def md_to_tex(md: str) -> str:
    lines = md.split("\n")
    out = [PREAMBLE]
    i = 0
    in_list = False

    def close_list():
        nonlocal in_list
        if in_list:
            out.append(r"\end{itemize}")
            in_list = False

    while i < len(lines):
        ln = lines[i]
        s = ln.strip()
        if not s or s.startswith("<!--"):
            close_list()
            i += 1
            continue
        if s in ("**译者说明**", "**Translator's note**"):
            close_list()
            title = s.strip("*")
            items, i = [], i + 1
            while i < len(lines) and lines[i].strip() != "---":
                t = lines[i].strip()
                if t:
                    items.append(re.sub(r"^\d+\.\s*", "", t))
                i += 1
            out.append(r"\begin{transbox}[" + title + r"]" + "\n" + r"\begin{enumerate}[leftmargin=*,noitemsep]")
            out += [r"\item " + inline(t) for t in items]
            out.append(r"\end{enumerate}" + "\n" + r"\end{transbox}")
            i += 1
            continue
        if s == "---":
            i += 1
            continue
        m = re.match(r"^(#{1,6})\s+(.*)$", s)
        if m:
            close_list()
            lvl, txt = len(m.group(1)), inline(m.group(2))
            if lvl == 1:
                out.append(r"\begin{center}{\LARGE\bfseries " + txt + r"\par}\end{center}")
            else:
                cmd = {2: "section", 3: "subsection"}.get(lvl, "subsubsection")
                out.append(f"\\{cmd}*{{{txt}}}" + (f"\n\\addcontentsline{{toc}}{{{cmd}}}{{{txt}}}" if lvl <= 3 else ""))
            i += 1
            continue
        m = re.match(r"^!\[(.*?)\]\((.+?)\)\s*$", s)
        if m and m.group(1) == "equation":
            close_list()      # display formula: natural size (PNG carries its resolution), centred
            out.append(r"\begin{center}\includegraphics[max width=\linewidth]{" + m.group(2).replace("\\", "/")
                       + r"}\end{center}")
            i += 1
            continue
        if m:
            close_list()
            path = m.group(2).replace("\\", "/")
            out.append(r"\begin{center}\includegraphics[width=\linewidth,height=0.75\textheight,keepaspectratio]{"
                       + path + r"}\end{center}")
            i += 1
            continue
        if s.startswith("|"):
            close_list()
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                r = lines[i].strip()
                if not re.match(r"^\|[\s:\-|]+\|$", r):
                    cells = re.split(r"(?<!\\)\|", r.strip("|"))
                    rows.append([c.replace("\\|", "|").strip() for c in cells])
                i += 1
            if rows:
                out.append(_table(rows))
            continue
        if s.startswith(">"):
            close_list()
            q = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                q.append(lines[i].strip().lstrip(">").strip())
                i += 1
            body = inline(" ".join(q))
            if q and (q[0].startswith("图中文字") or q[0].startswith("Figure text")):
                out.append(r"\begin{legendbox}" + body + r"\end{legendbox}")
            else:
                out.append(r"\begin{quote}\small " + body + r"\end{quote}")
            continue
        if re.match(r"^([-*+])\s+", s):
            if not in_list:
                out.append(r"\begin{itemize}[leftmargin=2em,itemsep=2pt]")
                in_list = True
            out.append(r"\item " + inline(re.sub(r"^[-*+]\s+", "", s)))
            i += 1
            continue
        close_list()
        if s.startswith("```"):
            j = i + 1
            while j < len(lines) and not lines[j].strip().startswith("```"):
                j += 1
            out.append(r"\begin{verbatim}" + "\n" + "\n".join(lines[i + 1:j]) + "\n" + r"\end{verbatim}")
            i = j + 1
            continue
        out.append(inline(s) + "\n")
        i += 1
    close_list()
    out.append(r"\end{document}")
    return "\n".join(out)


def compile_tex(tex: Path, log=print, what: str = "PDF") -> Path | None:
    """Run xelatex twice on `tex` and return the PDF next to it, or None.

    TeX cannot open every file name: it collapses runs of spaces, and some
    characters (%, #, braces, …) have special meanings. So the file is
    compiled under a plain ASCII name in the same folder (relative image
    paths keep working) and the PDF and log are renamed afterwards."""
    xelatex = shutil.which("xelatex")
    if not xelatex:
        log(f"xelatex not found – wrote the .tex only ({what}; install MiKTeX/TeX Live)")
        return None
    pdf, logf = tex.with_suffix(".pdf"), tex.with_suffix(".log")
    for p in (pdf, logf, tex.parent / "texput.log"):
        if p.exists():
            p.unlink()
    job = tex.parent / f"_doctrans_build_{abs(hash(tex.name)) % 10**8}.tex"
    shutil.copyfile(tex, job)
    try:
        for _ in (1, 2):
            try:
                subprocess.run([xelatex, "-interaction=nonstopmode", job.name],
                               cwd=tex.parent, capture_output=True, timeout=900)
            except subprocess.TimeoutExpired:
                log(f"xelatex timed out ({what})")
                return None
        if job.with_suffix(".log").exists():
            job.with_suffix(".log").replace(logf)
        if job.with_suffix(".pdf").exists():
            job.with_suffix(".pdf").replace(pdf)
            return pdf
        log(f"xelatex failed ({what}) – see {logf.name}")
        return None
    finally:
        for ext in (".tex", ".aux", ".out", ".toc", ".log", ".pdf"):
            p = job.with_suffix(ext)
            if p.exists():
                p.unlink()


def build_pdf(md_path: Path, log=print) -> Path | None:
    tex = md_path.with_suffix(".tex")
    tex.write_text(md_to_tex(md_path.read_text(encoding="utf-8")), encoding="utf-8")
    return compile_tex(tex, log, "PDF")
