"""Bilingual PDF: two columns – original on the left, translation on the right – aligned
paragraph by paragraph (LaTeX paracol: every pair starts at the same height).

Built from the document structure, not from Markdown, so every pair is exact: headings,
paragraphs, lists, footnotes, tables (original | translated), figures (original chart |
translated chart, captions under each), slides (original | translated slide). Display
formulas are not translated and span both columns.
"""
from __future__ import annotations

import re
from pathlib import Path

from .latex import _table, inline
from .translator import CJK_TARGETS
from .writer import translators_note

PREAMBLE = r"""\documentclass[10pt]{ctexart}
\usepackage[a4paper, top=1.8cm, bottom=1.9cm, left=1.5cm, right=1.5cm]{geometry}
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
\usepackage{paracol}
\usepackage{fancyhdr}
\usepackage[colorlinks=true,linkcolor=black,urlcolor=blue!50!black,unicode]{hyperref}
\definecolor{accent}{HTML}{1D4ED8}
\definecolor{srcgray}{HTML}{374151}
\setstretch{1.3}
\setlength{\parindent}{0pt}
\setlength{\parskip}{0pt}
\setlength{\columnsep}{0.9cm}
\setlength{\columnseprule}{0.3pt}
\colseprulecolor{gray!35}
\setcounter{secnumdepth}{0}
\renewcommand{\tabularxcolumn}[1]{m{#1}}
\pagestyle{fancy}\fancyhf{}\renewcommand{\headrulewidth}{0pt}
\fancyfoot[C]{\footnotesize\color{gray}\thepage}
\newtcolorbox{transbox}[1][译者说明]{breakable, enhanced, colback=gray!5, colframe=gray!40,
  title=#1, fonttitle=\bfseries\small, arc=2mm, boxrule=0.5pt, left=6pt, right=6pt}
\newcommand{\pairsep}{\par\vspace{0.55em}}
\begin{document}
"""


def _T(b, tgt: bool) -> str:
    return ((b.zh if (tgt and b.zh) else b.text) or "").strip()


def _img(path: str, width: str = r"\linewidth") -> str:
    return (r"\begin{center}\includegraphics[width=" + width + r",height=0.42\textheight,keepaspectratio]{"
            + path.replace("\\", "/") + r"}\end{center}")


def _cell(b, tgt: bool, s) -> str:
    """LaTeX for one side of a pair."""
    k = b.kind
    if k == "heading":
        size = {1: r"\Large", 2: r"\large", 3: r"\large"}.get(b.level, r"\normalsize")
        return r"{" + size + r"\bfseries\color{accent} " + inline(_T(b, tgt)) + r"\par}"
    if k == "para":
        small = getattr(b, "_small", False)
        return (r"{\small " if small else "") + inline(_T(b, tgt)) + (r"\par}" if small else r"\par")
    if k == "note":
        return r"{\footnotesize\color{srcgray} " + inline(_T(b, tgt)) + r"\par}"
    if k == "list":
        t = re.sub(r"^\s*([-*+•▪●◦‣■□➢►◼❖]|\d{1,2}[.)])\s*", "", _T(b, tgt))
        return r"\begin{itemize}[leftmargin=1.4em,itemsep=0pt,topsep=0pt]\item " + inline(t) + r"\end{itemize}"
    if k == "quote":
        return r"\begin{quote}\small " + inline(_T(b, tgt)) + r"\end{quote}"
    if k == "code":
        return r"\begin{verbatim}" + "\n" + b.text + "\n" + r"\end{verbatim}"
    if k == "table":
        cap = (r"{\small\bfseries " + inline(_T(b.caption, tgt)) + r"\par}") if b.caption else ""
        rows = b.zh_rows if (tgt and b.zh_rows) else b.rows
        return cap + (_table(rows) if rows else "")
    if k == "figure" and b.figure:
        f = b.figure
        if f.slide:
            def L(lab):
                return ((lab.zh if (tgt and lab.zh) else lab.text) or "").strip()
            title = " ".join(L(f.labels[i]) for i in f.title_idx)
            out = (r"{\bfseries\color{accent} " + inline(title) + r"\par}") if title else ""
            out += _img((f.out_path or f.orig_path) if tgt else f.orig_path)
            out += "".join(r"{\small " + inline(L(f.labels[i])) + r"\par}\smallskip " for i in f.text_idx)
            return out
        path = (f.out_path or f.orig_path) if tgt else f.orig_path
        cap = (r"{\small\bfseries " + inline(_T(f.caption, tgt)) + r"\par}") if f.caption else ""
        above = bool(f.caption and f.caption.bbox and f.rect and f.caption.bbox[3] <= f.rect[1] + 6)
        return (cap + _img(path)) if above else (_img(path) + cap)
    if k == "scanned":
        return _img(f"images/{Path(b.image_path).name}")
    return ""


def bilingual_tex(D, s, model: str, failed: int) -> str:
    cjk = s.target_lang in CJK_TARGETS
    out = [PREAMBLE]
    title_t = getattr(D, "title_zh", None) or D.title
    out.append(r"\begin{center}{\LARGE\bfseries\color{accent} " + inline(D.title) + r"\par}")
    if title_t.strip() != D.title.strip():
        out.append(r"\medskip{\Large\bfseries " + inline(title_t) + r"\par}")
    out.append(r"\smallskip{\small\color{gray} " + inline(Path(D.source_path).name) + r"\par}\end{center}")
    note = translators_note(D, s, model, failed)
    items = [re.sub(r"^\d+\.\s*", "", l).strip() for l in note.splitlines()[1:]]
    items = [i for i in items if i and i != "---"]
    head = "译者说明" if cjk else "Translator's note"
    out.append(r"\begin{transbox}[" + head + r"]\begin{enumerate}[leftmargin=*,noitemsep]"
               + "".join(r"\item " + inline(i) for i in items) + r"\end{enumerate}\end{transbox}")
    left = "原文" if cjk else "Original"
    right = ("译文 · " if cjk else "Translation · ") + s.target_lang
    out.append(r"\begin{paracol}{2}")
    out.append(r"{\small\bfseries\color{gray} " + left + r"\par}\switchcolumn{\small\bfseries\color{gray} "
               + inline(right) + r"\par}\switchcolumn*\pairsep")
    tb = getattr(D, "_title_block", None)
    for b in D.blocks:
        if b is tb:
            continue
        if b.kind == "figure" and b.figure is not None and getattr(b.figure, "equation", False):
            # not translated: one copy across both columns
            out.append(r"\end{paracol}\begin{center}\includegraphics[max width=\textwidth]{"
                       + b.figure.orig_path + r"}\end{center}\begin{paracol}{2}")
            continue
        a, t = _cell(b, False, s), _cell(b, True, s)
        if not (a or t):
            continue
        out.append(a + "\n" + r"\switchcolumn" + "\n" + t + "\n" + r"\switchcolumn*\pairsep")
    out.append(r"\end{paracol}")
    out.append(r"\end{document}")
    return "\n".join(out)


def build_bilingual_pdf(D, s, out_dir: Path, stem: str, model: str, failed: int, log=print) -> Path | None:
    cjk = s.target_lang in CJK_TARGETS
    tex = out_dir / f"{stem}{'_对照' if cjk else '_bilingual'}.tex"
    tex.write_text(bilingual_tex(D, s, model, failed), encoding="utf-8")
    from .latex import compile_tex
    return compile_tex(tex, log, "bilingual PDF")
