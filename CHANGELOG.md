# Changelog

## 0.4.0 – 2026-12-04

**Academic journal layouts** (tested on Nature, Science, PNAS, Elsevier, OUP, Annual Reviews, Springer, law reviews, working papers, a printed web page)
- New reading order for any number of columns: columns found from where paragraphs sit; wide items divide bands; figures and tables placed where they stand (column-spanning figures after the text above them, with their source line).
- Footnote zone: small type starting with a note marker, with only small type below; body size measured on the upper half of pages (footnote-heavy law reviews); carried-over footnotes recognised and joined.
- Display formulas rendered as images, never translated (math fonts/symbols, with their "(n)" number).
- Printed web pages (landscape) are documents, not slides; browser headers/footers removed; inline links put back into their lines.
- Rotated margin stamps dropped; fake spaces inside words removed ("go v ernment"); bold recognised from publishers' font names; numbered section headings at body size; frames around a title/abstract no longer make it a figure; reference lists without a heading kept in the original.

**Bilingual PDF**
- New option *Also make a bilingual PDF* (CLI `--pdf-bilingual`; automatic with layout B): two columns, original left, translation right, each paragraph pair starting at the same height; figures/tables side by side; formulas across both columns.

**HTML**
- Larger, more readable text; blue instead of red for titles and accents; toolbar to show both languages, the translation only or the original only, and to change the text size.

**Fixes**
- PDFs failed to compile when the file name had double spaces (or other characters TeX cannot open); every PDF is now compiled under a safe temporary name and renamed.
- HTML: the A−/A+ buttons did not change most of the text (it was sized relative to the page root); they now resize everything.

**Tests**
- Ten more regression tests (three columns, printed web page, display formula, law-review footnotes, publisher font names, broken spaces, margin stamps, framed abstract, awkward file names, HTML text size): 17 in total.


## 0.3.1 – 2026-12-01

**Scanned PDFs with an OCR text layer** (JSTOR, library scans) – previously every page picture was taken for a figure and the translation was typeset over the still-visible original words.
- Detected by invisible text (render mode 3) over a full-page picture; the picture is no longer a figure and the OCR text is translated as body text (Markdown, PDF and HTML).
- OCR font sizes normalised per block; footnote blocks kept together; numbered section headings recognised at body size; drop caps joined.
- Figures whose words are pixels under an invisible OCR layer are repainted instead of overlaid; in page-layout HTML the scanned words under a translation are covered with the paper colour.

**Layout fixes that apply to all PDFs**
- Two-column reading order: a block counts as full width only if it is wide or centred (column boxes that stick out past the middle no longer break the order).
- Running headers/footers: control characters ignored; the bottom zone reaches 12 % so page numbers above repeated stamps are removed.

**HTML layout**
- New setting *HTML layout for PDFs* (Advanced; CLI `--html-layout auto|page|reading`, replaces `--html-reflow`). *Auto* (default): slide decks keep the page layout; papers, two-column articles, scans, books and reports with figures and charts get the reading layout.
- Reading layout: figures and tables as cards with caption above/below as in the document, translated chart clickable for full size, figure text list expandable, sources/notes in small print; bilingual pairs original and translated figures side by side.

**Tests**
- `tests/test_layouts.py`: regression tests on synthetic PDFs for every layout problem fixed so far (no API key needed).


## 0.3.0 – 2026-12-01

**HTML outputs**
- New options *Also make an HTML translation* and *Also make a bilingual HTML* (CLI: `--html`, `--html-bilingual`); **Open HTML** button.
- PDFs keep their page layout: each page is rebuilt from its own background (only the translated text removed by a text-only redaction) with the translation as selectable text in the original boxes, fitted by the browser; translated figures and slides are laid over their area; table cells are placed cell by cell. Bilingual: original page | translated page.
- EPUB/HTML/Markdown – or PDFs with *HTML from PDFs: keep each page's layout* unticked (`--html-reflow`) – get a reading layout; bilingual pairs every block row by row.
- Styled like the project's hand-made comparison pages (Handelsblatt): red-accent header with source line and both titles, collapsible translator's note, *Original | Translation* column header, paragraph pairs with the translation on a warm background, headings as section bands, interview questions in red italics. Light/dark aware, one column on narrow screens.
- PDF extraction now records position, font size, weight and colour of every text block (and table cell boxes) for this.


## 0.2.0 – 2026-11-30

**Slide decks and presentation-style PDFs**
- New *PDF layout* option (UI: Advanced options; CLI: `--pdf-mode auto|document|slides`). *Auto* (default) treats PDFs whose pages are mostly landscape as slides; portrait documents behave as before.
- Slide mode: every page is kept as a picture with the translation typeset into it, followed by the slide title (as a heading) and its bullet points, sentences and notes as normal text. Repeated headers/footers/category names are translated once. Slides are rendered at 150 dpi to keep the PDF small.
- Figure text: wrapped lines of one sentence are joined before translation (only clear wraps; stacked categories, legend entries and table cells stay separate); untranslated numbers inside a re-typeset box are put back; multi-line labels keep their box width.

**Translation robustness**
- Implausibly long or short translations (context leaked into a segment, neighbouring segments merged, content dropped) are re-sent on their own.
- Clearer prompts: the context snippet is fenced as "do not translate"; figure labels must not exchange words.

**Reference lists**
- New option *Keep reference list / bibliography in the original* (on by default; CLI: `--translate-references` to switch off). Recognises more headings (References, Reference list, Works cited, Literaturverzeichnis, Quellen, Références, Bibliografía, 参考文献, 引用文献, 参考資料 …), headings set as plain bold text, and slides titled like that.

**PDF output**
- Glyphs missing from the default Chinese fonts (・ ◼ ❖ ➢) are mapped to available ones.


## 0.1.0 – 2026-11-29

First public version.

**Translation engine**
- PDF, EPUB, HTML/XHTML, Markdown and TXT input; scanned PDF pages via a vision model.
- PDF structure recovery: running headers/footers, one- and two-column reading order, heading levels, lists, footnotes, captions, hyphenation (incl. soft hyphens), paragraphs joined across page and column breaks.
- Text inside figures: vector figures in PDFs translated in place (text-only redaction + typeset translation); raster figures via RapidOCR and repaint; `original → translation` legend under each figure.
- Ruled tables as Markdown tables; unruled tables translated in place as images.
- Condensed academic-translation rules (`doctrans/skill_prompt.md`) sent with every request; 术语（English） on first use with document-wide de-duplication; 【译注】; 译者说明 at the top of every output.
- Glossary support (Markdown table / CSV / TSV / JSON) and an automatic term-extraction pass (`terms.json`); each request carries only the terms occurring in it.
- Chunking: independent requests of ≤ N characters (default 3,000); over-long paragraphs split at sentence boundaries; no chat history.
- Parallel requests, retries with back-off, missing segments re-sent in smaller requests, JSONL cache for resumable runs.
- Layouts A (translation only) and B (bilingual, paragraph by paragraph).
- Markdown → LaTeX (ctex) → PDF via xelatex.

**Providers**
- Anthropic (Claude) via the native SDK; OpenAI-compatible presets for OpenAI, DeepSeek, Qwen/DashScope, Moonshot/Kimi, Zhipu GLM, Google Gemini, GWDG ChatAI (Academic Cloud), OpenRouter, Ollama, and any custom endpoint; Mock provider for free tests.
- Model listing from the provider; `<think>` reasoning blocks stripped; plain-language error messages.

**App**
- Local web UI (Gradio): provider-first layout, editable model names, *List models*, *Test connection*, *Estimate size*, multi-file and folder input, *Open output folder*, *Quit*, built-in bilingual help.
- Double-click launcher with bilingual first-start check (Python, packages, MiKTeX); desktop shortcut; share-package builder.
- Privacy: API keys held in memory only (never written to disk, redacted from errors); no telemetry; local-only server.
