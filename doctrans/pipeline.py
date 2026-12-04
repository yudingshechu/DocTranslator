"""End-to-end: extract → (OCR / transcribe) → translate → repaint figures → write → PDF."""
from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Callable

from . import figures
from .extract_md import parse_markdown
from .extract_pdf import label_needs_translation
from .llm import LLM, LLMError
from .models import Block, Document, Label
from .translator import CJK_TARGETS, Seg, Translator, dedupe_brackets
from .writer import write_outputs

SUPPORTED = {".pdf": "pdf", ".epub": "epub", ".md": "md", ".markdown": "md", ".txt": "md",
             ".html": "html", ".htm": "html", ".xhtml": "html"}
REF_HEAD = re.compile(
    r"^\W*(references|reference list|list of references|bibliography|select(ed)? bibliography|"
    r"works cited|literature( cited)?|sources|sources and literature|further reading|"
    r"literatur|literaturverzeichnis|literaturhinweise|quellen|quellenverzeichnis|quellen und literatur|"
    r"referenzen|bibliographie|références|références bibliographiques|bibliografía|bibliografia|"
    r"references and notes|notes and references|literature cited|references cited|works consulted|"
    r"bibliography and notes|sources and notes|cited literature|"
    r"参考文献|引用文献|参考書目|参考书目|参考资料|参考資料|引用・参考文献|文献|文獻|主要参考文献)\W*$", re.I)
# A reference entry: "12. Xie, Y., Mei, Q. … (2023)." / "[3] A. Smith, J. Econ. Hist. 69, 685 (2009)."
_REF_ENTRY = re.compile(r"^\s*(\[\d{1,3}\]|\d{1,3}\.)\s+\S.*\b(1[89]|20)\d{2}[a-z]?\b", re.S)
_INITIALS = re.compile(r"\b[A-Z]\.\s?(-?[A-Z]\.\s?)?")


def output_dir_for(input_path: str, settings) -> Path:
    if settings.output_dir:
        return Path(settings.output_dir)
    p = Path(input_path)
    return p.parent / f"{p.stem[:60]}_translated"


def extract(input_path: str, settings, out_dir: Path, log) -> Document:
    kind = SUPPORTED.get(Path(input_path).suffix.lower())
    if kind == "pdf":
        from .extract_pdf import extract_pdf
        return extract_pdf(input_path, settings, out_dir, log)
    if kind == "epub":
        from .extract_html import extract_epub
        return extract_epub(input_path, settings, out_dir, log)
    if kind == "html":
        from .extract_html import extract_html
        return extract_html(input_path, settings, out_dir, log)
    if kind == "md":
        from .extract_md import extract_md
        return extract_md(input_path, settings, out_dir, log)
    raise ValueError(f"Unsupported file type: {Path(input_path).suffix} (supported: {', '.join(SUPPORTED)})")


def estimate(input_path: str, settings, log=print) -> dict:
    """Extract only and report the amount of text (for a cost estimate before paying)."""
    out_dir = output_dir_for(input_path, settings)
    out_dir.mkdir(parents=True, exist_ok=True)
    D = extract(input_path, settings, out_dir, log)
    _mark_untranslated(D, settings)
    segs = _collect(D, settings)
    chars = sum(len(s.text) for s in segs)
    labels = sum(1 for s in segs if s.kind == "label")
    figs = sum(1 for b in D.blocks if b.kind == "figure")
    # Rough: Latin ≈ 4 chars/token in, CJK out ≈ 1.2 tokens per source word-ish.
    from .translator import system_prompt
    from .budget import est_tokens, make_plan
    sys_t = est_tokens(system_prompt(settings))
    plan = make_plan(settings)
    reqs = max(1, -(-chars // plan.body_chars))
    tin = int(chars / 3.3) + (sys_t + 300) * reqs
    tout = int(chars / 3.0)
    return {"blocks": len(D.blocks), "segments": len(segs), "characters": chars, "figures": figs,
            "figure_labels": labels, "approx_input_tokens": tin, "approx_output_tokens": tout,
            "warnings": D.warnings, "requests": reqs, "plan": plan.describe()}


def _is_ref_head(text: str) -> bool:
    return bool(REF_HEAD.match(re.sub(r"[*#\d.\s]+", " ", text).strip()))


def _mark_untranslated(D: Document, s) -> None:
    keep_refs = getattr(s, "keep_references", True)
    in_refs, ref_level = False, 0
    for b in D.blocks:
        if b.kind == "heading":
            if _is_ref_head(b.text):
                in_refs, ref_level = True, b.level
                continue
            if in_refs and b.level <= ref_level:
                in_refs = False
        elif b.kind == "para" and len(b.text) < 40 and _is_ref_head(b.text):
            in_refs, ref_level = True, 99         # "References" set as plain bold text
            continue
        # Slide decks: a slide titled "References" keeps its entries in the original.
        if keep_refs and b.kind == "figure" and b.figure and b.figure.slide and b.figure.title_idx:
            f = b.figure
            if _is_ref_head(" ".join(f.labels[i].text for i in f.title_idx)):
                for i, lab in enumerate(f.labels):
                    if i not in f.title_idx:
                        lab.translate = False
        if in_refs and keep_refs and b.kind in ("para", "list", "note"):
            b.translate = False
        if b.kind == "note" and not s.translate_notes:
            b.translate = False
        if b.kind == "code":
            b.translate = False
    # numbered reference lists without a recognised heading (Nature/Science style): a run of at
    # least four consecutive entries with a number, author initials and a year
    if keep_refs:
        run: list = []
        for b in D.blocks + [None]:
            if (b is not None and b.kind in ("para", "list", "note") and len(b.text or "") < 700
                    and _REF_ENTRY.match(b.text or "") and _INITIALS.search(b.text or "")):
                run.append(b)
                continue
            if len(run) >= 4:
                for x in run:
                    x.translate = False
            run = []


def _collect(D: Document, s) -> list[Seg]:
    segs: list[Seg] = []
    n = 0

    def body(obj: Block):
        nonlocal n
        if not obj.text.strip():
            return
        n += 1
        segs.append(Seg(id=f"B{n}", text=obj.text, kind="body",
                        setters=[lambda z, o=obj: setattr(o, "zh", z)]))

    short: dict[tuple[str, str], Seg] = {}

    def add_short(text, kind, group, ctx, setter, key=None):
        nonlocal n
        key = key or (group, text)
        if key in short:
            short[key].setters.append(setter)
            return
        n += 1
        sg = Seg(id=("L" if kind == "label" else "C") + str(n), text=text, kind=kind,
                 setters=[setter], ctx=ctx, group=group)
        short[key] = sg
        segs.append(sg)

    for b in D.blocks:
        if b.kind in ("heading", "para", "list", "quote", "note"):
            if b.translate:
                body(b)
            else:
                b.zh = b.text
        elif b.kind == "table":
            if b.caption:
                body(b.caption)
            b.zh_rows = [list(r) for r in (b.rows or [])]
            if s.translate_tables:
                ctx = b.caption.text if b.caption else ""
                for i, row in enumerate(b.rows or []):
                    for j, c in enumerate(row):
                        if c and label_needs_translation(c):
                            add_short(c, "cell", f"T{id(b)}", ctx,
                                      lambda z, b=b, i=i, j=j: b.zh_rows[i].__setitem__(j, z))
        elif b.kind == "figure" and b.figure:
            f = b.figure
            if f.caption:
                body(f.caption)
            if s.translate_figures or f.slide:
                ctx = f.caption.text if f.caption else ""
                if f.slide and f.title_idx:
                    ctx = " ".join(f.labels[i].text for i in f.title_idx)
                for lab in f.labels:
                    if lab.translate:
                        # Slides repeat headers, footers and category names on many pages:
                        # translate each distinct text once.
                        add_short(lab.text, "label", f.name, ctx,
                                  lambda z, lab=lab: setattr(lab, "zh", z),
                                  key=("slide", lab.text) if f.slide else None)
    return segs


def _transcribe_scanned(D: Document, s, log) -> None:
    scanned = [b for b in D.blocks if b.kind == "scanned"]
    if not scanned:
        return
    if not s.ocr_scanned or s.provider == "mock" or not (s.vision_model or s.provider == "anthropic"):
        log(f"{len(scanned)} scanned page(s) kept as images (no vision model configured)")
        return
    vllm = LLM(s, vision=True)
    log(f"Transcribing {len(scanned)} scanned page(s) with {vllm.model}…")
    new_blocks: list[Block] = []
    for b in D.blocks:
        if b.kind != "scanned":
            new_blocks.append(b)
            continue
        try:
            md = vllm.chat(
                "You transcribe document page images into clean Markdown.",
                "Transcribe all text on this page into Markdown, in the original language. Use #/## for "
                "headings, Markdown tables for tables, '- ' for lists, keep footnote numbers as superscripts "
                "(¹ ²). Drop running headers and page numbers. For a chart or picture write one line "
                "'[Figure: short description]'. Output only the Markdown.",
                images=[Path(b.image_path).read_bytes()],
                max_tokens=8000)
            parsed = [x for x in parse_markdown(md) if x.kind != "figure"]
            for x in parsed:
                x.page = b.page
            new_blocks.extend(parsed)
            D.warnings = [w for w in D.warnings if not w.startswith(f"Page {b.page + 1}:")]
            D.warnings.append(f"Page {b.page + 1}: scanned, transcribed by vision model")
        except LLMError as e:
            log(f"Page {b.page + 1}: transcription failed ({e})")
            new_blocks.append(b)
    D.blocks = new_blocks


def _ocr_figures(D: Document, s, log) -> None:
    if not s.translate_figures:
        return
    rasters = [b.figure for b in D.blocks if b.kind == "figure" and b.figure
               and b.figure.kind == "raster" and not b.figure.labels and b.figure.image_path
               and not getattr(b.figure, "equation", False)]
    if not rasters:
        return
    if figures.ocr_available():
        log(f"OCR on {len(rasters)} raster figure(s)…")
        for f in rasters:
            try:
                f.labels = figures.ocr_labels(f.image_path)
            except Exception as e:
                f.note += f" OCR failed ({e});"
        return
    if s.provider != "mock" and (s.vision_model or s.provider == "anthropic"):
        log("RapidOCR not installed – asking the vision model for figure text (legend only, no overlay)")
        vllm = LLM(s, vision=True)
        for f in rasters:
            try:
                txt = vllm.chat("You read text in images.",
                                "List every piece of text in this figure, one per line, exactly as written. "
                                "Output nothing else.",
                                images=[Path(f.image_path).read_bytes()], max_tokens=2000)
                f.labels = [Label(text=t.strip(), bbox=(0, 0, 0, 0), translate=True)
                            for t in txt.splitlines() if t.strip()]
            except LLMError as e:
                f.note += f" figure text not read ({e});"
    else:
        log("No OCR engine and no vision model: raster figures keep original text")


def run(input_path: str, settings, log: Callable = print,
        progress: Callable[[float, str], None] | None = None) -> dict:
    t0 = time.time()
    progress = progress or (lambda f, m="": None)
    out_dir = output_dir_for(input_path, settings)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "images").mkdir(exist_ok=True)
    log(f"Output folder: {out_dir}")

    progress(0.02, "Extracting…")
    D = extract(input_path, settings, out_dir, log)
    _transcribe_scanned(D, settings, log)
    _ocr_figures(D, settings, log)
    _mark_untranslated(D, settings)
    segs = _collect(D, settings)
    log(f"{len(segs)} segments ({sum(len(x.text) for x in segs):,} characters)")

    llm = LLM(settings)
    tr = Translator(settings, llm, out_dir / ".cache", log=log,
                    progress=lambda d, t, m="": progress(0.1 + 0.8 * d / max(t, 1), m))
    doc_text = "\n".join(x.text for x in segs if x.kind == "body")
    tr.build_terms(doc_text, out_dir)
    tr.run(segs)

    # Slide decks: the document title is the first slide's title.
    first_slide = next((b.figure for b in D.blocks if b.kind == "figure" and b.figure and b.figure.slide
                        and b.figure.title_idx), None)
    if first_slide and " ".join(first_slide.labels[i].text for i in first_slide.title_idx) == D.title:
        zh = " ".join((first_slide.labels[i].zh or first_slide.labels[i].text) for i in first_slide.title_idx)
        D.title_zh = zh  # type: ignore[attr-defined]

    # Title translation (first heading usually equals the title).
    first_h = next((b for b in D.blocks if b.kind == "heading" and b.zh), None)
    if first_h and re.sub(r"\W", "", first_h.text).lower() == re.sub(r"\W", "", D.title).lower():
        D.title_zh = first_h.zh  # type: ignore[attr-defined]
        D._title_block = first_h  # type: ignore[attr-defined]   # still drawn on page 1 in page-layout HTML
        D.blocks.remove(first_h)

    if settings.bracket_terms and settings.target_lang in CJK_TARGETS:
        order = []
        for b in D.blocks:
            if b.kind in ("para", "list", "quote", "heading") and b.translate:
                order.append((b, b.zh))
            elif b.kind == "figure" and b.figure and b.figure.caption:
                order.append((b.figure.caption, b.figure.caption.zh))
            elif b.kind == "table" and b.caption:
                order.append((b.caption, b.caption.zh))
        dedupe_brackets(order, lambda o, v: setattr(o, "zh", v))

    progress(0.92, "Rendering figures…")
    pdf_src = input_path if D.source_format == "pdf" else None
    for b in D.blocks:
        if b.kind == "figure" and b.figure:
            f = b.figure
            if settings.translate_figures:
                # labels read by a vision model have no box: legend only, no overlay
                if any(l.bbox != (0, 0, 0, 0) for l in f.labels):
                    figures.render_figure(f, pdf_src, out_dir, settings.figure_dpi)
                else:
                    f.out_path = f.orig_path
            else:
                f.out_path = f.orig_path

    md, src_md = write_outputs(D, settings, out_dir, llm.model, len(tr.failed))
    log(f"Wrote {md.name}")
    pdf = None
    if settings.build_pdf:
        progress(0.95, "Compiling PDF…")
        from .latex import build_pdf
        pdf = build_pdf(md, log)
        if pdf:
            log(f"Wrote {pdf.name}")
    pdf_bi = None
    if settings.build_pdf and (getattr(settings, "pdf_bilingual", False) or settings.layout == "B"):
        progress(0.96, "Compiling bilingual PDF…")
        from .bilingual_pdf import build_bilingual_pdf
        pdf_bi = build_bilingual_pdf(D, settings, out_dir, md.name[: -len(md.suffix)].rsplit("_", 1)[0],
                                     llm.model, len(tr.failed), log)
        if pdf_bi:
            log(f"Wrote {pdf_bi.name}")
    htmls = []
    if getattr(settings, "html_translation", False) or getattr(settings, "html_bilingual", False):
        progress(0.97, "Writing HTML…")
        from .html_out import write_html
        htmls = write_html(D, settings, out_dir, md.name[: -len(md.suffix)].rsplit("_", 1)[0],
                           llm.model, len(tr.failed), log)
    report = {
        "input": str(input_path), "output_dir": str(out_dir), "markdown": str(md),
        "source_markdown": str(src_md), "pdf": str(pdf) if pdf else None,
        "html": [str(h) for h in htmls],
        "pdf_bilingual": str(pdf_bi) if pdf_bi else None,
        "segments": len(segs), "failed_segments": len(tr.failed), "usage": llm.usage,
        "seconds": round(time.time() - t0, 1), "warnings": D.warnings,
    }
    (out_dir / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    progress(1.0, "Done")
    log(f"Done in {report['seconds']}s – tokens in/out: {llm.usage['input']:,}/{llm.usage['output']:,}")
    return report
