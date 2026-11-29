"""Figure text: find it (PDF text layer or OCR) and paint the translation back in.

Vector figures (text layer present): the original glyphs are removed with a text-only
redaction (lines, fills and images untouched) and the translation is typeset into the same
box with PyMuPDF's HTML box, which shrinks the font until it fits. The region is then
rendered to PNG.

Raster figures (no text layer): RapidOCR finds text boxes; each box is filled with the
local background colour and the translation is drawn with a CJK font.
"""
from __future__ import annotations

import os
import statistics
import sys
from functools import lru_cache
from pathlib import Path

import pymupdf
from PIL import Image, ImageDraw, ImageFont

from .extract_pdf import label_needs_translation
from .models import Figure, Label

FONT_CANDIDATES = [
    r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\msyhbd.ttc", r"C:\Windows\Fonts\simhei.ttf",
    r"C:\Windows\Fonts\simsun.ttc", "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
]


def cjk_font_path() -> str | None:
    for p in FONT_CANDIDATES:
        if os.path.exists(p):
            return p
    return None


# ----------------------------------------------------------------------------- OCR
@lru_cache(maxsize=1)
def _ocr_engine():
    try:
        from rapidocr_onnxruntime import RapidOCR
    except ImportError:
        return None
    return RapidOCR()


def ocr_available() -> bool:
    return _ocr_engine() is not None


def ocr_labels(image_path: str) -> list[Label]:
    eng = _ocr_engine()
    if eng is None:
        return []
    result, _ = eng(image_path)
    labels = []
    for box, text, score in result or []:
        if float(score) < 0.5 or not text.strip():
            continue
        xs = [p[0] for p in box]
        ys = [p[1] for p in box]
        x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
        h, w = y1 - y0, x1 - x0
        rotate = 90 if h > w * 1.6 and len(text) > 2 else 0
        labels.append(Label(text=text.strip(), bbox=(x0, y0, x1, y1),
                            size=(w if rotate else h) * 0.8, rotate=rotate,
                            translate=label_needs_translation(text)))
    return labels


# ----------------------------------------------------------------------------- vector
_DOCS: dict[str, pymupdf.Document] = {}


def _src(pdf_path: str) -> pymupdf.Document:
    if pdf_path not in _DOCS:
        _DOCS[pdf_path] = pymupdf.open(pdf_path)
    return _DOCS[pdf_path]


def _css(lab: Label) -> str:
    weight = 700 if lab.bold else 400
    return (f"* {{font-family: sans-serif; font-size: {lab.size:.1f}px; color: #{lab.color & 0xFFFFFF:06x};"
            f" font-weight: {weight}; text-align: {lab.align}; line-height: 1.15; margin: 0; padding: 0;}}")


def _html_escape(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def render_vector(fig: Figure, pdf_path: str, out_dir: Path, dpi: int) -> None:
    labs = [l for l in fig.labels if l.translate and l.zh and l.zh.strip() and l.zh.strip() != l.text]
    if not labs:
        fig.out_path = fig.orig_path
        return
    tmp = pymupdf.open()
    tmp.insert_pdf(_src(pdf_path), from_page=fig.page, to_page=fig.page)
    pg = tmp[0]
    clip = pymupdf.Rect(fig.rect)
    red = []
    for l in labs:
        r = pymupdf.Rect(l.bbox)
        rr = r + (0.3, 0.6, -0.3, -0.6) if l.rotate == 0 else r + (0.6, 0.3, -0.6, -0.3)
        red.append(rr)
        pg.add_redact_annot(rr, fill=False)
    pg.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE,
                        graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
                        text=pymupdf.PDF_REDACT_TEXT_REMOVE)
    # Text that is not translated (numbers, units) but sat inside a redacted box is put back.
    keep = [l for l in fig.labels if l not in labs and l.rotate == 0
            and any((pymupdf.Rect(l.bbox) & rr).get_area() > 0.3 * max(pymupdf.Rect(l.bbox).get_area(), 0.01)
                    for rr in red)]
    for l in keep:
        try:
            pg.insert_htmlbox(pymupdf.Rect(l.bbox) + (-1, -1, 1, 1), _html_escape(l.text), css=_css(l))
        except Exception:
            pass
    for l in labs:
        r = pymupdf.Rect(l.bbox)
        multiline = r.height > l.size * 1.8
        if multiline:
            # a wrapped paragraph: keep its width, allow a little extra height below
            r = pymupdf.Rect(r.x0, r.y0 - 1, r.x1 + min(r.width * 0.15, l.size * 3), r.y1 + l.size * 0.6)
        elif l.rotate in (90, 270):
            grow = r.height * 0.25
            r = pymupdf.Rect(r.x0 - 1, r.y0 - grow, r.x1 + 1, r.y1 + grow)
        else:
            grow = max(r.width * 0.3, l.size * 2)
            if l.align == "center":
                r = pymupdf.Rect(r.x0 - grow / 2, r.y0 - 1, r.x1 + grow / 2, r.y1 + 1)
            elif l.align == "right":
                r = pymupdf.Rect(r.x0 - grow, r.y0 - 1, r.x1, r.y1 + 1)
            else:
                r = pymupdf.Rect(r.x0, r.y0 - 1, r.x1 + grow, r.y1 + 1)
        r &= clip
        html = _html_escape(l.zh.strip()).replace("\n", "<br>")
        try:
            spare, scale = pg.insert_htmlbox(r, html, css=_css(l), rotate=l.rotate)
            if spare < 0:   # did not fit even when shrunk: allow more room below
                pg.insert_htmlbox(r + (0, 0, 0, r.height), html, css=_css(l), rotate=l.rotate)
        except Exception as e:  # never lose the figure because of one label
            fig.note += f" label overlay failed: {e};"
    out = out_dir / "images" / f"{fig.name}.png"
    if getattr(fig, "slide", False):
        dpi = min(dpi, 150)          # a whole slide: keeps the PDF/zip size reasonable
    pg.get_pixmap(dpi=dpi, clip=clip).save(str(out))
    fig.out_path = f"images/{out.name}"


# ----------------------------------------------------------------------------- raster
def _border_color(im: Image.Image, box) -> tuple:
    x0, y0, x1, y1 = box
    px = im.load()
    W, H = im.size
    pts = []
    for x in range(max(0, x0 - 3), min(W, x1 + 3)):
        for y in (max(0, y0 - 3), min(H - 1, y1 + 2)):
            pts.append(px[x, y])
    for y in range(max(0, y0 - 3), min(H, y1 + 3)):
        for x in (max(0, x0 - 3), min(W - 1, x1 + 2)):
            pts.append(px[x, y])
    if not pts:
        return (255, 255, 255)
    return tuple(int(statistics.median(c[i] for c in pts)) for i in range(3))


def _text_color(im: Image.Image, box, bg) -> tuple:
    crop = im.crop(box)
    pix = list(crop.getdata())
    if not pix:
        return (0, 0, 0)
    dist = sorted(pix, key=lambda c: -sum(abs(c[i] - bg[i]) for i in range(3)))
    top = dist[: max(1, len(dist) // 12)]
    return tuple(int(statistics.median(c[i] for c in top)) for i in range(3))


def render_raster(fig: Figure, out_dir: Path) -> None:
    labs = [l for l in fig.labels if l.translate and l.zh and l.zh.strip() and l.zh.strip() != l.text
            and l.bbox[2] > l.bbox[0] and l.bbox[3] > l.bbox[1]]
    src = fig.image_path
    if not labs or not src:
        fig.out_path = fig.orig_path
        return
    font_path = cjk_font_path()
    if not font_path:
        fig.note += " no CJK font found for overlay;"
        fig.out_path = fig.orig_path
        return
    im = Image.open(src).convert("RGB")
    draw = ImageDraw.Draw(im)
    for l in labs:
        x0, y0, x1, y1 = (int(round(v)) for v in l.bbox)
        bg = _border_color(im, (x0, y0, x1, y1))
        fg = _text_color(im, (x0, y0, x1, y1), bg)
        draw.rectangle([x0 - 2, y0 - 2, x1 + 2, y1 + 2], fill=bg)
        text = l.zh.strip().replace("\n", " ")
        if l.rotate in (90, 270):
            # draw horizontally on a temp image, then rotate into place
            box_w, box_h = y1 - y0, x1 - x0
        else:
            box_w, box_h = x1 - x0, y1 - y0
        size = max(9, int(box_h * 0.85))
        font = ImageFont.truetype(font_path, size)
        while size > 9 and draw.textlength(text, font=font) > box_w * 1.25:
            size -= 1
            font = ImageFont.truetype(font_path, size)
        tw = draw.textlength(text, font=font)
        if l.rotate in (90, 270):
            tmp = Image.new("RGBA", (int(tw) + 4, size + 6), bg + (255,))
            ImageDraw.Draw(tmp).text((2, 1), text, font=font, fill=fg)
            tmp = tmp.rotate(l.rotate, expand=True)
            cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
            im.paste(tmp, (cx - tmp.width // 2, cy - tmp.height // 2))
            draw = ImageDraw.Draw(im)
        else:
            cx = (x0 + x1) / 2
            tx = max(0, min(im.width - tw, cx - tw / 2))
            ty = y0 + (box_h - size) / 2 - size * 0.1
            draw.text((tx, ty), text, font=font, fill=fg)
    out = out_dir / "images" / f"{fig.name}.png"
    im.save(out)
    fig.out_path = f"images/{out.name}"


def render_figure(fig: Figure, pdf_path: str | None, out_dir: Path, dpi: int) -> None:
    try:
        if fig.kind == "vector" and pdf_path:
            render_vector(fig, pdf_path, out_dir, dpi)
        else:
            render_raster(fig, out_dir)
    except Exception as e:
        print(f"[figure {fig.name}] overlay failed: {e}", file=sys.stderr)
        fig.note += f" overlay failed ({e});"
        fig.out_path = fig.orig_path
