"""DocTranslator desktop app (local web page).

Double-click "DocTranslator.bat" (or the desktop shortcut) – the browser opens by itself.
Developers: python app.py
"""
from __future__ import annotations

import os
import queue
import shutil
import socket
import sys
import threading
import time
import traceback
import webbrowser
from dataclasses import fields
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_OUT = HERE / "outputs"
PORT = 7860
URL = f"http://127.0.0.1:{PORT}"

# Started with pythonw (no console window): send output to a log file instead of nowhere.
if sys.stdout is None or sys.stderr is None:
    DEFAULT_OUT.mkdir(exist_ok=True)
    _log = open(DEFAULT_OUT / "app_log.txt", "a", encoding="utf-8", buffering=1)
    sys.stdout = sys.stdout or _log
    sys.stderr = sys.stderr or _log

# No telemetry: Gradio's usage statistics and update check (api.gradio.app), Hugging Face Hub telemetry.
# Must be set before gradio is imported.
os.environ["GRADIO_ANALYTICS_ENABLED"] = "False"
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"

import gradio as gr  # noqa: E402

from doctrans.config import KEY_URLS, PRESETS, TARGET_LANGUAGES, Settings, load_settings, save_settings  # noqa: E402
from doctrans.llm import LLM, friendly_error, list_models  # noqa: E402
from doctrans.pipeline import SUPPORTED, estimate, run  # noqa: E402

S0 = load_settings()
if S0.preset not in PRESETS:
    S0.preset = "DeepSeek"
PROFILES = S0.profiles          # shared, updated as the user switches providers (no keys)
# API keys live only in this dict, in memory, while the program runs. Never written to disk;
# gone when you press Quit (or the computer restarts).
SESSION_KEYS: dict[str, str] = {}
P0 = S0.profile(S0.preset)
HAS_XELATEX = bool(shutil.which("xelatex"))

FIELDS = ["preset", "api_key", "model", "target_lang", "layout", "pages",
          "base_url", "vision_model", "effort", "source_lang",
          "bracket_terms", "translate_figures", "figure_legend", "translate_tables", "translate_notes",
          "term_pass", "ocr_scanned", "build_pdf", "keep_references", "html_translation", "html_bilingual", "pdf_bilingual",
          "html_layout", "glossary_path", "extra_instructions",
          "concurrency", "batch_chars", "academic_rules", "pdf_mode", "output_dir"]


# ----------------------------------------------------------------- helpers
def _settings_from(values: dict) -> Settings:
    s = Settings()
    names = {f.name for f in fields(Settings)}
    for k, v in values.items():
        if k in names and v is not None:
            setattr(s, k, v.strip() if isinstance(v, str) and k in ("api_key", "model", "base_url") else v)
    p = PRESETS.get(s.preset)
    if p:
        s.provider = p["provider"]
    s.concurrency = int(s.concurrency or 4)
    s.batch_chars = int(s.batch_chars or 3000)
    s.profiles = PROFILES
    return s


def _persist(s: Settings) -> None:
    out = s.output_dir
    s.output_dir = ""                       # per-file; never remembered
    try:
        save_settings(s)
    finally:
        s.output_dir = out


def _key_hint(name: str) -> str:
    p = PRESETS[name]
    if p["provider"] == "mock":
        return "Test mode: no key needed, nothing is sent anywhere. Text comes back as 【译】… so you can check the layout."
    if "localhost" in p["base_url"]:
        return "Runs on your own computer (Ollama) – no key needed."
    url = KEY_URLS.get(name)
    link = f"[Get a {name} API key]({url})" if url else "Paste the key your provider gave you."
    env = p.get("env")
    return link + (f" · or set the environment variable `{env}`" if env else "")


def _sources(uploads, local_path) -> list[str]:
    out = []
    for raw in (local_path or "").replace(";", "\n").splitlines():
        p = raw.strip().strip('"')
        if not p:
            continue
        if Path(p).is_dir():
            out += sorted(str(f) for f in Path(p).iterdir() if f.suffix.lower() in SUPPORTED)
        elif Path(p).exists():
            out.append(p)
    for u in uploads or []:
        out.append(u if isinstance(u, str) else u.name)
    return out


def _out_dir(src: str, s: Settings, many: bool) -> Settings:
    base = Path(s.output_dir) if s.output_dir else DEFAULT_OUT
    if not s.output_dir or many:
        s.output_dir = str(base / f"{Path(src).stem[:60]}_translated")
    return s


def _model_choices(name: str, current: str) -> list[str]:
    p = PRESETS[name]
    return list(dict.fromkeys(x for x in (current, p["model"], p["vision_model"]) if x))


# ----------------------------------------------------------------- events
def on_preset(new, old, *vals):
    """Remember what was typed for the previous provider, load what we know for the new one."""
    values = dict(zip(FIELDS, vals))
    if old and old in PRESETS and old != new:
        prev = _settings_from({**values, "preset": old})
        prev.remember_profile()
        SESSION_KEYS[old] = prev.api_key
    s = _settings_from({**values, "preset": new})
    prof = s.profile(new)
    s.base_url, s.model, s.vision_model = prof["base_url"], prof["model"], prof["vision_model"]
    s.api_key = SESSION_KEYS.get(new, "")
    if "concurrency" in PRESETS[new]:
        s.concurrency = PRESETS[new]["concurrency"]
    elif s.concurrency > 8 or old in PRESETS and "concurrency" in PRESETS[old]:
        s.concurrency = 4
    _persist(s)
    choices = _model_choices(new, prof["model"])
    msg = ""
    if s.resolved_api_key() and PRESETS[new]["provider"] != "mock":
        try:                                    # quick: fill the model list if the key is known
            ids = list_models(s, timeout=8)
            choices = list(dict.fromkeys([prof["model"]] + ids))
            msg = f"{len(ids)} models available from this provider (open the Model list or type a name)."
        except Exception:
            pass
    return (new, s.api_key, gr.update(choices=choices, value=prof["model"]),
            prof["base_url"], gr.update(choices=[""] + choices, value=prof["vision_model"]),
            s.concurrency, _key_hint(new), msg)


def do_list_models(*vals):
    s = _settings_from(dict(zip(FIELDS, vals)))
    try:
        ids = list_models(s, timeout=20)
    except Exception as e:
        return gr.update(), gr.update(), "⚠ " + friendly_error(e)
    keep = [s.model] if s.model else []
    return (gr.update(choices=list(dict.fromkeys(keep + ids))),
            gr.update(choices=[""] + ids),
            f"✅ {len(ids)} models available – open the **Model** list to choose: " + ", ".join(ids[:80]))


def do_test(*vals):
    s = _settings_from(dict(zip(FIELDS, vals)))
    if not s.model:
        return "⚠ Type or choose a model name first."
    t0 = time.time()
    try:
        reply = LLM(s).ping()
    except Exception as e:
        return "⚠ " + friendly_error(e)
    _persist(s)
    return (f"✅ Connected to **{s.preset}** with model `{s.model}` "
            f"({time.time() - t0:.1f}s, reply: “{reply[:40]}”). Settings saved.")


def do_estimate(uploads, local_path, *vals):
    srcs = _sources(uploads, local_path)
    if not srcs:
        return "Choose a file first."
    parts = []
    for src in srcs:
        s = _out_dir(src, _settings_from(dict(zip(FIELDS, vals))), len(srcs) > 1)
        try:
            e = estimate(src, s, log=lambda *_: None)
        except Exception as ex:
            parts.append(f"**{Path(src).name}** – error: {ex}")
            continue
        parts.append(f"**{Path(src).name}** — {e['blocks']} blocks, {e['figures']} figures "
                     f"({e['figure_labels']} text items inside figures/tables), {e['characters']:,} characters. "
                     f"≈ {e['approx_input_tokens']:,} input + {e['approx_output_tokens']:,} output tokens "
                     f"in ~{e['requests']} requests.\n  {e['plan']}."
                     + (f"\n  Warnings: {'; '.join(e['warnings'])}" if e["warnings"] else ""))
    return "\n\n".join(parts) + "\n\nMultiply tokens by your model's price per million tokens. Nothing was sent to the provider."


def do_save(*vals):
    s = _settings_from(dict(zip(FIELDS, vals)))
    _persist(s)
    return "Settings saved (provider, models, options – never the API key)."


def do_translate(uploads, local_path, *vals):
    srcs = _sources(uploads, local_path)
    if not srcs:
        yield "Choose a file first: drop it in the box, or paste its path.", None, "", ""
        return
    bad = [Path(x).name for x in srcs if Path(x).suffix.lower() not in SUPPORTED]
    if bad:
        yield f"Unsupported file type: {', '.join(bad)}. Supported: {', '.join(sorted(SUPPORTED))}", None, "", ""
        return
    s0 = _settings_from(dict(zip(FIELDS, vals)))
    if s0.provider != "mock" and "localhost" not in s0.base_url and not s0.resolved_api_key():
        yield "No API key yet: paste your key into the API key box (step 2).", None, "", ""
        return
    if not s0.model:
        yield "No model chosen: type a model name or click 'List models'.", None, "", ""
        return
    _persist(s0)

    lines: list[str] = []
    files: list[str] = []
    preview, last_dir = "", ""
    dl = DEFAULT_OUT / "_downloads"
    dl.mkdir(parents=True, exist_ok=True)
    for n, src in enumerate(srcs, 1):
        s = _out_dir(src, _settings_from(dict(zip(FIELDS, vals))), len(srcs) > 1)
        head = f"[{n}/{len(srcs)}] " if len(srcs) > 1 else ""
        lines.append(f"{head}▶ {Path(src).name}")
        q: queue.Queue = queue.Queue()
        result: dict = {}

        def worker(src=src, s=s, q=q, result=result):
            try:
                result["r"] = run(src, s, log=lambda *a: q.put(("log", " ".join(map(str, a)))),
                                  progress=lambda f, m="": q.put(("prog", f"[{f * 100:5.1f}%] {m}")))
            except Exception as e:
                q.put(("log", f"ERROR: {friendly_error(e)}\n{traceback.format_exc(limit=2)}"))
            finally:
                q.put(("end", None))

        threading.Thread(target=worker, daemon=True).start()
        status = ""
        while True:
            kind, msg = q.get()
            if kind == "end":
                break
            if kind == "log":
                lines.append(head + msg)
            else:
                status = head + msg
            yield "\n".join(lines[-200:] + ([status] if status else [])), files or None, last_dir, preview
        r = result.get("r")
        if not r:
            continue
        out_dir = Path(r["output_dir"])
        last_dir = str(out_dir)
        zip_path = shutil.make_archive(str(dl / out_dir.name), "zip", root_dir=out_dir)
        for p in (r["markdown"], r.get("pdf"), r.get("pdf_bilingual")):
            if p:
                files.append(str(shutil.copy2(p, dl / Path(p).name)))
        files.append(zip_path)
        md = Path(r["markdown"]).read_text(encoding="utf-8")
        if DEFAULT_OUT in out_dir.parents:
            md = md.replace("](images/", f"](/gradio_api/file={out_dir.as_posix()}/images/")
        preview = md[:200000]
        lines.append(f"{head}✅ Done → {out_dir}" + ("" if r.get("pdf") or not s.build_pdf else
                                                    "  (no PDF: xelatex missing or failed – Markdown is ready)"))
        if r["failed_segments"]:
            lines.append(f"{head}⚠ {r['failed_segments']} passages failed and were left in the original. "
                         "Click Translate again – finished passages are reused, only the failures are retried.")
        yield "\n".join(lines[-200:]), files, last_dir, preview
    yield "\n".join(lines[-200:] + ["", "All done. Click 'Open output folder' to see the files."]), \
        files or None, last_dir, preview


def do_open_folder(last_dir):
    target = Path(last_dir) if last_dir and Path(last_dir).exists() else DEFAULT_OUT
    target.mkdir(parents=True, exist_ok=True)
    os.startfile(str(target))
    return f"Opened {target}"


def do_open_html(last_dir):
    d = Path(last_dir) if last_dir and Path(last_dir).exists() else None
    pages = sorted(d.glob("*.html")) if d else []
    if not pages:
        return ("No HTML yet: tick *Also make an HTML translation* or *Also make a bilingual HTML* "
                "and translate (or translate again – finished passages are reused for free).")
    for p in pages:
        os.startfile(str(p))
    return "Opened " + ", ".join(p.name for p in pages)


def do_quit():
    # Exit a moment later so this request can finish; the page itself was already replaced (QUIT_JS).
    threading.Timer(1.5, lambda: os._exit(0)).start()


# Replace the whole page with a plain "stopped" screen before the server goes away, so the
# browser does not show Gradio's "connection lost / error" messages afterwards.
QUIT_JS = """() => { setTimeout(() => { document.documentElement.innerHTML =
  '<head><title>DocTranslator stopped</title></head>' +
  '<body style="font-family:system-ui,sans-serif;display:flex;align-items:center;justify-content:center;' +
  'height:100vh;margin:0;background:#f8fafc;color:#1e293b"><div style="text-align:center">' +
  '<h2>DocTranslator has stopped</h2><p>You can close this tab.<br>' +
  'To start again, double-click the DocTranslator icon on your desktop.</p></div></body>'; }, 400); }"""


def _help(name: str) -> str:
    """Help page shown by the Help button (docs/help_en.md, docs/help_zh.md)."""
    p = HERE / "docs" / name
    return p.read_text(encoding="utf-8") if p.exists() else "See INSTALL.txt in the program folder."


HELP_EN, HELP_ZH = _help("help_en.md"), _help("help_zh.md")
HELP_LABEL, HELP_HIDE = "📖 Help / 使用说明", "✕ Hide help / 收起"


# ----------------------------------------------------------------- layout
CSS = """
.step h3 {margin-bottom: 0}
footer {display: none !important}
.header-row {align-items: center}
.help-btn {align-self: center; flex-grow: 0 !important}
.help-panel .tabitem, .help-panel .prose {padding: 4px 12px}
.help-panel table {font-size: 0.92em}
"""

with gr.Blocks(title="DocTranslator", analytics_enabled=False) as demo:
    with gr.Row(elem_classes="header-row"):
        gr.Markdown("# DocTranslator\nTranslate PDF · EPUB · HTML · Markdown — body text, tables and the text "
                    "inside figures.  **1** choose a file → **2** choose a provider and paste your key → "
                    "**3** click Translate.")
        help_btn = gr.Button(HELP_LABEL, variant="secondary", scale=0, min_width=230, elem_classes="help-btn")
    with gr.Group(visible=False, elem_classes="help-panel") as help_box:
        with gr.Tabs():
            with gr.Tab("English"):
                gr.Markdown(HELP_EN)
            with gr.Tab("中文"):
                gr.Markdown(HELP_ZH)
        help_close = gr.Button("Close help / 关闭说明", variant="secondary")
    help_open = gr.State(False)
    last_dir = gr.State("")
    prev_preset = gr.State(S0.preset)
    with gr.Row():
        with gr.Column(scale=1):
            gr.Markdown("### 1 · File", elem_classes="step")
            uploads = gr.File(label="Drop one or more files here", file_types=list(SUPPORTED),
                              type="filepath", file_count="multiple")
            local_path = gr.Textbox(label="…or paste a file / folder path (large files: faster than uploading)",
                                    placeholder=r"D:\Books\paper.pdf")
            with gr.Row():
                target_lang = gr.Dropdown(TARGET_LANGUAGES, value=S0.target_lang, label="Translate into",
                                          allow_custom_value=True)
                layout = gr.Radio(["A", "B"], value=S0.layout, label="Layout",
                                  info="A = translation only · B = original + translation")
            pages = gr.Textbox(label="PDF pages (blank = all)", value="", placeholder="e.g. 1-10, 15")
            with gr.Row():
                html_translation = gr.Checkbox(S0.html_translation, label="Also make an HTML translation",
                                               info="Opens in any browser; PDFs keep their page layout.")
                html_bilingual = gr.Checkbox(S0.html_bilingual, label="Also make a bilingual HTML",
                                             info="Original and translation side by side.")
                pdf_bilingual = gr.Checkbox(S0.pdf_bilingual and HAS_XELATEX, interactive=HAS_XELATEX,
                                            label="Also make a bilingual PDF",
                                            info="Two columns: original | translation, paragraph by paragraph.")
        with gr.Column(scale=1):
            gr.Markdown("### 2 · Provider", elem_classes="step")
            preset = gr.Dropdown(list(PRESETS), value=S0.preset, label="AI provider")
            api_key = gr.Textbox(label="API key", type="password", value="",
                                 placeholder="paste your key here – kept in memory only, never saved",
                                 html_attributes=gr.InputHTMLAttributes(autocomplete="off", spellcheck=False))
            key_hint = gr.Markdown(_key_hint(S0.preset))
            model = gr.Dropdown(_model_choices(S0.preset, P0["model"]), value=P0["model"], label="Model",
                                allow_custom_value=True,
                                info="Pick from the list or type any model name your provider offers.")
            with gr.Row():
                list_btn = gr.Button("List models", size="sm")
                test_btn = gr.Button("Test connection", size="sm")
            conn_msg = gr.Markdown()

    with gr.Accordion("Advanced options", open=False):
        with gr.Row():
            with gr.Column():
                base_url = gr.Textbox(label="Base URL (only change for Custom / self-hosted servers)",
                                      value=P0["base_url"])
                vision_model = gr.Dropdown([""] + _model_choices(S0.preset, P0["vision_model"]),
                                           value=P0["vision_model"], allow_custom_value=True,
                                           label="Vision model (only for scanned pages / text in photos; blank = none)")
                effort = gr.Dropdown(["", "low", "medium", "high"], value=S0.effort,
                                     label="Effort (Claude only; blank = default)")
                source_lang = gr.Textbox(label="Source language", value=S0.source_lang)
                pdf_mode = gr.Dropdown([("Auto (landscape decks → slides)", "auto"),
                                        ("Document – reflow text, figures in place", "document"),
                                        ("Slides – keep each page's layout", "slides")],
                                       value=S0.pdf_mode if S0.pdf_mode in ("auto", "document", "slides") else "auto",
                                       label="PDF layout",
                                       info="Slides: each page becomes a translated image of the slide, "
                                            "followed by its title and main text.")
                with gr.Row():
                    concurrency = gr.Number(S0.concurrency, label="Parallel requests", precision=0,
                                            info="Lower this if you see rate-limit errors.")
                    batch_chars = gr.Number(S0.batch_chars, label="Characters per request", precision=0,
                                            info="Document is cut into pieces of this size; one request each. "
                                                 "Smaller = safer for weak models.")
            with gr.Column():
                academic_rules = gr.Checkbox(S0.academic_rules,
                                             label="Academic translation rules (skill) with every request",
                                             info="Condensed academic-translation skill, editable in "
                                                  "doctrans/skill_prompt.md")
                translate_figures = gr.Checkbox(S0.translate_figures, label="Translate text inside figures")
                figure_legend = gr.Checkbox(S0.figure_legend, label="List original → translation under figures")
                translate_tables = gr.Checkbox(S0.translate_tables, label="Translate tables")
                bracket_terms = gr.Checkbox(S0.bracket_terms, label="术语（English） on first use")
                translate_notes = gr.Checkbox(S0.translate_notes, label="Translate footnotes / endnotes")
                keep_references = gr.Checkbox(S0.keep_references,
                                              label="Keep reference list / bibliography in the original")
                html_layout = gr.Dropdown(
                    [("Auto – two-column papers & scans: reading; slides & single column: page", "auto"),
                     ("Page layout – rebuild every page", "page"),
                     ("Reading layout – plain text, paragraph by paragraph", "reading")],
                    value=S0.html_layout if S0.html_layout in ("auto", "page", "reading") else "auto",
                    label="HTML layout for PDFs")
                term_pass = gr.Checkbox(S0.term_pass, label="Build a term list first (more consistent terms)")
                ocr_scanned = gr.Checkbox(S0.ocr_scanned, label="Transcribe scanned pages with vision model")
                build_pdf = gr.Checkbox(S0.build_pdf and HAS_XELATEX, interactive=HAS_XELATEX,
                                        label="Also make a PDF" + ("" if HAS_XELATEX else
                                                                   " (needs MiKTeX/TeX Live – not found)"))
        glossary_path = gr.Textbox(label="Glossary file (.md table / .csv / .json)", value=S0.glossary_path)
        extra_instructions = gr.Textbox(label="Extra instructions to the translator", lines=2,
                                        value=S0.extra_instructions,
                                        placeholder="e.g. Render 'Standort' as 区位. Keep German decimal commas.")
        output_dir = gr.Textbox(label="Output folder (blank = DocTranslator\\outputs)", value="")
        with gr.Row():
            save_btn = gr.Button("Save settings", size="sm")
            save_msg = gr.Markdown()

    gr.Markdown("### 3 · Translate", elem_classes="step")
    with gr.Row():
        est_btn = gr.Button("Estimate size (free)")
        go_btn = gr.Button("Translate", variant="primary", scale=2)
        open_btn = gr.Button("Open output folder")
        html_btn = gr.Button("Open HTML")
    est_out = gr.Markdown()
    log_box = gr.Textbox(label="Progress", lines=12, max_lines=30, autoscroll=True)
    files_out = gr.File(label="Results (click to download)", file_count="multiple")
    with gr.Accordion("Preview", open=False):
        preview = gr.Markdown()
    with gr.Row():
        gr.Markdown("Settings are saved automatically – **never your API key**: it stays in memory only and "
                    "is gone after Quit, so paste it again next time. **Quit** stops the program (and any running "
                    "translation). Closing the tab only hides the page: the program – and a running "
                    "translation – keeps going in the background.")
        quit_btn = gr.Button("Quit DocTranslator", size="sm", variant="stop", scale=0)

    comps = [preset, api_key, model, target_lang, layout, pages, base_url, vision_model, effort, source_lang,
             bracket_terms, translate_figures, figure_legend, translate_tables, translate_notes, term_pass,
             ocr_scanned, build_pdf, keep_references, html_translation, html_bilingual, pdf_bilingual, html_layout,
             glossary_path, extra_instructions, concurrency, batch_chars,
             academic_rules, pdf_mode, output_dir]
    assert len(comps) == len(FIELDS)
    preset.change(on_preset, [preset, prev_preset] + comps,
                  [prev_preset, api_key, model, base_url, vision_model, concurrency, key_hint, conn_msg])
    list_btn.click(do_list_models, comps, [model, vision_model, conn_msg])
    test_btn.click(do_test, comps, conn_msg)
    save_btn.click(do_save, comps, save_msg)
    est_btn.click(do_estimate, [uploads, local_path] + comps, est_out)
    go_btn.click(do_translate, [uploads, local_path] + comps, [log_box, files_out, last_dir, preview])
    open_btn.click(do_open_folder, last_dir, est_out)
    html_btn.click(do_open_html, last_dir, est_out)
    quit_btn.click(do_quit, None, None, js=QUIT_JS)
    help_btn.click(lambda o: (gr.update(visible=not o), not o, gr.update(value=HELP_LABEL if o else HELP_HIDE)),
                   help_open, [help_box, help_open, help_btn])
    help_close.click(lambda: (gr.update(visible=False), False, gr.update(value=HELP_LABEL)),
                     None, [help_box, help_open, help_btn])
    # Ask the browser not to offer saving / autofilling the key in its password manager.
    demo.load(None, None, None, js="() => { document.querySelectorAll('input[type=password]').forEach("
                                   "i => { i.setAttribute('autocomplete', 'new-password'); "
                                   "i.setAttribute('data-lpignore', 'true'); }); }")


def _already_running() -> bool:
    with socket.socket() as sock:
        sock.settimeout(0.5)
        return sock.connect_ex(("127.0.0.1", PORT)) == 0


if __name__ == "__main__":
    if _already_running():          # second double-click: just show the open app
        webbrowser.open(URL)
        sys.exit(0)
    DEFAULT_OUT.mkdir(exist_ok=True)
    demo.queue().launch(inbrowser=True, server_name="127.0.0.1", server_port=PORT,
                        allowed_paths=[str(DEFAULT_OUT)], css=CSS)
