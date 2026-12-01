"""Regression tests for layout problems found on real documents.

Every test builds its own small synthetic PDF (no copyrighted files needed) and checks what
DocTranslator must produce. No API key, no network: the Mock provider / unit functions only.

Run:   python tests/test_layouts.py        (or: python -m pytest tests)
"""
from __future__ import annotations

import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pymupdf  # noqa: E402

from doctrans.config import Settings  # noqa: E402
from doctrans.extract_pdf import _join_drop_caps, _merge_wrapped_labels  # noqa: E402
from doctrans.models import Block, Label  # noqa: E402
from doctrans.pipeline import extract, run  # noqa: E402

LOREM = ("The archives have provided rich new evidence on the economic arrangements of a command "
         "system under a powerful dictator, including the role of the dictator in the making of the "
         "economic system and economic policy, the constraints that limited his power, and the "
         "information flows and incentives that governed the behaviour of economic managers.")


def _settings(**kw) -> Settings:
    s = Settings()
    s.apply_preset("Mock (no API – test layout)")
    s.build_pdf = False
    s.term_pass = False
    for k, v in kw.items():
        setattr(s, k, v)
    return s


def _wrap(text: str, width: int) -> list[str]:
    words, lines, cur = text.split(), [], ""
    for w in words:
        if len(cur) + len(w) + 1 > width and cur:
            lines.append(cur)
            cur = w
        else:
            cur = (cur + " " + w).strip()
    lines.append(cur)
    return lines


def _wrap_pt(text: str, width_pt: float, size: float) -> list[str]:
    """Wrap to a width in points (Helvetica), so lines really reach the given width."""
    words, lines, cur = text.split(), [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if cur and pymupdf.get_text_length(trial, fontsize=size) > width_pt:
            lines.append(cur)
            cur = w
        else:
            cur = trial
    lines.append(cur)
    return lines


def _tmp() -> Path:
    return Path(tempfile.mkdtemp(prefix="doctrans_test_"))


# --------------------------------------------------------------------------- 1. scanned + OCR layer
def make_ocr_scan(path: Path, pages: int = 3) -> None:
    """Pages = a picture of the text (the 'scan') + the same text as an invisible OCR layer,
    plus a repeated download stamp at the bottom – like JSTOR/library scans."""
    out = pymupdf.open()
    for p in range(pages):
        lines = [(50, 80 + 13 * i, l) for i, l in enumerate(_wrap(LOREM + " " + LOREM, 70))]
        stamp = (150, 700, f"This content downloaded from 134.107.202.1 on Fri, 13 Nov 2026 15:2{p}:45 UTC")
        # the "scan": render the text into an image
        src = pymupdf.open()
        sp = src.new_page(width=504, height=742)
        for x, y, t in lines + [stamp]:
            sp.insert_text((x, y), t, fontsize=9)
        pix = sp.get_pixmap(dpi=100)
        page = out.new_page(width=504, height=742)
        page.insert_image(page.rect, pixmap=pix)
        for x, y, t in lines + [stamp]:            # invisible OCR text on top (render mode 3)
            page.insert_text((x, y), t, fontsize=9, render_mode=3)
    out.save(str(path))


def test_ocr_scan_becomes_text():
    d = _tmp()
    pdf = d / "scan.pdf"
    make_ocr_scan(pdf)
    D = extract(str(pdf), _settings(), d / "out", lambda *a: None)
    assert D.ocr_pages == {0, 1, 2}, D.ocr_pages
    assert not [b for b in D.blocks if b.kind == "figure"], "scan pages must not become figures"
    text = " ".join(b.text for b in D.blocks)
    assert "command system" in text.replace("  ", " "), "OCR text must be extracted as body text"
    assert "downloaded from" not in text, "repeated download stamp must be dropped as a footer"


# --------------------------------------------------------------------------- 2. columns
def make_two_columns(path: Path) -> None:
    """Two columns whose left boxes stick out past the page middle (as OCR boxes often do)."""
    out = pymupdf.open()
    page = out.new_page(width=504, height=742)
    # left lines are 245 pt wide → reach x≈295, well past the middle (252) like OCR boxes do
    for col, x, width in (("LEFT", 50, 245), ("RIGHT", 315, 160)):
        y = 80
        for k in "ABC":                                          # three paragraphs per column
            for l in _wrap_pt(f"{col}{k} " + LOREM[:260], width, 9):
                page.insert_text((x, y), l, fontsize=9)
                y += 12
            y += 14
    out.save(str(path))


def test_column_order():
    d = _tmp()
    pdf = d / "cols.pdf"
    make_two_columns(pdf)
    D = extract(str(pdf), _settings(), d / "out", lambda *a: None)
    text = " ".join(b.text for b in D.blocks)
    order = [m for m in re.findall(r"(LEFT[ABC]|RIGHT[ABC])", text)]
    assert order == ["LEFTA", "LEFTB", "LEFTC", "RIGHTA", "RIGHTB", "RIGHTC"], order


# --------------------------------------------------------------------------- 3. slides
def make_slides(path: Path) -> None:
    out = pymupdf.open()
    for p in range(3):
        page = out.new_page(width=720, height=540)
        page.insert_text((40, 60), f"Slide title number {p + 1}: results overview", fontsize=24)
        for i, l in enumerate(_wrap("■ " + LOREM, 95)):
            page.insert_text((40, 110 + 17 * i), l, fontsize=13)
        for i, c in enumerate(["Total (4,838)", "ASEAN (3,009)", "Pakistan (30)", "Australia (125)"]):
            page.draw_rect(pymupdf.Rect(200, 300 + 22 * i, 200 + 80 * (i + 1), 316 + 22 * i), fill=(0, 0, 1))
            page.insert_text((110, 312 + 22 * i), c, fontsize=9)
    out.save(str(path))


def test_slide_deck_detected():
    d = _tmp()
    pdf = d / "slides.pdf"
    make_slides(pdf)
    D = extract(str(pdf), _settings(), d / "out", lambda *a: None)
    figs = [b.figure for b in D.blocks if b.figure]
    assert figs and all(f.slide for f in figs), "landscape deck must be handled as slides"
    f = figs[0]
    assert "Slide title number 1" in " ".join(f.labels[i].text for i in f.title_idx)
    assert any("command system" in f.labels[i].text for i in f.text_idx), "bullet text listed as text"
    cats = [l.text for l in f.labels if "(" in l.text and l.text.endswith(")")]
    assert "ASEAN (3,009)" in cats and "Pakistan (30)" in cats, f"category labels must stay separate: {cats}"


# --------------------------------------------------------------------------- 4. figure labels
def _lab(text, x0, y0, x1, size=8.0):
    return Label(text=text, bbox=(x0, y0, x1, y0 + size * 1.2), size=size)


def test_wrapped_labels_join_but_lists_do_not():
    para = [_lab("Die Industrieproduktion ist gegenüber 2018 um mehr als zwölf", 10, 10, 240),
            _lab("Prozent gesunken und liegt deutlich unter dem Niveau.", 10, 20, 210)]
    merged = _merge_wrapped_labels(para)
    assert len(merged) == 1 and "zwölf Prozent" in merged[0].text, [m.text for m in merged]

    legend = [_lab("Datenverarbeitungsgeräte", 10, 10, 110), _lab("Elektrische Ausrüstungen", 10, 20, 108),
              _lab("Maschinenbau", 10, 30, 60)]
    assert len(_merge_wrapped_labels(legend)) == 3, "legend entries must stay separate"

    counts = [_lab("ASEAN(3,009)", 40, 10, 100), _lab("パキスタン(30)", 52, 20, 100), _lab("台湾(182)", 70, 30, 100)]
    assert len(_merge_wrapped_labels(counts)) == 3, "right-aligned category stack must stay separate"

    bullets = [_lab("◼調査は1987年から実施し、本年度は第39回目。", 10, 10, 200),
               _lab("◼2007年度調査から非製造業も調査対象に追加。", 10, 20, 200)]
    assert len(_merge_wrapped_labels(bullets)) == 2, "separate bullets must stay separate"


# --------------------------------------------------------------------------- 5. drop caps
def test_drop_cap_joined():
    blocks = [Block(kind="para", text="T", page=0), Block(kind="para", text="HE existence of property rights", page=0)]
    out = _join_drop_caps(blocks)
    assert len(out) == 1 and out[0].text.startswith("THE existence"), [b.text for b in out]


# --------------------------------------------------------------------------- 6. full run + HTML
def test_full_run_writes_outputs():
    d = _tmp()
    pdf = d / "scan.pdf"
    make_ocr_scan(pdf, pages=2)
    s = _settings(html_translation=True, html_bilingual=True, output_dir=str(d / "run"))
    r = run(str(pdf), s, log=lambda *a: None)
    assert r["failed_segments"] == 0
    md = Path(r["markdown"]).read_text(encoding="utf-8")
    assert "【译】" in md and "![p0" not in md, "translated text, no page pictures"
    assert len(r["html"]) == 2 and all(Path(h).exists() for h in r["html"])
    bi = Path(r["html"][1]).read_text(encoding="utf-8")
    assert 'class="pair' in bi and 'class="page"' not in bi, "scans get the reading layout in Auto"


def test_html_auto_layout_choice():
    """Auto: slide decks keep the page layout; papers, scans and reports get the reading layout."""
    from doctrans.html_out import choose_page_layout
    d = _tmp()
    cases = {"slides.pdf": (make_slides, True), "scan.pdf": (make_ocr_scan, False),
             "cols.pdf": (make_two_columns, False)}
    for name, (maker, want_page) in cases.items():
        maker(d / name)
        D = extract(str(d / name), _settings(), d / ("o_" + name), lambda *a: None)
        assert choose_page_layout(D, _settings()) is want_page, name
        assert choose_page_layout(D, _settings(html_layout="page")) is True
        assert choose_page_layout(D, _settings(html_layout="reading")) is False


# --------------------------------------------------------------------------- 7. translator sanity
def test_implausible_translation_is_retried():
    from doctrans.translator import Seg, Translator

    calls = []

    class Fake:
        model = "fake"
        usage = {"input": 0, "output": 0, "calls": 0}

        def chat(self, system, user, images=None, max_tokens=0):
            segs = re.findall(r'<seg id="([^"]+)">(.*?)</seg>', user, flags=re.S)
            calls.append(len(segs))
            out = []
            for sid, t in segs:
                if sid == "B2" and len(segs) > 1:
                    t = "leaked context " * 30          # context leaked into a short heading
                out.append(f'<seg id="{sid}">X{t}</seg>')
            return "\n".join(out)

    tr = Translator(_settings(), Fake(), _tmp(), log=lambda *a: None)
    segs = [Seg("B1", "A normal sentence of some length here.", "body"), Seg("B2", "Short heading", "body")]
    tr.run(segs)
    assert segs[1].zh == "XShort heading", segs[1].zh
    assert calls == [2, 1], calls


if __name__ == "__main__":
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    failed = 0
    for name, fn in tests:
        try:
            fn()
            print(f"PASS  {name}")
        except Exception as e:      # noqa: BLE001
            failed += 1
            print(f"FAIL  {name}: {e}")
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    sys.exit(1 if failed else 0)
