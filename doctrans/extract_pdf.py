"""PDF → Document.

Handles: running headers/footers, two-column reading order, headings by font size,
footnotes, superscript note markers, hyphenation, paragraphs split across pages,
ruled tables (→ Markdown), vector charts and raster images (→ figures with labels),
scanned pages (→ rendered page for vision-model transcription).
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import pymupdf

from .models import Block, Document, Figure, Label

_CAP_WORDS = (r"abbildung|abb\.|figure|fig\.|tabelle|tab\.|table|chart|exhibit|grafik|schaubild|"
              r"übersicht|graphique|tableau|map|karte|box|kasten|panel|图|表")
CAPTION_RE = re.compile(r"^\s*(?i:" + _CAP_WORDS + r")\s*[\-–]?\s*(\d|[IVX]+\b|[A-Z]\b)")
TABLE_CAPTION_RE = re.compile(r"^\s*(?i:tabelle|tab\.|table|tableau|表)\s*[\-–]?\s*(\d|[IVX]+\b|[A-Z]\b)")
NOTE_PREFIX_RE = re.compile(
    r"^\s*(Quelle|Quellen|Source|Sources|Note|Notes|Anmerkung|Anmerkungen|Hinweis|Lesehilfe|"
    r"Lesebeispiel|Data|Daten:|资料来源|注[:：])", re.I)
NUMERIC_RE = re.compile(r"^[\s\d.,%‰+\-–—−/:;()\[\]€$£¥°×x*·'’]*$")
SUP = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")
TERMINAL = tuple('.!?;"»”’…。！？')
BULLET_RE = re.compile(r"^\s*([•▪●◦‣■□➢►]|\(?\d{1,2}[.)]|\(?[a-z]\))\s+")
DASH_BULLET_RE = re.compile(r"^\s*[\-–—]\s+")
KEEP_HYPHEN_NEXT = {"und", "oder", "bzw.", "sowie", "and", "or", "bis", "als", "wie"}


def label_needs_translation(text: str) -> bool:
    t = text.strip()
    if not t or NUMERIC_RE.match(t):
        return False
    letters = sum(ch.isalpha() for ch in t)
    if letters < 2:
        return False
    # Pure years/quarters/months like "2010", "Q1", "2023Q4"
    if re.fullmatch(r"(Q[1-4]|[IVX]+|\d{4}(Q[1-4])?|[A-Z]\.?)", t):
        return False
    return True


# --------------------------------------------------------------------------- lines
@dataclass
class Line:
    text: str
    rect: pymupdf.Rect
    size: float
    bold: bool
    color: int
    dir: tuple
    raw_spans: list = field(default_factory=list)


def _is_bold(span) -> bool:
    f = span.get("font", "")
    return bool(span["flags"] & 16) or bool(re.search(r"Bold|Black|Heavy|Semibold|Demi", f))


def _is_italic(span) -> bool:
    return bool(span["flags"] & 2) or bool(re.search(r"Italic|Oblique", span.get("font", "")))


def _make_line(line: dict) -> Line | None:
    spans = [s for s in line["spans"] if s["text"]]
    if not spans or not "".join(s["text"] for s in spans).strip():
        return None
    size = Counter()
    for s in spans:
        size[round(s["size"], 1)] += len(s["text"].strip())
    dom = size.most_common(1)[0][0]
    bottom = max(s["bbox"][3] for s in spans)
    parts = []
    for s in spans:
        t = re.sub(r"[\x00-\x1f\x7f]", " ", s["text"])
        is_sup = (s["flags"] & 1) or (s["size"] < dom * 0.8 and s["bbox"][3] < bottom - dom * 0.2)
        if is_sup and re.fullmatch(r"\s*\d{1,3}\s*", t):
            parts.append((t.strip().translate(SUP), "sup"))
            continue
        style = ("b" if _is_bold(s) else "") + ("i" if _is_italic(s) else "")
        parts.append((t, style))
    text_chars = [s for s in spans if s["text"].strip()]
    bold = all(_is_bold(s) for s in text_chars)
    main = max(text_chars, key=lambda s: len(s["text"]))
    return Line(text="".join(p for p, _ in parts), rect=pymupdf.Rect(line["bbox"]), size=dom,
                bold=bold, color=main.get("color", 0), dir=tuple(round(v) for v in line["dir"]),
                raw_spans=parts)


def _styled_text(lines: list[Line], whole_bold: bool) -> str:
    """Join lines with hyphenation repair; keep inline bold/italic as Markdown."""
    out = ""
    for ln in lines:
        seg = ""
        for txt, style in ln.raw_spans:
            if style == "sup":
                seg += txt
                continue
            core = txt.strip()
            if not core:
                seg += txt
                continue
            lead = txt[: len(txt) - len(txt.lstrip())]
            trail = txt[len(txt.rstrip()):]
            if "b" in style and not whole_bold:
                core = f"**{core}**"
            elif "i" in style and "b" not in style:
                core = f"*{core}*"
            seg += lead + core + trail
        next_soft = seg.rstrip().rstrip("*").endswith("\xad")   # soft hyphen at line end
        seg = seg.replace("\xad", "").strip()
        seg = re.sub(r"\*\*\s*\*\*", " ", seg)
        if not out:
            out = seg
            soft = next_soft
            continue
        nxt_word = seg.split(" ", 1)[0]
        if soft:
            out = out.rstrip() + seg
        elif (out.endswith("-") and len(out) > 1 and out[-2].isalpha() and seg[:1].islower()
                and nxt_word not in KEEP_HYPHEN_NEXT):
            out = out[:-1] + seg
        elif re.search(r"[　-鿿]$", out) and re.match(r"[　-鿿]", seg):
            out += seg
        else:
            out = out.rstrip() + " " + seg
        soft = next_soft
    out = re.sub(r"\*\*(\s*)\*\*", r"\1", out)      # adjacent bold runs
    out = re.sub(r"(?<!\*)\*(\s*)\*(?!\*)", r"\1", out)  # adjacent italic runs
    return re.sub(r"[ \t]{2,}", " ", out).strip()


# --------------------------------------------------------------------------- helpers
def parse_pages(spec: str, n: int) -> list[int]:
    if not spec or not spec.strip():
        return list(range(n))
    out: list[int] = []
    for part in spec.replace(" ", "").split(","):
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            a = int(a) if a else 1
            b = int(b) if b else n
            out.extend(range(a - 1, min(b, n)))
        else:
            if 1 <= int(part) <= n:
                out.append(int(part) - 1)
    return sorted(set(out))


def _hf_key(text: str) -> str:
    t = re.sub(r"[\x00-\x1f\x7f]", " ", text)          # some stamps pad with control characters
    return re.sub(r"\s+", " ", re.sub(r"\d+", "#", t.strip().lower()))


def _header_footer_keys(doc, pages) -> set[str]:
    cnt = Counter()
    for pno in pages:
        page = doc[pno]
        h = page.rect.height
        seen = set()
        for b in page.get_text("dict")["blocks"]:
            if b["type"] != 0:
                continue
            for l in b["lines"]:
                y0, y1 = l["bbox"][1], l["bbox"][3]
                if y1 < h * 0.09 or y0 > h * 0.88:
                    t = "".join(s["text"] for s in l["spans"]).strip()
                    if t:
                        seen.add(_hf_key(t))
        cnt.update(seen)
    need = max(2, int(0.25 * len(pages)))
    keys = {k for k, c in cnt.items() if c >= need}
    keys.add("#")
    return keys


def _repeated_images(doc, pages) -> set[int]:
    cnt = Counter()
    for pno in pages:
        cnt.update({img[0] for img in doc[pno].get_images(full=True)})
    need = max(2, int(0.3 * len(pages)))
    return {x for x, c in cnt.items() if c >= need}


def _body_size(doc, pages) -> float:
    cnt = Counter()
    for pno in pages[:80]:
        for b in doc[pno].get_text("dict")["blocks"]:
            if b["type"] != 0:
                continue
            for l in b["lines"]:
                for s in l["spans"]:
                    cnt[round(s["size"] * 2) / 2] += len(s["text"].strip())
    return cnt.most_common(1)[0][0] if cnt else 10.0


def _rotation(d: tuple) -> int:
    return {(1, 0): 0, (0, -1): 90, (-1, 0): 180, (0, 1): 270}.get(d, 0)


# --------------------------------------------------------------------------- figures
def _drawing_kind(drawings, rect) -> tuple[int, bool]:
    """(#path items inside rect, has curves/diagonals = looks like a chart)."""
    n, chart = 0, False
    for d in drawings:
        r = pymupdf.Rect(d["rect"])
        c = pymupdf.Point((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2)
        if not (rect + (-1, -1, 1, 1)).contains(c):
            continue
        for it in d["items"]:
            n += 1
            if it[0] == "c" or it[0] == "qu":
                chart = True
            elif it[0] == "l":
                p, q = it[1], it[2]
                if abs(p.x - q.x) > 0.5 and abs(p.y - q.y) > 0.5:
                    chart = True
        if d.get("fill") is not None and d["type"] in ("f", "fs") and r.width < rect.width * 0.5:
            # filled shapes such as bars, pie slices, markers
            if not (r.height < 1.5 or r.width < 1.5):
                chart = chart or (r.height > 3 and r.width > 3 and n > 6)
    return n, chart


def _block_lines(b) -> list[Line]:
    out = []
    for l in b["lines"]:
        ln = _make_line(l)
        if ln:
            out.append(ln)
    return out


def _block_text_plain(lines: list[Line]) -> str:
    return " ".join(l.text.strip() for l in lines)


def _is_prose(lines: list[Line], body: float) -> bool:
    if not lines:
        return False
    joined = "".join(l.text for l in lines)
    nonspace = [ch for ch in joined if not ch.isspace()]
    if sum(ch.isalpha() for ch in nonspace) < 0.5 * max(1, len(nonspace)):
        return False          # axis ticks, number rows
    longest = max(len(l.text) for l in lines)
    avg = sum(len(l.text) for l in lines) / len(lines)
    if longest >= 75:
        return True
    if len(lines) >= 3 and avg >= 30 and abs(lines[0].size - body) <= 0.6:
        return True
    if len(lines) <= 2 and avg >= 40 and lines[0].size >= body * 0.97:
        return True
    return False


def _labels_from_block(lines: list[Line]) -> list[Label]:
    """One overlay label per text line; the block's common alignment is kept for each line.

    Lines that are wrapped parts of one sentence are joined afterwards by
    _merge_wrapped_labels – stacked items (axis categories, legend entries) stay separate so
    each translation stays next to its bar, row or marker.
    """
    align = "left"
    if len(lines) > 1 and all(l.dir == (1, 0) for l in lines):
        x0s = [l.rect.x0 for l in lines]
        x1s = [l.rect.x1 for l in lines]
        cx = [(l.rect.x0 + l.rect.x1) / 2 for l in lines]
        if max(cx) - min(cx) < 3 and max(x0s) - min(x0s) > 3:
            align = "center"
        elif max(x1s) - min(x1s) < 2 and max(x0s) - min(x0s) > 3:
            align = "right"
    out: list[Label] = []
    # A small stacked block (2–3 lines) is usually one phrase wrapped in a narrow box
    # ("Anzahl / Unternehmen", "Beschäftigte / (in Tausend)") – keep it as one label, unless
    # every line is a complete item of its own ("パキスタン(30)", "Total 45 %").
    if 2 <= len(lines) <= 3 and all(l.dir == (1, 0) for l in lines) \
            and len({round(l.size) for l in lines}) == 1 \
            and all(-0.3 * a.size <= b.rect.y0 - a.rect.y1 < a.size * 0.9
                    and min(a.rect.x1, b.rect.x1) - max(a.rect.x0, b.rect.x0) > 0
                    for a, b in zip(lines, lines[1:])) \
            and not all(_COMPLETE_ITEM.search(l.text.strip()) for l in lines) \
            and not any(_LABEL_BULLET.match(l.text) for l in lines[1:]):
        r = pymupdf.Rect(lines[0].rect)
        for l in lines[1:]:
            r |= l.rect
        text = _styled_text(lines, True).replace("**", "")
        return [Label(text=text, bbox=tuple(r), size=lines[0].size, color=lines[0].color,
                      bold=all(l.bold for l in lines), align=align, rotate=_rotation(lines[0].dir),
                      translate=label_needs_translation(text))]
    for ln in lines:
        text = ln.text.strip()
        out.append(Label(text=text, bbox=tuple(ln.rect), size=ln.size, color=ln.color,
                         bold=ln.bold, align=align, rotate=_rotation(ln.dir),
                         translate=label_needs_translation(text)))
    return out


# A line that is a finished item on its own: ends with a count/number/percentage or a colon.
_COMPLETE_ITEM = re.compile(r"(\(\s*[\d.,]+\s*\)|（\s*[\d.,]+\s*）|\d[\d.,]*\s*[%％]?|[:：])$")


# Starts of a new item: bullets, "1．", "(2)", "a)", circled and Roman numerals.
_LABEL_BULLET = re.compile(r"^\s*([•▪●◦‣■□➢►◼◆◇❖※・]|\(?\d{1,2}[)．、]|\d{1,2}\.(?!\d)|\(\w\)|[①-⑳]|"
                           r"[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩⅪⅫ]|[（(]注)")
_CJK_END = re.compile(r"[\u3000-\u30ff\u3400-\u9fff\uff00-\uffef]$")
_CJK_START = re.compile(r"^[\u3000-\u30ff\u3400-\u9fff\uff00-\uffef]")


def _join_wrapped(a: str, b: str) -> str:
    a, b = a.rstrip(), b.lstrip()
    if _CJK_END.search(a) or _CJK_START.match(b):
        return a + b
    if a.endswith("-") and len(a) > 1 and a[-2].isalpha():
        if b.split(" ", 1)[0] in KEEP_HYPHEN_NEXT:      # "Finanz- und Versicherung…"
            return a + " " + b
        if b[:1].islower():
            return a[:-1] + b
        return a + b                                   # "Nord-" + "Ostsee" → "Nord-Ostsee"
    return a + " " + b


def _merge_wrapped_labels(labels: list[Label]) -> list[Label]:
    """Join figure/slide labels that are wrapped lines of one sentence or paragraph.

    Translating each line separately cuts sentences in half (and weaker models then shift
    text between neighbouring labels). Only clear wraps are joined: same style, next line
    directly below and aligned like the line above, the line above reaching the right edge
    of its text column (so the text really ran out of room) and not ending a sentence, the
    line below not starting a new item. Lists, table cells, axis categories and legend
    entries have ragged right edges or start new items, so they stay separate.
    """
    labs = sorted(labels, key=lambda l: (l.bbox[1], l.bbox[0]))
    # right edge of the text column each line belongs to (same size, same left edge, nearby)
    col_right = []
    for l in labs:
        s = l.size
        edge = max((o.bbox[2] for o in labs
                    if o.rotate == 0 and abs(o.size - s) <= 0.35 and abs(o.bbox[0] - l.bbox[0]) <= 2.5 * s
                    and abs(o.bbox[1] - l.bbox[1]) <= 12 * s), default=l.bbox[2])
        col_right.append(edge)
    out: list[Label] = []
    last_x1: dict[int, float] = {}      # id(merged label) -> right edge of its last line
    last_edge: dict[int, float] = {}
    for lab, edge in zip(labs, col_right):
        joined = False
        if lab.rotate == 0 and not _LABEL_BULLET.match(lab.text):
            for prev in reversed(out):            # all candidates: dense slides interleave many labels
                if prev.rotate != 0 or abs(prev.size - lab.size) > 0.35 or prev.color != lab.color:
                    continue
                sz = prev.size
                gap = lab.bbox[1] - prev.bbox[3]
                if not (-0.3 * sz <= gap <= 0.8 * sz):
                    continue
                px1 = last_x1.get(id(prev), prev.bbox[2])
                if prev.align == "right" or lab.align == "right":
                    continue                           # right-aligned stacks are axis categories
                if prev.align == "center" and lab.align == "center":
                    pcx = (prev.bbox[0] + prev.bbox[2]) / 2
                    if abs(pcx - (lab.bbox[0] + lab.bbox[2]) / 2) > 3:
                        continue
                else:
                    if not (prev.bbox[0] - 0.6 * sz <= lab.bbox[0] <= prev.bbox[0] + 2.2 * sz):
                        continue
                    # Left edges differ: only a hanging indent after a bullet/number is a wrap.
                    # (Right-aligned stacks such as "ASEAN(1,368)" / "ベトナム(409)" share the
                    # right edge but not the left one.)
                    if abs(lab.bbox[0] - prev.bbox[0]) > 1.5 and not _LABEL_BULLET.match(prev.text):
                        continue
                    # a wrapped line is a real line of text, not a short category name
                    upper = pymupdf.Rect(prev.bbox).width if id(prev) not in last_x1 else 99 * sz
                    if upper < 12 * sz and len(prev.text) < 18:
                        continue
                    right = max(edge, last_edge.get(id(prev), edge))
                    if right - px1 > 2.5 * sz:          # line above did not run out of room
                        continue
                    if lab.bbox[2] > px1 + 2 * sz:      # line below much longer: not a wrap
                        continue
                if len(prev.text) < 12 or prev.text.rstrip().endswith(TERMINAL + (":", "：")):
                    continue
                if not _CJK_END.search(prev.text.rstrip()) and not _CJK_START.match(lab.text):
                    # Latin script: legend entries are short noun phrases; running text has
                    # several words, or visibly continues (comma/hyphen, lowercase next line).
                    upper_line = prev.text.rstrip()
                    if not (len(upper_line.split()) >= 4 or upper_line.endswith((",", "-", "–", "(", "/"))
                            or lab.text.lstrip()[:1].islower()):
                        continue
                prev.text = _join_wrapped(prev.text, lab.text)
                prev.bbox = tuple(pymupdf.Rect(prev.bbox) | pymupdf.Rect(lab.bbox))
                prev.bold = prev.bold and lab.bold
                prev.translate = label_needs_translation(prev.text)
                last_x1[id(prev)] = lab.bbox[2]
                last_edge[id(prev)] = max(edge, last_edge.get(id(prev), edge))
                joined = True
                break
        if not joined:
            out.append(lab)
            last_edge[id(lab)] = edge
    return out


def _is_slide_deck(doc, pages, mode: str) -> bool:
    if mode == "slides":
        return True
    if mode == "document" or not pages:
        return False
    land = sum(1 for p in pages if doc[p].rect.width >= 1.2 * doc[p].rect.height)
    return len(pages) >= 2 and land >= 0.6 * len(pages)


def _slide_figure(page, pno: int, tblocks, hf: set[str], settings, img_dir: Path) -> Figure:
    """Slide mode: the whole page is one figure; all its text becomes overlay labels."""
    W, H = page.rect.width, page.rect.height
    labels: list[Label] = []
    footer: set[int] = set()
    for r, ls in tblocks:
        labels.extend(_labels_from_block(ls))
    labels = _merge_wrapped_labels(labels)
    for i, l in enumerate(labels):
        y0, y1 = l.bbox[1], l.bbox[3]
        if (y1 < H * 0.09 or y0 > H * 0.88) and _hf_key(l.text) in hf:
            footer.add(i)
    name = f"p{pno + 1:03d}_slide"
    orig = img_dir / f"{name}_orig.png"
    page.get_pixmap(dpi=min(settings.figure_dpi, 150)).save(str(orig))   # whole page: 150 dpi is sharp
    fig = Figure(kind="vector", name=name, page=pno, rect=tuple(page.rect), image_path=str(orig),
                 labels=labels, orig_path=f"images/{orig.name}", slide=True)
    # Title: the largest translatable text in the upper part of the slide.
    ok = [i for i, l in enumerate(labels) if l.translate and i not in footer and len(l.text.strip()) >= 2]
    cand = [i for i in ok if labels[i].bbox[1] < H * 0.32]
    sizes = sorted(l.size for l in labels) or [10]
    if not cand and ok:                       # cover slide: big title lower on the page
        big = max(ok, key=lambda i: labels[i].size)
        if labels[big].size >= 1.4 * sizes[len(sizes) // 2]:
            cand = [big]
    if cand:
        top = max(labels[i].size for i in cand)
        big = sorted((i for i in cand if labels[i].size >= top * 0.8),
                     key=lambda i: (labels[i].bbox[1], labels[i].bbox[0]))
        # the title is the first such line plus lines directly below it (2-line titles), not
        # every large text on the slide (tables of contents, section lists)
        chosen = [big[0]]
        for i in big[1:]:
            last = labels[chosen[-1]]
            if labels[i].bbox[1] - last.bbox[3] <= 0.8 * top and len(chosen) < 3:
                chosen.append(i)
        fig.title_idx = chosen
    # Readable text under the slide image: sentences and paragraphs, not chart/table cells.
    def sentence_like(t: str) -> bool:
        t = t.strip()
        n = len(re.sub(r"\s", "", t))
        return n >= 20 and (n >= 40 or t.endswith(TERMINAL) or bool(_LABEL_BULLET.match(t))
                            or t.startswith(("（注", "(注", "注", "Note", "Source", "出所", "出典")))

    txt = [i for i, l in enumerate(labels)
           if l.translate and i not in footer and i not in fig.title_idx
           and sentence_like(l.text) and l.size >= 7]
    tmp = [Block(kind="para", text=str(i), bbox=labels[i].bbox) for i in txt]
    fig.text_idx = [int(b.text) for b in _reading_order(tmp, W)]
    return fig


def _text_trace(page) -> list[tuple[pymupdf.Rect, int, bool]]:
    """(span box, characters, invisible?) for every text span. OCR layers over scans are drawn
    with render mode 3 (invisible): the visible words are pixels of the page image."""
    out = []
    try:
        for sp in page.get_texttrace():
            n = len(sp.get("chars", ()))
            if n:
                out.append((pymupdf.Rect(sp["bbox"]), n, sp.get("type", 0) == 3 or sp.get("opacity", 1) == 0))
    except Exception:
        pass
    return out


def _invisible_share(trace, rect: pymupdf.Rect | None = None) -> float:
    tot = inv = 0
    for r, n, invisible in trace:
        if rect is not None and not rect.contains(pymupdf.Point((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2)):
            continue
        tot += n
        inv += n if invisible else 0
    return inv / tot if tot else 0.0


_OCR_SECTION = re.compile(r"^\s*\d{1,2}(\.\d{1,2})*\.?\s+[A-Z][^.]{2,85}$")
_OCR_NOTE = re.compile(r"^\s*(\d{1,3}|\*{1,3}|[†‡§])\s*[A-Z(“\"]")


def _ocr_normalise(tblocks, body: float, H: float):
    """OCR layers guess a font size per line (body lines vary ±15 %), which splits paragraphs
    and invents headings. Snap sizes near the body size to it, re-join stacked lines, and join
    a numbered section heading with its short centred continuation line."""
    for r, ls in tblocks:
        # Footnote block (lower half, starts with a note marker): keep it together as small text.
        if r.y0 > H * 0.5 and _OCR_NOTE.match(ls[0].text) and \
                sorted(l.size for l in ls)[len(ls) // 2] < body * 1.1:
            for l in ls:
                l.size = round(body * 0.8, 1)
            continue
        # Decide per block, not per line: a body block keeps all its lines (also a short last
        # line such as "extreme." that OCR sized small); a footnote block stays small as a whole.
        sizes = sorted(l.size for l in ls)
        median = sizes[len(sizes) // 2]
        if body * 0.88 <= median < body * 1.5:          # only real titles are much larger
            for l in ls:
                if body * 0.7 <= l.size < body * 1.5:
                    l.size = body
    tblocks = _merge_line_blocks([(r, ls) for r, ls in tblocks])
    out = []
    for r, ls in tblocks:
        joined = False
        for k in range(len(out) - 1, max(-1, len(out) - 7), -1):   # blocks of the other column sort in between
            pr, pls = out[k]
            a, b = pls[-1], ls[0]
            if (len(pls) == 1 and len(ls) == 1 and _OCR_SECTION.match(a.text.strip())
                    and len(b.text.strip()) <= 40 and b.text.strip()[:1].isupper()
                    and 0 <= b.rect.y0 - a.rect.y1 <= 1.2 * a.size
                    and b.rect.x0 >= a.rect.x0 - 2 and b.rect.x1 <= a.rect.x1 + 2):
                out[k] = [pr | r, pls + ls]
                joined = True
                break
        if not joined:
            out.append([r, ls])
    for _, ls in out:
        if len(ls) <= 2 and _OCR_SECTION.match(" ".join(l.text.strip() for l in ls)):
            for l in ls:
                l.bold = True             # → recognised as a heading (same size as body text)
    return out


def _to_pixel_labels(labels: list[Label], clip: pymupdf.Rect, dpi: int) -> list[Label]:
    """Page-coordinate labels → pixel coordinates of the figure image (for raster repainting)."""
    k = dpi / 72
    for l in labels:
        x0, y0, x1, y1 = l.bbox
        l.bbox = ((x0 - clip.x0) * k, (y0 - clip.y0) * k, (x1 - clip.x0) * k, (y1 - clip.y0) * k)
        l.size = l.size * k
    return labels


def _split_wide_lines(page_dict) -> None:
    """Split PDF lines whose spans are far apart (legend rows, table rows) into separate lines."""
    for b in page_dict["blocks"]:
        if b["type"] != 0:
            continue
        new_lines = []
        for l in b["lines"]:
            spans = l["spans"]
            if len(spans) < 2 or tuple(round(v) for v in l["dir"]) != (1, 0):
                new_lines.append(l)
                continue
            groups = [[spans[0]]]
            for s in spans[1:]:
                prev = groups[-1][-1]
                gap = s["bbox"][0] - prev["bbox"][2]
                if gap > max(prev["size"] * 1.2, 6):
                    groups.append([s])
                else:
                    groups[-1].append(s)
            if len(groups) == 1:
                new_lines.append(l)
                continue
            for g in groups:
                bb = pymupdf.Rect(g[0]["bbox"])
                for s in g[1:]:
                    bb |= s["bbox"]
                new_lines.append({"spans": g, "bbox": tuple(bb), "dir": l["dir"], "wmode": l.get("wmode", 0)})
        b["lines"] = new_lines


def _merge_rects(rects, pad=6.0):
    out = [pymupdf.Rect(r) for r in rects]
    changed = True
    while changed:
        changed = False
        for i in range(len(out)):
            for j in range(i + 1, len(out)):
                if (out[i] + (-pad, -pad, pad, pad)).intersects(out[j]):
                    out[i] |= out[j]
                    out.pop(j)
                    changed = True
                    break
            if changed:
                break
    return out


def _merge_line_blocks(tblocks):
    """Some PDFs emit every line as its own block; glue stacked lines of equal style back."""
    tblocks = sorted(tblocks, key=lambda t: (t[0].y0, t[0].x0))
    out = []
    for r, ls in tblocks:
        for prev in reversed(out[-6:]):
            pr, pls = prev
            a, b = pls[-1], ls[0]
            if (abs(a.size - b.size) < 0.3 and a.bold == b.bold and a.dir == b.dir == (1, 0)
                    and abs(pr.x0 - r.x0) <= 3 and 0 <= r.y0 - pr.y1 <= a.size * 0.6
                    and min(pr.x1, r.x1) - max(pr.x0, r.x0) > 0.5 * min(pr.width, r.width)
                    and len(a.text) > 25 and len(b.text) > 3):
                prev[0] = pr | r
                prev[1] = pls + ls
                break
        else:
            out.append([pymupdf.Rect(r), list(ls)])
    return out


# --------------------------------------------------------------------------- main
def extract_pdf(path: str, settings, out_dir: Path, log=print) -> Document:
    doc = pymupdf.open(path)
    pages = parse_pages(settings.pages, doc.page_count)
    title = (doc.metadata or {}).get("title") or Path(path).stem
    title = re.sub(r"\s+", " ", re.sub(r"-\s*\n\s*", "", title)).strip()
    D = Document(title=title, source_path=path, source_format="pdf")
    if not pages:
        D.warnings.append("No pages selected.")
        return D

    hf = _header_footer_keys(doc, pages)
    logos = _repeated_images(doc, pages)
    body = _body_size(doc, pages)
    img_dir = out_dir / "images"
    img_dir.mkdir(parents=True, exist_ok=True)
    log(f"PDF: {doc.page_count} pages, {len(pages)} selected, body font ≈ {body}pt")
    slides = _is_slide_deck(doc, pages, getattr(settings, "pdf_mode", "auto"))
    if slides:
        log("Slide layout: each page is kept as a translated slide image, followed by its "
            "title and main text")

    items: list[Block] = []
    heading_sizes = Counter()
    fig_no = 0

    for pno in pages:
        page = doc[pno]
        W, H = page.rect.width, page.rect.height
        D.page_sizes[pno] = (W, H)
        pd = page.get_text("dict")
        _split_wide_lines(pd)
        tblocks = []          # (rect, lines)
        for b in pd["blocks"]:
            if b["type"] != 0:
                continue
            lines = _block_lines(b)
            # drop running header/footer lines (slides keep them: they are part of the picture)
            if not slides:
                lines = [l for l in lines
                         if not ((l.rect.y1 < H * 0.09 or l.rect.y0 > H * 0.88) and _hf_key(l.text) in hf)]
            if lines:
                r = pymupdf.Rect(lines[0].rect)
                for l in lines[1:]:
                    r |= l.rect
                tblocks.append([r, lines])
        tblocks = _merge_line_blocks(tblocks)

        # ---- scanned page?
        txt_len = sum(len(l.text.strip()) for _, ls in tblocks for l in ls)
        big_img = any((r.width * r.height) > 0.5 * W * H
                      for img in page.get_images(full=True) for r in page.get_image_rects(img[0]))
        trace = _text_trace(page)
        # A scanned page with an OCR text layer: the page picture is the scan, not a figure;
        # its (invisible) text layer is translated as normal body text.
        ocr_page = big_img and txt_len >= 25 and _invisible_share(trace) >= 0.6
        if ocr_page:
            D.ocr_pages.add(pno)
            tblocks = _ocr_normalise(tblocks, body, H)
        if txt_len < 25 and big_img:
            pth = img_dir / f"p{pno + 1:03d}_scan.png"
            page.get_pixmap(dpi=150).save(str(pth))
            items.append(Block(kind="scanned", page=pno, image_path=str(pth),
                               bbox=(0, 0, W, H)))
            D.warnings.append(f"Page {pno + 1}: no text layer (scanned) – needs vision model.")
            continue

        if slides:
            fig = _slide_figure(page, pno, tblocks, hf, settings, img_dir)
            if ocr_page:          # scanned slide: repaint the picture's words, don't overlay them
                fig.kind = "raster"
                fig.labels = _to_pixel_labels(fig.labels, page.rect, min(settings.figure_dpi, 150))
            items.append(Block(kind="figure", figure=fig, page=pno, bbox=tuple(page.rect),
                               translate=any(l.translate for l in fig.labels)))
            continue

        # ---- tables with full ruling → Markdown
        regions = []          # dicts: rect, kind(figure|table), table rows
        drawings = page.get_drawings()
        try:
            clusters = [c for c in page.cluster_drawings(drawings=drawings)]
        except Exception:
            clusters = []
        chart_clusters = []
        for c in clusters:
            if c.width < 70 or c.height < 40 or (c.width > W * 0.97 and c.height > H * 0.97):
                continue
            n, chart = _drawing_kind(drawings, c)
            chart_clusters.append((c, n, chart))

        if settings.translate_tables:
            try:
                tabs = page.find_tables().tables
            except Exception:
                tabs = []
            for t in tabs:
                rows = t.extract()
                if t.row_count < 3 or t.col_count < 2:
                    continue
                cells = [c for r in rows for c in r]
                filled = [c for c in cells if c and str(c).strip()]
                if len(filled) < 0.6 * len(cells):
                    continue
                tr = pymupdf.Rect(t.bbox)
                if any(chart and (c & tr).get_area() > 0.3 * tr.get_area() for c, _, chart in chart_clusters):
                    continue
                clean = [[re.sub(r"\s*\.{4,}\s*", " … ",
                                 re.sub(r"\s*\n\s*", " ", (c or ""))).replace("\xad", "").strip()
                          for c in r]
                         for r in rows]
                try:
                    cells = [[tuple(c) if c else None for c in row.cells] for row in t.rows]
                except Exception:
                    cells = None
                regions.append({"rect": tr, "kind": "table", "rows": clean, "cells": cells})

        # ---- figures: raster images + vector clusters
        cand = []
        for img in page.get_images(full=True):
            if img[0] in logos:
                continue
            for r in page.get_image_rects(img[0]):
                if ocr_page and (r & page.rect).get_area() > 0.5 * W * H:
                    continue          # the scan itself
                r = r & page.rect
                if r.width >= 60 and r.height >= 40:
                    cand.append(pymupdf.Rect(r))
        for c, n, chart in chart_clusters:
            if any((c & rg["rect"]).get_area() > 0.5 * c.get_area() for rg in regions):
                continue      # it is the ruling of a table already handled
            inside = [ls for r, ls in tblocks if c.contains(pymupdf.Point((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2))]
            prose = [ls for ls in inside if _is_prose(ls, body)]
            if not chart and n <= 8 and prose and len(prose) >= 0.5 * max(1, len(inside)):
                continue      # a framed/shaded text box, not a figure
            if not chart and n <= 2 and not inside:
                continue      # stray rule
            cand.append(pymupdf.Rect(c))

        # expand each candidate to the short text around it (axis labels, legends, panel
        # titles), then merge candidates that now touch (multi-panel figures).
        caption_idx = {i for i, (r, ls) in enumerate(tblocks) if CAPTION_RE.match(ls[0].text)}
        used: set[int] = set()
        grown = []
        for fr in cand:
            fr = pymupdf.Rect(fr)
            claimed = set()
            grow = True
            while grow:
                grow = False
                zone = fr + (-body * 1.6, -body * 1.6, body * 1.6, body * 1.6)
                for i, (r, ls) in enumerate(tblocks):
                    if i in claimed or i in caption_idx or not zone.intersects(r):
                        continue
                    center_in = fr.contains(pymupdf.Point((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2))
                    if not center_in:
                        if NOTE_PREFIX_RE.match(ls[0].text) or _is_prose(ls, body):
                            continue
                        if ls[0].size > body * 1.3:
                            continue
                    claimed.add(i)
                    fr |= r
                    grow = True
            grown.append(fr)
        merged = _merge_rects(grown, pad=6)
        for fr in merged:
            regions.append({"rect": fr, "kind": "figure"})

        # ---- captions
        for rg in regions:
            best, bestd = None, 1e9
            for i in caption_idx:
                r, ls = tblocks[i]
                if i in used:
                    continue
                if r.x1 < rg["rect"].x0 - 5 or r.x0 > rg["rect"].x1 + 5:
                    continue
                d = min(abs(r.y1 - rg["rect"].y0), abs(r.y0 - rg["rect"].y1))
                if d < 70 and d < bestd:
                    best, bestd = i, d
            if best is not None:
                used.add(best)
                ls = list(tblocks[best][1])
                # "Abb. 2" alone, title in the next block directly below
                if len(_block_text_plain(ls)) < 14:
                    r0 = tblocks[best][0]
                    for j, (r, ls2) in enumerate(tblocks):
                        inside_any = any(g["rect"].contains(pymupdf.Point((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2))
                                         for g in regions)
                        if (j not in used and not inside_any and 0 <= r.y0 - r0.y1 < body * 1.2
                                and abs(r.x0 - r0.x0) < 10):
                            ls = ls + ls2
                            used.add(j)
                            break
                cr = pymupdf.Rect(ls[0].rect)
                for l in ls[1:]:
                    cr |= l.rect
                cap = Block(kind="para", text=_styled_text(ls, True).replace("**", ""), page=pno,
                            bbox=tuple(cr), size=ls[0].size, bold=all(l.bold for l in ls),
                            color=ls[0].color)
                cap.parts = [[pno, tuple(cr), len(cap.text)]]
                rg["caption"] = cap

        # ---- build figure/table blocks
        for rg in regions:
            r = rg["rect"]
            if rg["kind"] == "table":
                items.append(Block(kind="table", rows=rg["rows"], page=pno, caption=rg.get("caption"),
                                   bbox=tuple(r), cell_boxes=rg.get("cells")))
                for i, (br, _) in enumerate(tblocks):
                    if r.contains(pymupdf.Point((br.x0 + br.x1) / 2, (br.y0 + br.y1) / 2)):
                        used.add(i)
                continue
            fig_no += 1
            name = f"p{pno + 1:03d}_fig{fig_no:02d}"
            clip = (r + (-1, -1, 1, 1)) & page.rect
            orig = img_dir / f"{name}_orig.png"
            page.get_pixmap(dpi=settings.figure_dpi, clip=clip).save(str(orig))
            labels: list[Label] = []
            for i, (br, ls) in enumerate(tblocks):
                if r.contains(pymupdf.Point((br.x0 + br.x1) / 2, (br.y0 + br.y1) / 2)) or \
                        (i in used and (r & br).get_area() > 0.5 * br.get_area()):
                    if rg.get("caption") is not None and any(l.text == rg["caption"].text for l in ls):
                        continue
                    used.add(i)
                    labels.extend(_labels_from_block(ls))
            labels = _merge_wrapped_labels(labels)
            has_text = any(l.translate for l in labels)
            fig = Figure(kind="vector" if labels else "raster", name=name, page=pno,
                         rect=tuple(clip), image_path=str(orig), labels=labels,
                         caption=rg.get("caption"), orig_path=f"images/{orig.name}")
            if not labels:
                fig.kind = "raster"   # no text layer inside → OCR the rendered image
            elif _invisible_share(trace, r) >= 0.6:
                # The words are pixels of a picture with an invisible OCR layer on top: removing
                # the (invisible) text and typesetting over it would overlap the visible words.
                # Paint over them instead, like any raster image.
                fig.kind = "raster"
                fig.labels = _to_pixel_labels(labels, clip, settings.figure_dpi)
            items.append(Block(kind="figure", figure=fig, page=pno, bbox=tuple(r),
                               translate=has_text or fig.kind == "raster"))

        # ---- body text blocks
        for i, (r, ls) in enumerate(tblocks):
            if i in used:
                continue
            for para in _split_block(ls, r, body):
                text = _styled_text(para, all(l.bold for l in para))
                if not text:
                    continue
                pr = pymupdf.Rect(para[0].rect)
                for l in para[1:]:
                    pr |= l.rect
                size = para[0].size
                kind = "para"
                plain = re.sub(r"[*]", "", text)
                if CAPTION_RE.match(plain):
                    kind = "para"
                elif size <= body * 0.92 and pr.y0 > H * 0.55 and re.match(r"^\s*[\d⁰¹²³⁴⁵⁶⁷⁸⁹*†]", plain):
                    kind = "note"
                elif _looks_heading(para, plain, body):
                    kind = "heading"
                    heading_sizes[round(size * 2) / 2] += 1
                elif (BULLET_RE.match(plain) or DASH_BULLET_RE.match(plain)) and len(para) <= 12:
                    kind = "list"
                b = Block(kind=kind, text=text, page=pno, bbox=tuple(pr), size=size,
                          bold=all(l.bold for l in para), color=para[0].color)
                b.parts = [[pno, tuple(pr), len(text)]]
                b.level = round(size * 2) / 2 if kind == "heading" else 0
                b._small = size < body * 0.92  # type: ignore[attr-defined]
                items.append(b)

        # ---- reading order for this page
        page_items = [b for b in items if b.page == pno and not getattr(b, "_ordered", False)]
        for b in page_items:
            items.remove(b)
        info: dict = {}
        for b in _reading_order(page_items, W, info):
            b._ordered = True  # type: ignore[attr-defined]
            items.append(b)
        if info.get("two_col"):
            D.two_col_pages.add(pno)

    # ---- heading levels
    big = sorted({s for s in heading_sizes if s >= body * 1.15}, reverse=True)
    for b in items:
        if b.kind != "heading":
            continue
        s = b.level
        if s in big:
            b.level = min(big.index(s) + 1, 3)
        else:
            b.level = min(len(big) + 1, 4)

    D.blocks = _stitch(_join_drop_caps(items))
    if slides and D.title == Path(path).stem:
        first = next((b.figure for b in D.blocks if b.kind == "figure" and b.figure and b.figure.title_idx), None)
        if first:
            D.title = " ".join(first.labels[i].text for i in first.title_idx)
    if D.title == Path(path).stem:
        h1 = next((b for b in D.blocks if b.kind == "heading"), None)
        if h1:
            D.title = re.sub(r"\*", "", h1.text)
    if D.ocr_pages:
        log(f"{len(D.ocr_pages)} scanned page(s) with an OCR text layer: translating the OCR text "
            "(scan images are not treated as figures)")
        D.warnings.append(f"{len(D.ocr_pages)} page(s) are scans with an OCR text layer; "
                          "OCR errors in the source can carry into the translation.")
    nfig = sum(1 for b in D.blocks if b.kind == "figure")
    ntab = sum(1 for b in D.blocks if b.kind == "table")
    log(f"Extracted {len(D.blocks)} blocks, " + (f"{nfig} slides" if slides else f"{nfig} figures, {ntab} tables"))
    return D


def _looks_heading(lines: list[Line], plain: str, body: float) -> bool:
    if len(lines) > 3 or len(plain) > 200 or len(plain) < 2:
        return False
    if plain[:1].islower() or plain.rstrip().endswith((".", ",", ";")) and not re.match(r"^\d+(\.\d+)*\.?\s", plain):
        return False
    size = lines[0].size
    if size >= body * 1.15:
        return True
    if all(l.bold for l in lines) and size >= body * 0.95 and len(plain) <= 120:
        return True
    return False


def _split_block(lines: list[Line], r: pymupdf.Rect, body: float) -> list[list[Line]]:
    """Split one PDF text block into paragraphs."""
    paras, cur = [], []
    width = max(r.width, 1)
    for i, ln in enumerate(lines):
        if cur:
            prev = cur[-1]
            new = False
            if abs(ln.size - prev.size) > 0.8 or ln.bold != prev.bold and (ln.bold or prev.bold) and len(prev.text) < 120:
                new = True
            elif BULLET_RE.match(ln.text):
                new = True
            elif DASH_BULLET_RE.match(ln.text) and prev.text.rstrip().endswith(TERMINAL + (":",)):
                new = True
            elif prev.text.rstrip().endswith(TERMINAL + (":",)) and prev.rect.x1 < r.x1 - max(12, 0.1 * width):
                new = True
            elif ln.rect.y0 - prev.rect.y1 > prev.size * 0.9:
                new = True
            if new:
                paras.append(cur)
                cur = []
        cur.append(ln)
    if cur:
        paras.append(cur)
    return paras


def _reading_order(blocks: list[Block], W: float, info: dict | None = None) -> list[Block]:
    mid = W / 2

    def full(b):
        # Full width = crosses the middle AND is either wide or centred. A column block whose
        # box sticks out a little past the middle (common in OCR layers) is not full width.
        x0, _, x1, _ = b.bbox
        if not (x0 < mid - 15 and x1 > mid + 15):
            return False
        return (x1 - x0) > 0.7 * W or abs((x0 + x1) / 2 - mid) < 0.1 * W

    def flush(band):
        left = sorted([b for b in band if (b.bbox[0] + b.bbox[2]) / 2 < mid], key=lambda b: b.bbox[1])
        right = sorted([b for b in band if (b.bbox[0] + b.bbox[2]) / 2 >= mid], key=lambda b: b.bbox[1])
        return left + right

    two_col = sum(1 for b in blocks if not full(b) and b.kind in ("para", "list")) >= 3 and \
        any((b.bbox[0] + b.bbox[2]) / 2 >= mid and not full(b) and b.kind == "para" for b in blocks)
    ordered = sorted(blocks, key=lambda b: (round(b.bbox[1]), b.bbox[0]))
    if info is not None:
        info["two_col"] = two_col
    if not two_col:
        return ordered
    out, band = [], []
    for b in ordered:
        if full(b):
            out += flush(band)
            band = []
            out.append(b)
        else:
            band.append(b)
    return out + flush(band)


def _join_drop_caps(items: list[Block]) -> list[Block]:
    """A drop cap ("T" set large) followed by the rest of the word ("HE existence…") → one paragraph."""
    out: list[Block] = []
    skip = False
    for i, b in enumerate(items):
        if skip:
            skip = False
            continue
        t = re.sub(r"[*\s]", "", b.text or "")
        nxt = items[i + 1] if i + 1 < len(items) else None
        if (b.kind in ("para", "heading") and len(t) == 1 and t.isupper() and nxt is not None
                and nxt.kind in ("para", "list") and nxt.page == b.page
                and re.match(r"^[*\s]*[A-Z]{1,3}\b|^[*\s]*[a-z]", nxt.text or "")):
            nxt.text = t + re.sub(r"^[*\s]+", "", nxt.text)
            out.append(nxt)
            skip = True
            continue
        out.append(b)
    return out


def _stitch(items: list[Block]) -> list[Block]:
    """Join paragraphs split by column/page breaks (figures/notes in between are kept after)."""
    out: list[Block] = []
    last_para: Block | None = None
    for b in items:
        if b.kind == "para" and getattr(b, "_small", False):
            out.append(b)       # figure sources / notes never take part in stitching
            continue
        if b.kind == "para" and last_para is not None:
            prev = last_para.text.rstrip()
            first = re.sub(r"^[*\s]+", "", b.text)[:1]
            if prev and not prev.endswith(TERMINAL + (":",)) and (first.islower() or first in ",;)"):
                if prev.endswith("-") and first.islower():
                    last_para.text = prev[:-1] + b.text.lstrip()
                else:
                    last_para.text = prev + " " + b.text.lstrip()
                last_para.parts += b.parts          # keep where each piece sits (page-layout HTML)
                continue
        if b.kind == "para":
            last_para = b
        elif b.kind in ("heading", "list"):
            last_para = None
        out.append(b)
    return out
