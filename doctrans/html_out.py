"""HTML outputs: the translation, and a bilingual side-by-side comparison.

The look follows the hand-made comparison pages in this project (Handelsblatt/*_对照.html):
a header block with a red accent bar, the source line, the original title and the translated
title; a column header; then paragraph pairs – original on the left, translation on a warm
background on the right – with section headings as full-width bands and bold interview
questions highlighted. Light and dark mode, one column on narrow screens.

PDF sources (page layout, default): every page is rebuilt at its real size. The background is
the original page rendered with the translated text removed (a text-only redaction – lines,
colours, images and untranslated text such as page numbers stay); the translation is placed
as real, selectable text in the same boxes, with the font shrunk in the browser until it fits.
Translated figures and slides are laid over their original area. The bilingual file shows the
original page and the translated page next to each other.

Other sources (EPUB, HTML, Markdown) – or PDFs with page layout switched off – get the reading
layout described above.
"""
from __future__ import annotations

import datetime as dt
import html
import re
from pathlib import Path

import pymupdf

from .translator import CJK_TARGETS
from .writer import translators_note

ZOOM = 2.0          # background images: 2 px per pt (sharp on high-DPI screens)

CSS = """
:root{--bg:#fff;--text:#1a1a1a;--bg-zh:#f5f7fb;--border:#dfe3ea;--accent:#1d4ed8;--hdr:#f2f5fa;--sec:#eaf0fb;--q:#5b6472;
      --shadow:rgba(0,0,0,.18);--fs:17px}
@media(prefers-color-scheme:dark){:root:not([data-theme=light]){--bg:#16181d;--text:#e6e8ec;--bg-zh:#1e222a;
      --border:#343a46;--accent:#7aa7ff;--hdr:#1c2029;--sec:#1f2738;--q:#9aa3b2;--shadow:rgba(0,0,0,.6)}}
:root[data-theme=dark]{--bg:#16181d;--text:#e6e8ec;--bg-zh:#1e222a;--border:#343a46;--accent:#7aa7ff;--hdr:#1c2029;
      --sec:#1f2738;--q:#9aa3b2;--shadow:rgba(0,0,0,.6)}
*{box-sizing:border-box;margin:0;padding:0}
html{font-size:var(--fs)}
body{font-family:Georgia,"Noto Serif SC","Songti SC","SimSun",serif;font-size:1rem;line-height:1.8;color:var(--text);
     background:var(--bg);padding:1rem 1rem 4rem}
.wrap{max-width:1560px;margin:0 auto}
.wrap.narrow{max-width:1000px}
header.header{border-left:4px solid var(--accent);background:var(--hdr);padding:1.2rem 1.5rem;margin-bottom:1rem;
     border-radius:0 4px 4px 0}
.source{font-size:.7rem;letter-spacing:.12em;text-transform:uppercase;color:var(--q);margin-bottom:.4rem}
.title-src{font-size:1.65rem;font-weight:700;line-height:1.3;color:var(--accent);margin-bottom:.35rem}
.title-tgt{font-size:1.5rem;font-weight:700;line-height:1.35;color:var(--accent);opacity:.85;margin-bottom:.5rem}
.meta{font-size:.82rem;color:var(--q)}
details.tnote{background:var(--sec);border-left:3px solid var(--accent);padding:.7rem 1.2rem;margin-bottom:1rem;
     border-radius:0 3px 3px 0;font-size:.88rem}
details.tnote summary{cursor:pointer;font-weight:700;color:var(--accent)}
details.tnote ol{margin:.5rem 0 0 1.3rem}
.cols-hdr{display:grid;grid-template-columns:1fr 1fr;gap:1.5rem;padding:.4rem 1.5rem;background:var(--hdr);
     font-size:.75rem;font-weight:700;text-transform:uppercase;letter-spacing:.08em;color:var(--q)}
/* ---- toolbar: view + text size ---- */
.tools{position:sticky;top:0;z-index:30;display:flex;gap:.4rem;justify-content:flex-end;flex-wrap:wrap;
       padding:.35rem 0;background:var(--bg)}
.tools button{font:inherit;font-size:13px;border:1px solid var(--border);background:var(--hdr);color:var(--text);
       border-radius:4px;padding:.2rem .6rem;cursor:pointer}
.tools button.on{border-color:var(--accent);color:var(--accent);font-weight:700}
body[data-view=tgt] .pair .src,body[data-view=src] .pair .tgt,
body[data-view=tgt] .cols-hdr>div:first-child,body[data-view=src] .cols-hdr>div:last-child{display:none}
body[data-view=tgt] .pair,body[data-view=src] .pair,body[data-view=tgt] .cols-hdr,body[data-view=src] .cols-hdr{
       grid-template-columns:1fr;max-width:1000px;margin-left:auto;margin-right:auto}
body[data-view=src] .sub .tgt-sub,body[data-view=src] .sub-num .tgt-sub{display:none}
/* ---- reading layout: pairs ---- */
.pair{display:grid;grid-template-columns:1fr 1fr;gap:2rem;padding:1.1rem 1.5rem;border-bottom:1px solid var(--border)}
.pair:hover{background:var(--sec)}
.pair.one{grid-template-columns:1fr}
.src,.tgt{padding:.55rem .85rem;font-size:1rem;min-width:0}
.src{color:var(--text);opacity:.9}
.tgt{background:var(--bg-zh);border-radius:3px}
.pair.one .tgt{background:transparent;padding:.2rem 0;font-size:1.05rem}
.sub{font-weight:700;font-size:1.12rem;padding:.8rem 1.5rem;background:var(--sec);border-left:3px solid var(--accent);
     margin-top:.6rem;color:var(--accent)}
.sub .tgt-sub{font-weight:700;color:var(--text);font-size:1.02rem;margin-top:.2rem}
.sub-num{font-size:1rem;font-weight:700;padding:.5rem 1.5rem;background:var(--hdr);border-left:3px solid var(--border);
     margin-top:.3rem}
.sub-num .tgt-sub{font-weight:700;color:var(--q);font-size:.95rem}
.q-pair .src,.q-pair .tgt{font-weight:600;font-style:italic;color:var(--accent)}
.note .src,.note .tgt{font-size:.86rem;color:var(--q)}
.pair ul{margin-left:1.2rem}
.pair img{max-width:100%;height:auto;display:block;margin:.2rem auto;border-radius:3px}
.cap{font-weight:700;font-size:.9rem;margin:.3rem 0}
figure.card{margin:.2rem 0;padding:.6rem .7rem;border:1px solid var(--border);border-radius:4px;background:var(--bg)}
figure.card a{display:block;max-width:100%}
figure.card img{max-width:100%;height:auto;display:block;margin:.3rem auto;cursor:zoom-in}
figure.card .cap{color:var(--accent);font-size:.88rem}
.fignote{font-size:.78rem;color:var(--q);margin-top:.2rem}
.eq{text-align:center;overflow-x:auto}
.eq img{display:inline-block;height:auto;background:#fff;padding:2px 4px;border-radius:2px}
.pair.one figure.card{max-width:100%}
.tbl{overflow-x:auto}
.tbl table{border-collapse:collapse;width:100%;font-size:.85rem;font-family:system-ui,"Microsoft YaHei",sans-serif}
.tbl th,.tbl td{border:1px solid var(--border);padding:.25rem .45rem;vertical-align:top}
.tbl th{background:var(--hdr)}
details.legend{font-size:.8rem;color:var(--q);margin-top:.3rem}
details.legend summary{cursor:pointer}
/* ---- page layout ---- */
.pages{display:flex;flex-direction:column;gap:1.1rem;padding-top:1rem}
.ppair{display:grid;grid-template-columns:1fr 1fr;gap:1.5rem;padding:0 1.5rem}
.ppair.one{grid-template-columns:1fr;max-width:1000px;margin:0 auto;width:100%}
.slot{width:100%;overflow:hidden}
.page{position:relative;background:#fff center/100% 100% no-repeat;box-shadow:0 1px 5px var(--shadow);
      transform-origin:0 0;color:#000;font-family:system-ui,"Segoe UI","Microsoft YaHei","PingFang SC",sans-serif}
.page img.full{width:100%;height:100%;display:block}
.page .t{position:absolute;overflow:hidden;line-height:1.22;white-space:normal;word-break:break-word}
.page img.ov{position:absolute}
.pno{font-size:.72rem;letter-spacing:.12em;text-transform:uppercase;color:var(--q);padding:0 1.5rem}
@media(max-width:760px){.pair,.cols-hdr,.ppair{grid-template-columns:1fr}.cols-hdr{display:none}
  .pair,.ppair,.sub,.sub-num{padding-left:.6rem;padding-right:.6rem}}
@media print{.page{box-shadow:none}.pair:hover{background:none}}
"""

FIT_JS = """
<script>
function layoutPages(){
  document.querySelectorAll('.slot').forEach(function(slot){
    var pg = slot.firstElementChild; if(!pg) return;
    var w = parseFloat(pg.dataset.w), h = parseFloat(pg.dataset.h);
    var s = Math.min(1.6, slot.clientWidth / w);
    pg.style.transform = 'scale(' + s + ')';
    slot.style.height = (h * s) + 'px';
  });
}
function fitText(){
  document.querySelectorAll('.page .t').forEach(function(el){
    var fs = parseFloat(el.dataset.fs), min = fs * 0.45, n = 0;
    el.style.fontSize = fs + 'px';
    while ((el.scrollHeight > el.clientHeight + 1 || el.scrollWidth > el.clientWidth + 1) && fs > min && n < 40){
      fs *= 0.94; el.style.fontSize = fs + 'px'; n++;
    }
    if (el.scrollHeight > el.clientHeight + 1) { el.style.overflow = 'visible'; el.style.zIndex = 5;
      el.style.background = 'rgba(255,255,255,.92)'; }
  });
}
window.addEventListener('load', function(){ fitText(); layoutPages(); });
window.addEventListener('resize', layoutPages);
</script>
"""

PT = 4 / 3          # CSS px per PDF point


def _e(s: str) -> str:
    return html.escape(s or "", quote=False)


def _inline(s: str) -> str:
    """Escape, then the little Markdown our blocks use (**bold**, *italic*)."""
    s = _e(s)
    s = re.sub(r"\*\*\*(.+?)\*\*\*", r"<b><i>\1</i></b>", s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
    s = re.sub(r"(?<![\*\w])\*(?!\s)([^*\n]+?)(?<!\s)\*(?![\*\w])", r"<i>\1</i>", s)
    s = re.sub(r"&lt;small&gt;(.*?)&lt;/small&gt;", r"<small>\1</small>", s)
    return s


def _plain(s: str) -> str:
    return re.sub(r"\*+", "", s or "")


def _color(c: int) -> str:
    return f"#{(c or 0) & 0xFFFFFF:06x}"


def _labels(s):
    cjk = s.target_lang in CJK_TARGETS
    src_lang = "" if s.source_lang in ("", "auto") else s.source_lang
    return {
        "src": (("原文" + (f" · {src_lang}" if src_lang else "")) if cjk else (src_lang or "Original")),
        "tgt": (("译文 · " + s.target_lang) if cjk else s.target_lang),
        "note": "译者说明" if cjk else "Translator's note",
        "page": "第 {} 页" if cjk else "Page {}",
        "slide": "第 {} 页" if cjk else "Slide {}",
        "legend": "图中文字" if cjk else "Text in the figure",
        "bi": "中外对照" if cjk else "Bilingual",
        "tr": "译文" if cjk else "Translation",
    }


def _note_html(D, s, model, failed) -> str:
    md = translators_note(D, s, model, failed)
    lines = [re.sub(r"^\d+\.\s*", "", l).strip() for l in md.splitlines()[1:]]
    items = [l for l in lines if l and l != "---"]
    return (f'<details class="tnote"><summary>{_labels(s)["note"]}</summary><ol>'
            + "".join(f"<li>{_inline(i)}</li>" for i in items) + "</ol></details>")


def _header(D, s, model: str, bilingual: bool, extra: str = "") -> str:
    L = _labels(s)
    title_t = getattr(D, "title_zh", None) or ""
    kind = L["bi"] if bilingual else L["tr"]
    source = " · ".join(x for x in (Path(D.source_path).name, extra, kind, f"DocTranslator · {model}",
                                     f"{dt.date.today():%Y-%m-%d}") if x)
    out = [f'<header class="header"><div class="source">{_e(source)}</div>',
           f'<div class="title-src">{_inline(D.title)}</div>']
    if title_t and title_t.strip() != D.title.strip():
        out.append(f'<div class="title-tgt">{_inline(title_t)}</div>')
    src = "auto" if s.source_lang in ("", "auto") else s.source_lang
    out.append(f'<div class="meta">{_e(src)} → {_e(s.target_lang)}</div></header>')
    return "".join(out)


def _cols(s) -> str:
    L = _labels(s)
    return f'<div class="cols-hdr"><div>{_e(L["src"])}</div><div>{_e(L["tgt"])}</div></div>'


TOOLS_JS = """
<script>
(function(){
  var KEY='doctrans-html-prefs', p={};
  try { p = JSON.parse(localStorage.getItem(KEY) || '{}'); } catch(e) {}
  var fs = p.fs || 17, view = p.view || 'both';
  function apply(){
    document.documentElement.style.setProperty('--fs', fs + 'px');
    document.body.dataset.view = view;
    document.querySelectorAll('.tools [data-view]').forEach(function(b){ b.classList.toggle('on', b.dataset.view === view); });
    try { localStorage.setItem(KEY, JSON.stringify({fs: fs, view: view})); } catch(e) {}
  }
  document.querySelectorAll('.tools [data-view]').forEach(function(b){
    b.addEventListener('click', function(){ view = b.dataset.view; apply(); }); });
  document.querySelectorAll('.tools [data-fs]').forEach(function(b){
    b.addEventListener('click', function(){ fs = Math.max(13, Math.min(26, fs + Number(b.dataset.fs))); apply(); }); });
  apply();
})();
</script>
"""


def _tools(lang: str, bilingual: bool) -> str:
    zh = lang.startswith("zh") or lang == "ja"
    btn = []
    if bilingual:
        for v, a, b in (("both", "对照", "Both"), ("tgt", "仅译文", "Translation"), ("src", "仅原文", "Original")):
            btn.append(f'<button data-view="{v}">{a if zh else b}</button>')
    btn.append('<button data-fs="-1" title="smaller text">A−</button>')
    btn.append('<button data-fs="1" title="larger text">A+</button>')
    return '<div class="tools">' + "".join(btn) + "</div>"


def _shell(title: str, body: str, lang: str, page_mode: bool, narrow: bool = False, bilingual: bool = False) -> str:
    return (f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width, initial-scale=1">'
            f"<title>{_e(title)}</title><style>{CSS}</style></head><body>"
            f'<div class="wrap{" narrow" if narrow else ""}">{"" if page_mode else _tools(lang, bilingual)}{body}</div>'
            f"{FIT_JS if page_mode else TOOLS_JS}</body></html>")


def _lang(s) -> str:
    return {"简体中文": "zh-CN", "繁體中文": "zh-TW", "日本語": "ja", "English": "en", "Deutsch": "de",
            "Français": "fr"}.get(s.target_lang, "und")


# ============================================================== page layout (PDF)
_BREAK = re.compile(r"[。！？；，、.!?;,:：)\]）」』\s]")


def _split_by_weights(text: str, weights: list[int]) -> list[str]:
    """Cut a translated paragraph into pieces for the page parts it originally spanned."""
    if len(weights) <= 1:
        return [text]
    total = sum(weights) or 1
    out, start = [], 0
    acc = 0
    for w in weights[:-1]:
        acc += w
        target = round(len(text) * acc / total)
        cut = target
        for d in range(0, 25):                 # nearest punctuation/space after or before target
            for c in (target + d, target - d):
                if start < c < len(text) and _BREAK.match(text[c - 1]):
                    cut = c
                    break
            else:
                continue
            break
        cut = max(start, min(cut, len(text)))
        out.append(text[start:cut].strip())
        start = cut
    out.append(text[start:].strip())
    return out


def _translated(b) -> str | None:
    if b is None or not b.translate or not b.zh or b.zh.strip() == b.text.strip():
        return None
    return b.zh


def _page_items(D):
    """Overlay items per page: ('text', bbox, text, block) | ('img', rect, src) | ('cell', bbox, text)."""
    items: dict[int, list] = {p: [] for p in D.page_sizes}
    redact: dict[int, list] = {p: [] for p in D.page_sizes}

    def add_text(b):
        zh = _translated(b)
        if not zh or not b.parts:
            return
        pieces = _split_by_weights(_plain(zh), [p[2] for p in b.parts])
        for (pno, bbox, _), piece in zip(b.parts, pieces):
            if pno in items and piece:
                items[pno].append(("text", bbox, piece, b))
                redact[pno].append(bbox)

    blocks = list(D.blocks)
    tb = getattr(D, "_title_block", None)
    if tb is not None:
        blocks.insert(0, tb)
    for b in blocks:
        if b.kind in ("heading", "para", "list", "note", "quote"):
            add_text(b)
        elif b.kind == "table":
            if b.caption:
                add_text(b.caption)
            if b.cell_boxes and b.zh_rows and b.page in items:
                for i, row in enumerate(b.rows or []):
                    for j, src in enumerate(row):
                        try:
                            box = b.cell_boxes[i][j]
                            zh = b.zh_rows[i][j]
                        except (IndexError, TypeError):
                            continue
                        if box and zh and src and zh.strip() != src.strip():
                            items[b.page].append(("cell", box, zh, b))
                            redact[b.page].append(box)
        elif b.kind == "figure" and b.figure:
            f = b.figure
            if f.caption:
                add_text(f.caption)
            if f.page in items and f.rect and f.out_path and f.out_path != f.orig_path:
                items[f.page].append(("img", f.rect, f.out_path, b))
    return items, redact


def _render_backgrounds(D, out_dir: Path, redact, with_source: bool) -> dict:
    src = pymupdf.open(D.source_path)
    pdir = out_dir / "html_pages"
    pdir.mkdir(exist_ok=True)
    paths = {}
    mat = pymupdf.Matrix(ZOOM, ZOOM)
    for pno in sorted(D.page_sizes):
        if with_source:
            p = pdir / f"p{pno + 1:03d}_src.png"
            src[pno].get_pixmap(matrix=mat).save(str(p))
            paths[(pno, "src")] = f"html_pages/{p.name}"
        tmp = pymupdf.open()
        tmp.insert_pdf(src, from_page=pno, to_page=pno)
        pg = tmp[0]
        for bb in redact.get(pno, []):
            r = pymupdf.Rect(bb)
            pg.add_redact_annot(r + (0.2, 0.4, -0.2, -0.4), fill=False)
        if redact.get(pno):
            pg.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE,
                                graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
                                text=pymupdf.PDF_REDACT_TEXT_REMOVE)
        p = pdir / f"p{pno + 1:03d}_bg.png"
        pg.get_pixmap(matrix=mat).save(str(p))
        if pno in getattr(D, "ocr_pages", ()) and redact.get(pno):
            _paint_out(p, redact[pno])    # scanned page: the words are pixels – cover them
        paths[(pno, "bg")] = f"html_pages/{p.name}"
        tmp.close()
    src.close()
    return paths


def _paint_out(png: Path, boxes) -> None:
    """Fill each text box of a scanned page image with the surrounding paper colour."""
    from PIL import Image, ImageDraw
    from .figures import _border_color
    im = Image.open(png).convert("RGB")
    draw = ImageDraw.Draw(im)
    for bb in boxes:
        # OCR boxes are often a little narrower/lower than the printed words: pad generously
        x0, y0, x1, y1 = (int(round(v * ZOOM)) for v in (bb[0] - 3, bb[1] - 2, bb[2] + 8, bb[3] + 2))
        x0, y0 = max(0, x0), max(0, y0)
        x1, y1 = min(im.width - 1, x1), min(im.height - 1, y1)
        if x1 <= x0 or y1 <= y0:
            continue
        draw.rectangle([x0, y0, x1, y1], fill=_border_color(im, (x0, y0, x1, y1)))
    im.save(png)


def _page_div(pno, size, bg: str, items) -> str:
    W, H = size
    out = [f'<div class="page" data-w="{W * PT:.1f}" data-h="{H * PT:.1f}" '
           f'style="width:{W * PT:.1f}px;height:{H * PT:.1f}px;background-image:url(\'{bg}\')">']
    for kind, box, payload, b in items:
        x0, y0, x1, y1 = box
        if kind == "img":
            out.append(f'<img class="ov" src="{payload}" alt="" style="left:{x0 * PT:.1f}px;top:{y0 * PT:.1f}px;'
                       f'width:{(x1 - x0) * PT:.1f}px;height:{(y1 - y0) * PT:.1f}px">')
            continue
        if kind == "text":
            size_pt = b.size or 10
        else:                                   # table cell: from the row height (one line ≈ 1.3 em)
            size_pt = max(6.0, min(10.5, (y1 - y0) * 0.62))
        fs = size_pt * PT
        style = (f"left:{x0 * PT:.1f}px;top:{y0 * PT - 1:.1f}px;width:{(x1 - x0) * PT + 2:.1f}px;"
                 f"height:{(y1 - y0) * PT + 3:.1f}px;font-size:{fs:.1f}px;")
        if kind == "text":
            style += f"color:{_color(b.color)};" + ("font-weight:700;" if b.bold or b.kind == "heading" else "")
        else:
            style += "padding:0 2px;"
        out.append(f'<div class="t" data-fs="{fs:.1f}" style="{style}">{_e(payload)}</div>')
    out.append("</div>")
    return "".join(out)


def page_html(D, s, out_dir: Path, model: str, failed: int, bilingual: bool) -> str:
    items, redact = _page_items(D)
    bgs = _render_backgrounds(D, out_dir, redact, with_source=bilingual)
    L = _labels(s)
    parts = [_header(D, s, model, bilingual, f"{len(D.page_sizes)} pages"), _note_html(D, s, model, failed)]
    if bilingual:
        parts.append(_cols(s))
    parts.append('<div class="pages">')
    for pno in sorted(D.page_sizes):
        size = D.page_sizes[pno]
        W, H = size
        tgt = _page_div(pno, size, bgs[(pno, "bg")], items.get(pno, []))
        parts.append(f'<div class="pno">{_e(L["page"].format(pno + 1))}</div>')
        if bilingual:
            src = (f'<div class="page" data-w="{W * PT:.1f}" data-h="{H * PT:.1f}" '
                   f'style="width:{W * PT:.1f}px;height:{H * PT:.1f}px">'
                   f'<img class="full" src="{bgs[(pno, "src")]}" alt="page {pno + 1}"></div>')
            parts.append(f'<div class="ppair"><div class="slot">{src}</div><div class="slot">{tgt}</div></div>')
        else:
            parts.append(f'<div class="ppair one"><div class="slot">{tgt}</div></div>')
    parts.append("</div>")
    title = getattr(D, "title_zh", None) or D.title
    return _shell(title, "".join(parts), _lang(s), page_mode=True)


# ============================================================== reading layout
def _table_html(rows) -> str:
    if not rows:
        return ""
    head, *rest = rows
    return ('<div class="tbl"><table><thead><tr>' + "".join(f"<th>{_inline(c)}</th>" for c in head)
            + "</tr></thead><tbody>"
            + "".join("<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in r) + "</tr>" for r in rest)
            + "</tbody></table></div>")


def _legend(f, s) -> str:
    pairs = []
    for l in f.labels:
        if l.translate and l.zh and l.zh.strip() and l.zh.strip() != l.text.strip():
            p = f"{_e(l.text.strip())} → {_e(l.zh.strip())}"
            if p not in pairs:
                pairs.append(p)
    if not pairs:
        return ""
    return (f'<details class="legend"><summary>{_labels(s)["legend"]}</summary>'
            + "<br>".join(pairs[:150]) + "</details>")


def _is_question(b) -> bool:
    """A whole-bold short paragraph – interview questions, run-in statements."""
    t = (b.text or "").strip()
    whole_bold = getattr(b, "bold", False) or (t.startswith("**") and t.endswith("**") and t.count("**") == 2)
    plain = _plain(t).strip()
    if b.kind != "para":
        return False
    # interview questions: bold, or a short paragraph of its own that ends with a question mark
    return (whole_bold and len(plain) <= 400) or (len(plain) <= 220 and plain.endswith(("?", "？")))


def _content(b, tgt: bool, s) -> str:
    """Inner HTML of one block in one language (tgt=True → translation)."""
    def T(x):
        return (x.zh if (tgt and x.zh) else x.text) or ""

    k = b.kind
    if k in ("para", "note", "quote", "heading"):
        return _inline(T(b))
    if k == "list":
        t = re.sub(r"^\s*([-*+•▪●◦‣■□➢►◼❖]|\d{1,2}[.)])\s*", "", T(b))
        return f"<ul><li>{_inline(t)}</li></ul>"
    if k == "code":
        return f"<pre>{_e(b.text)}</pre>"
    if k == "table":
        cap = f'<figcaption class="cap">{_inline(T(b.caption))}</figcaption>' if b.caption else ""
        rows = b.zh_rows if (tgt and b.zh_rows) else b.rows
        return f'<figure class="card">{cap}{_table_html(rows or [])}</figure>'
    if k == "figure" and b.figure and getattr(b.figure, "equation", False):
        f = b.figure
        w = (f.rect[2] - f.rect[0]) * 4 / 3 * 1.25 if f.rect else 360   # a bit larger than print size
        return (f'<div class="eq"><img src="{f.orig_path}" alt="equation" '
                f'style="width:{w:.0f}px;max-width:100%"></div>')
    if k == "figure" and b.figure:
        f = b.figure
        path = (f.out_path or f.orig_path) if tgt else f.orig_path
        cap = f'<figcaption class="cap">{_inline(T(f.caption))}</figcaption>' if f.caption else ""
        alt = _e(_plain(T(f.caption))[:80]) if f.caption else f.name
        img = (f'<a href="{path}" target="_blank" title="open full size">'
               f'<img src="{path}" alt="{alt}" loading="lazy"></a>')
        legend = _legend(f, s) if tgt and s.figure_legend else ""
        note = f'<div class="fignote">{_e(f.note.strip())}</div>' if tgt and f.note.strip() else ""
        # keep the caption where the document has it: reports usually above, papers often below
        above = bool(f.caption and f.caption.bbox and f.rect and f.caption.bbox[3] <= f.rect[1] + 6)
        body = (cap + img) if above else (img + cap)
        return f'<figure class="card">{body}{legend}{note}</figure>'
    if k == "scanned":
        return f'<img src="images/{Path(b.image_path).name}" alt="page {(b.page or 0) + 1}">'
    return ""


def _heading(src: str, tgt: str | None, level: int) -> str:
    """Section band: original heading, translation underneath (as in the Handelsblatt pages)."""
    cls = "sub" if level <= 2 else "sub-num"
    if not tgt or _plain(tgt).strip() == _plain(src).strip():
        return f'<div class="{cls}">{_inline(src)}</div>'
    return f'<div class="{cls}">{_inline(src)}<div class="tgt-sub">{_inline(tgt)}</div></div>'


def _rows_for(b, s, bilingual: bool) -> list[str]:
    """Rows (HTML strings) for one block."""
    L = _labels(s)
    k = b.kind
    if k == "heading":
        if bilingual:
            return [_heading(b.text, b.zh, b.level)]
        cls = "sub" if b.level <= 2 else "sub-num"
        return [f'<div class="{cls}">{_inline(b.zh or b.text)}</div>']
    if k == "figure" and b.figure and b.figure.slide:
        f = b.figure
        no = (f.page or 0) + 1

        def lab(i, tgt):
            x = f.labels[i]
            return ((x.zh if (tgt and x.zh) else x.text) or "").strip()
        t_src = " ".join(lab(i, False) for i in f.title_idx) or L["slide"].format(no)
        t_tgt = " ".join(lab(i, True) for i in f.title_idx) or L["slide"].format(no)
        rows = [_heading(t_src, t_tgt, 2) if bilingual else f'<div class="sub">{_inline(t_tgt)}</div>']
        img_t = f'<img src="{f.out_path or f.orig_path}" alt="slide {no}">'
        if bilingual:
            rows.append(f'<div class="pair"><div class="src"><img src="{f.orig_path}" alt="slide {no}"></div>'
                        f'<div class="tgt">{img_t}</div></div>')
            rows += [f'<div class="pair"><div class="src">{_inline(lab(i, False))}</div>'
                     f'<div class="tgt">{_inline(lab(i, True))}</div></div>' for i in f.text_idx]
        else:
            rows.append(f'<div class="pair one"><div class="tgt">{img_t}'
                        + "".join(f"<p>{_inline(lab(i, True))}</p>" for i in f.text_idx) + "</div></div>")
        return rows
    a, t = _content(b, False, s), _content(b, True, s)
    if not (a or t):
        return []
    cls = "pair"
    if k == "note" or (k == "para" and getattr(b, "_small", False)):     # footnotes, "Quelle: …" lines
        cls += " note"
    elif _is_question(b):
        cls += " q-pair"
    if bilingual:
        return [f'<div class="{cls}"><div class="src">{a}</div><div class="tgt">{t}</div></div>']
    return [f'<div class="{cls} one"><div class="tgt">{t}</div></div>']


def reflow_html(D, s, model: str, failed: int, bilingual: bool) -> str:
    rows = [_header(D, s, model, bilingual), _note_html(D, s, model, failed)]
    if bilingual:
        rows.append(_cols(s))
    for b in D.blocks:
        rows += _rows_for(b, s, bilingual)
    body = re.sub(r"</ul></div></div><div class=\"pair one\"><div class=\"tgt\"><ul>", "", "".join(rows))
    title = getattr(D, "title_zh", None) or D.title
    return _shell(title, body, _lang(s), page_mode=False, narrow=not bilingual, bilingual=bilingual)


# ============================================================== entry point
def choose_page_layout(D, s) -> bool:
    """Page layout (rebuild every page) or reading layout (clean article, paragraph pairs)?

    auto: page layout only for slide decks, where each page *is* the unit of meaning.
    Everything else – two-column papers, scans, books, reports with figures and charts – reads
    better as text with its figures and tables placed in order (the reading layout).
    """
    if D.source_format != "pdf" or not D.page_sizes:
        return False
    mode = getattr(s, "html_layout", "auto")
    if mode in ("page", "reading"):
        return mode == "page"
    return any(b.figure is not None and b.figure.slide for b in D.blocks if b.kind == "figure")



def write_html(D, s, out_dir: Path, stem: str, model: str, failed: int, log=print) -> list[Path]:
    """Write the requested HTML files; returns their paths."""
    out: list[Path] = []
    cjk = s.target_lang in CJK_TARGETS
    page_mode = choose_page_layout(D, s)
    jobs = []
    if getattr(s, "html_translation", False):
        jobs.append((False, stem + ("_译文.html" if cjk else "_translated.html")))
    if getattr(s, "html_bilingual", False):
        jobs.append((True, stem + ("_对照.html" if cjk else "_bilingual.html")))
    for bilingual, name in jobs:
        try:
            if page_mode:
                doc = page_html(D, s, out_dir, model, failed, bilingual)
            else:
                doc = reflow_html(D, s, model, failed, bilingual)
        except Exception as e:      # never lose the Markdown/PDF because of the HTML
            log(f"HTML ({name}) failed: {e}")
            continue
        p = out_dir / name
        p.write_text(doc, encoding="utf-8")
        log(f"Wrote {name}" + (" (page layout)" if page_mode else ""))
        out.append(p)
    return out
