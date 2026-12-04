"""Document → Markdown (translation, optional bilingual layout, extracted source)."""
from __future__ import annotations

import datetime as dt
import re
from pathlib import Path

from .models import Block, Document
from .translator import CJK_TARGETS

BULLET_STRIP = re.compile(r"^\s*([•▪●◦‣■□➢►\-–—*+])\s+")


def _cell(s: str) -> str:
    return (s or "").replace("|", "\\|").replace("\n", " ").strip()


def _table_md(rows: list[list[str]]) -> str:
    if not rows:
        return ""
    n = max(len(r) for r in rows)
    rows = [r + [""] * (n - len(r)) for r in rows]
    out = ["| " + " | ".join(_cell(c) for c in rows[0]) + " |",
           "|" + "|".join(["---"] * n) + "|"]
    out += ["| " + " | ".join(_cell(c) for c in r) + " |" for r in rows[1:]]
    return "\n".join(out)


def _list_item(t: str) -> str:
    t = t.strip()
    if re.match(r"^\(?\d{1,2}[.)]\s", t):
        return t
    return "- " + BULLET_STRIP.sub("", t)


def translators_note(D: Document, s, model: str, failed: int) -> str:
    cjk = s.target_lang in CJK_TARGETS
    nfig = sum(1 for b in D.blocks if b.kind == "figure" and not getattr(b.figure, "equation", False))
    neq = sum(1 for b in D.blocks if b.kind == "figure" and getattr(b.figure, "equation", False))
    if cjk:
        items = [
            f"本译文由 DocTranslator 调用 `{model}` 自动翻译生成（{dt.date.today():%Y-%m-%d}），未经人工校对，引用前请核对原文。",
        ]
        if s.bracket_terms:
            items.append("术语标注：专业术语、人名、机构名首次出现时以全角括号附原文，此后仅用译名。")
        scope = "正文、标题、图表标题、表格"
        scope += "及图中文字" if s.translate_figures else ""
        scope += "已翻译；脚注/尾注" + ("已翻译" if s.translate_notes else "保留原文") + ("；参考文献保留原文。" if getattr(s, "keep_references", True) else "；参考文献已翻译。")
        items.append("翻译范围：" + scope)
        nslide = sum(1 for b in D.blocks if b.kind == "figure" and b.figure and b.figure.slide)
        if nslide:
            items.append(f"幻灯片版式：原文为幻灯片（共 {nslide} 页）。每页保留原版式，译文直接排入页面图片；"
                         "图片下方另列该页标题与主要文字的译文，便于阅读和检索。")
        elif nfig and s.translate_figures:
            items.append("图表：图中文字已替换为译文" + ("，图下附原文—译文对照" if s.figure_legend else "")
                         + "；未改动的原图另存于 `images/` 目录（文件名以 `_orig` 结尾）。")
        if neq:
            items.append(f"公式：原文中的 {neq} 个独立公式以图片形式保留，未作翻译；行内公式保持原样。")
        if D.warnings or failed:
            w = "；".join(D.warnings[:8])
            if failed:
                w += f"{'；' if w else ''}{failed} 个片段翻译失败，已保留原文"
            items.append("来源质量：" + w + "。")
        head = "**译者说明**"
    else:
        items = [f"Machine translation produced by DocTranslator with `{model}` on {dt.date.today():%Y-%m-%d}; "
                 "not reviewed by a human translator."]
        if D.warnings or failed:
            items.append("Source issues: " + "; ".join(D.warnings[:8])
                         + (f"; {failed} segments failed and were left untranslated" if failed else ""))
        head = "**Translator's note**"
    return head + "\n\n" + "\n".join(f"{i}. {t}" for i, t in enumerate(items, 1)) + "\n\n---\n"


def render(D: Document, s, model: str, failed: int, mode: str = "target") -> str:
    """mode: target | source. Layout B (interleaved) applies to target mode."""
    tgt = mode == "target"
    bilingual = tgt and s.layout == "B"
    cjk = s.target_lang in CJK_TARGETS
    out: list[str] = []
    title = (getattr(D, "title_zh", None) or D.title) if tgt else D.title
    out.append(f"# {title}\n")
    out.append(f"> {'原文' if cjk and tgt else 'Source'}：{Path(D.source_path).name}"
               + (f" — {D.title}" if tgt and title != D.title else "") + "\n")
    if tgt:
        out.append(translators_note(D, s, model, failed))

    def T(b: Block) -> str:
        return (b.zh if (tgt and b.zh) else b.text) or ""

    for b in D.blocks:
        k = b.kind
        if k == "heading":
            h = "#" * min(b.level + 1, 6)
            if bilingual and b.zh and b.zh != b.text:
                out.append(f"{h} {b.zh}\n\n<small>{b.text}</small>\n")
            else:
                out.append(f"{h} {T(b)}\n")
        elif k in ("para", "note"):
            if bilingual and b.zh and b.zh != b.text:
                out.append(f"> {b.text}\n\n{b.zh}\n")
            else:
                out.append(T(b) + "\n")
        elif k == "list":
            if bilingual and b.zh and b.zh != b.text:
                out.append(f"> {b.text}\n\n{_list_item(b.zh)}\n")
            else:
                out.append(_list_item(T(b)) + "\n")
        elif k == "quote":
            out.append("> " + T(b) + "\n")
        elif k == "code":
            out.append(b.text + "\n")
        elif k == "table":
            if b.caption:
                out.append(f"**{T(b.caption)}**\n")
            rows = b.zh_rows if (tgt and b.zh_rows) else b.rows
            out.append(_table_md(rows or []) + "\n")
        elif k == "figure" and b.figure and getattr(b.figure, "equation", False):
            out.append(f"![equation]({b.figure.orig_path})\n")
        elif k == "figure" and b.figure and b.figure.slide:
            out.extend(_slide_md(b.figure, tgt, bilingual, cjk))
        elif k == "figure" and b.figure:
            f = b.figure
            path = (f.out_path or f.orig_path) if tgt else f.orig_path
            cap = T(f.caption) if f.caption else ""
            alt = re.sub(r"[\[\]*]", "", cap)[:80] or f.name
            out.append(f"![{alt}]({path})\n")
            if cap:
                out.append(f"**{cap}**\n")
            if tgt and s.figure_legend:
                pairs = []
                for l in f.labels:
                    if l.translate and l.zh and l.zh.strip() and l.zh.strip() != l.text.strip():
                        p = f"{l.text.strip()} → {l.zh.strip()}"
                        if p not in pairs:
                            pairs.append(p)
                if pairs:
                    lab = "图中文字" if cjk else "Figure text"
                    out.append(f"> {lab}：" + "；".join(pairs[:80]) + "\n")
            if f.note.strip():
                out.append(f"> 注：{f.note.strip()}\n")
        elif k == "scanned":
            out.append(f"![page {b.page + 1}](images/{Path(b.image_path).name})\n")
            out.append(f"> {'（扫描页，未能识别文字）' if cjk else '(scanned page, not transcribed)'}\n")
    return "\n".join(out).rstrip() + "\n"


def _slide_md(f, tgt: bool, bilingual: bool, cjk: bool) -> list[str]:
    """One slide: heading (slide title), the translated slide image, then its main text."""
    def zh(lab):
        return (lab.zh if (tgt and lab.zh) else lab.text).strip()

    no = (f.page or 0) + 1
    out = []
    title = " ".join(zh(f.labels[i]) for i in f.title_idx).strip()
    fallback = (f"第 {no} 页" if cjk else f"Slide {no}") if tgt else f"Slide {no}"
    out.append(f"## {title or fallback}\n")
    path = (f.out_path or f.orig_path) if tgt else f.orig_path
    out.append(f"![Slide {no}]({path})\n")
    for i in f.text_idx:
        lab = f.labels[i]
        if bilingual and lab.zh and lab.zh.strip() != lab.text.strip():
            out.append(f"> {lab.text.strip()}\n\n{lab.zh.strip()}\n")
        else:
            out.append(zh(lab) + "\n")
    if f.note.strip():
        out.append(f"> 注：{f.note.strip()}\n")
    return out


def write_outputs(D: Document, s, out_dir: Path, model: str, failed: int) -> tuple[Path, Path]:
    stem = re.sub(r"[\\/:*?\"<>|]+", "_", Path(D.source_path).stem)[:80]
    suffix = "_译文" if s.target_lang in CJK_TARGETS else "_translated"
    md = out_dir / f"{stem}{suffix}.md"
    md.write_text(render(D, s, model, failed, "target"), encoding="utf-8")
    src = out_dir / f"{stem}_source.md"
    src.write_text(render(D, s, model, failed, "source"), encoding="utf-8")
    return md, src
