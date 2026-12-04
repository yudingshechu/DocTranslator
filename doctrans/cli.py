"""Command line: python -m doctrans FILE [options]"""
from __future__ import annotations

import argparse
import json
import sys

from .config import PRESETS, Settings, load_settings
from .pipeline import estimate, run


def main(argv=None):
    ap = argparse.ArgumentParser(prog="doctrans", description="Translate PDF / EPUB / HTML / Markdown with an LLM.")
    ap.add_argument("files", nargs="+")
    ap.add_argument("--preset", choices=list(PRESETS), help="provider preset (sets provider/base-url/model)")
    ap.add_argument("--provider", choices=["openai", "anthropic", "mock"])
    ap.add_argument("--base-url")
    ap.add_argument("--api-key", help="or set DOCTRANS_API_KEY / the provider's usual env var")
    ap.add_argument("--model")
    ap.add_argument("--vision-model")
    ap.add_argument("--target", dest="target_lang")
    ap.add_argument("--source", dest="source_lang")
    ap.add_argument("--pages", help='PDF pages, e.g. "1-10,15"')
    ap.add_argument("--layout", choices=["A", "B"], help="A = translation only, B = interleaved bilingual")
    ap.add_argument("--glossary", dest="glossary_path")
    ap.add_argument("--instructions", dest="extra_instructions")
    ap.add_argument("--concurrency", type=int)
    ap.add_argument("--chunk-chars", dest="batch_chars", type=int, help="characters per request (default 3000)")
    ap.add_argument("--pdf-mode", choices=["auto", "document", "slides"],
                    help="PDF layout: auto (landscape decks → slides), document (reflow text), slides")
    ap.add_argument("--no-academic-rules", action="store_true",
                    help="do not send the condensed academic-translation skill with each request")
    ap.add_argument("--out", dest="output_dir")
    for flag in ("figures", "legend", "tables", "term-pass", "pdf", "brackets"):
        ap.add_argument(f"--no-{flag}", action="store_true")
    ap.add_argument("--translate-notes", action="store_true")
    ap.add_argument("--html", action="store_true", help="also write an HTML translation")
    ap.add_argument("--pdf-bilingual", action="store_true",
                    help="also write a two-column bilingual PDF (original | translation)")
    ap.add_argument("--html-bilingual", action="store_true",
                    help="also write a bilingual side-by-side HTML (original | translation)")
    ap.add_argument("--html-layout", choices=["auto", "page", "reading"],
                    help="PDF HTML: auto (two-column papers/scans → reading, slides/single column → page), "
                         "page, or reading")
    ap.add_argument("--translate-references", action="store_true",
                    help="also translate the reference list / bibliography (default: keep original)")
    ap.add_argument("--estimate", action="store_true", help="only extract and estimate size")
    a = ap.parse_args(argv)

    s: Settings = load_settings()
    if a.preset:
        s.apply_preset(a.preset)
    for k in ("provider", "base_url", "api_key", "model", "vision_model", "target_lang", "source_lang",
              "pages", "layout", "glossary_path", "extra_instructions", "concurrency", "output_dir",
              "batch_chars", "pdf_mode"):
        v = getattr(a, k, None)
        if v is not None:
            setattr(s, k, v)
    s.translate_figures = not a.no_figures
    s.figure_legend = not a.no_legend
    s.translate_tables = not a.no_tables
    s.term_pass = not a.no_term_pass
    s.build_pdf = not a.no_pdf
    s.bracket_terms = not a.no_brackets
    s.translate_notes = a.translate_notes
    s.keep_references = not a.translate_references
    s.html_translation = a.html or s.html_translation
    s.pdf_bilingual = a.pdf_bilingual or s.pdf_bilingual
    s.html_bilingual = a.html_bilingual or s.html_bilingual
    if a.html_layout:
        s.html_layout = a.html_layout
    s.academic_rules = not a.no_academic_rules

    for f in a.files:
        if a.estimate:
            print(json.dumps(estimate(f, s), ensure_ascii=False, indent=2))
            continue
        last = [-1.0]

        def prog(frac, msg=""):
            if frac - last[0] >= 0.05 or frac >= 1:
                last[0] = frac
                print(f"[{frac * 100:5.1f}%] {msg}", file=sys.stderr)

        rep = run(f, s, log=print, progress=prog)
        print(json.dumps({k: rep[k] for k in ("markdown", "pdf", "pdf_bilingual", "html", "failed_segments", "usage")},
                         ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
