# DocTranslator

**English** | [简体中文](README.zh-CN.md)

**Translate whole documents with an LLM of your choice — body text, headings, tables *and the text inside figures* — into a clean Markdown file and a typeset PDF.**

DocTranslator is a small local app for translating **PDF, EPUB, HTML and Markdown/TXT** files, built for scholarly and professional texts such as papers, book chapters and reports. It runs on your own computer as a web page in your browser. You bring an API key from any supported provider (GWDG/KISSKI, DeepSeek, OpenAI, Anthropic Claude, Qwen, Kimi, Zhipu, Gemini, OpenRouter, a local Ollama model …). The app handles extraction, chunking, prompting, figure overlay, assembly and PDF typesetting.

It was written for translating academic texts into **Chinese** with an academic-translation convention set: 术语（English） on first use, 【译注】 flags and a 译者说明.
**It also translates into other languages:** choose English, 繁體中文, 日本語, Deutsch or Français in the app, or type any other language. Source documents can be in any language the model understands. The Chinese-specific conventions (bracketed terms, Chinese renderings) are applied only when the target is Chinese or Japanese.

---

## Contents

- [Features](#features)
- [Quick start (Windows)](#quick-start-windows)
- [Using the app](#using-the-app)
- [How it works](#how-it-works)
- [Supported providers](#supported-providers)
- [Translation conventions](#translation-conventions)
- [Output files](#output-files)
- [Command line](#command-line)
- [Configuration files](#configuration-files)
- [Privacy and security](#privacy-and-security)
- [Limitations](#limitations)
- [Troubleshooting](#troubleshooting)
- [Sharing with others](#sharing-with-others)
- [Project structure](#project-structure)
- [Development](#development)
- [Acknowledgements](#acknowledgements)
- [License](#license)

---

## Features

| | |
|---|---|
| **Input formats** | PDF (text layer), scanned PDFs with an OCR text layer (JSTOR, library scans), scanned pages without text (via a vision model), EPUB, HTML/XHTML, Markdown, TXT |
| **Everything is translated** | Body text, headings, lists, quotations, table cells, figure and table captions, and the **text inside figures** (axis titles, legends, labels) |
| **Figures stay figures** | Vector charts in PDFs: original text removed, translation typeset at the same position, size, colour and angle. Raster images: text found by OCR and repainted. A legend under each figure lists `original → translation` |
| **Slide decks** | Presentation-style PDFs (landscape pages full of charts and text boxes) are detected automatically: every slide is kept as a picture with the translation typeset into it, followed by the slide title and its main text as readable, searchable paragraphs |
| **Tables** | Ruled tables become real Markdown tables. Unruled tables are translated in place as images, so their layout survives |
| **Academic conventions built in** | A condensed academic-translation rule set is sent with every request: faithful and complete, consistent terminology, 术语（English） on first use, 【译注】 for errors in the source, standard Chinese renderings, maths and numbers untouched, bibliography left in the original |
| **Consistent terminology** | Your glossary plus an automatic term-extraction pass (`terms.json`, editable). Each request gets only the terms that occur in its own piece |
| **Long documents, weak models** | The document is cut into pieces and the model is called once per piece. No growing chat history, so the context window never fills up |
| **Robust and resumable** | Parallel requests, automatic retries, missing segments re-sent in smaller requests, and every finished passage cached: re-running only pays for what is missing |
| **Journal layouts** | One, two or three columns, sidebars and boxes (Nature, Science, PNAS, Elsevier, OUP, Annual Reviews, Springer), law reviews with half-page footnotes, working papers, and web pages saved with *Print → Save as PDF*. Margin stamps ("Downloaded from …"), running heads and page numbers are removed |
| **Formulas** | Display formulas are cut out of the page as images and never translated; inline maths stays as written |
| **Two layouts** | A = translation only · B = original paragraph followed by its translation |
| **HTML outputs** (optional) | A translated HTML and/or a bilingual side-by-side HTML. Papers, books, scans and reports get a clean reading layout: paragraphs in order, headings as section bands, every figure and table as a card with its caption (where the document has it), the translated chart (click for full size) and its text list; the bilingual file pairs every paragraph, figure and table with its original. Slide decks keep their page layout (original slide | translated slide) |
| **PDF output** | Markdown → LaTeX (ctex) → PDF via xelatex, with a 译者说明 box, tables, figures and figure legends. Optional **bilingual PDF**: two columns, original left and translation right, every paragraph pair starting at the same height; figures and tables side by side, formulas across both columns |
| **Any OpenAI-compatible API, plus Claude** | Presets for common providers. Model names can always be typed by hand; **List models** fetches the current ones |
| **No command line needed** | Double-click to start, a desktop icon, a browser UI, a bilingual first-start check and a built-in help page |
| **Private by design** | Runs locally. API keys are never written to disk. No telemetry. Documents go only to the provider you choose |
| **Free test mode** | The *Mock* provider exercises the whole pipeline (extraction, overlay, PDF) without any API call |

---

## Quick start (Windows)

### Requirements

| Requirement | Needed for | Notes |
|---|---|---|
| **Python 3.10 – 3.13** | everything | Tested with 3.13. From [python.org](https://www.python.org/downloads/). Tick **"Add python.exe to PATH"** during setup |
| Internet on first start | installing packages | About 300 MB of Python packages, installed automatically once (see [`requirements.txt`](requirements.txt)) |
| An **API key** | real translations | From your provider of choice. Not needed for the free *Mock* test mode |
| **MiKTeX** (optional) | PDF output | From [miktex.org](https://miktex.org/download). In *MiKTeX Console → Settings* choose **"Always install missing packages on-the-fly"**. Without it you still get Markdown plus translated figures. TeX Live also works |

### Install and start

1. Download or clone this repository and unzip it anywhere, e.g. `Documents\DocTranslator`.
   If you downloaded a zip, first right-click it → *Properties* → tick *Unblock* to avoid Windows security prompts.
2. Double-click **`DocTranslator.bat`**.
   - **First start:** a window shows the requirements in English and Chinese, checks Python, installs the packages and warns if MiKTeX is missing.
   - **After that:** your browser opens the app at `http://127.0.0.1:7860`.
3. Optional: double-click **`Create desktop shortcut.bat`** for a desktop icon. Run it again if you move the folder.

The detailed bilingual guide is [`INSTALL.txt`](INSTALL.txt). A short version, in English and Chinese, is always available in the app under **📖 Help / 使用说明**.

<details>
<summary>macOS / Linux (manual start)</summary>

The code is mostly cross-platform, but the launcher, shortcut and "Open output folder" button are Windows-only.

```bash
python3 -m pip install -r requirements.txt
python3 -m pip install -r requirements-optional.txt   # optional OCR
python3 app.py                                        # opens http://127.0.0.1:7860
```

For PDF output install TeX Live (with `ctex`) so that `xelatex` is on the PATH.
</details>

---

## Using the app

![workflow](https://img.shields.io/badge/1-file-blue) → ![workflow](https://img.shields.io/badge/2-provider%20%2B%20key-blue) → ![workflow](https://img.shields.io/badge/3-Translate-green)

1. **File**: drop one or more files into the page, or paste a file path or a **folder path** (every supported file in it is translated). For large files a path is faster than uploading.
2. **Provider**: pick the AI provider, paste your API key and choose or type a model name.
   - **List models** asks the provider which models your key can use.
   - **Test connection** sends one tiny request to check the key and model, and explains errors in plain language.
   - A *Get a … API key* link takes you to the right page for each provider.
3. **Translate**: progress is shown live. Results appear for download, and **Open output folder** shows them on disk.

Other controls:

| Control | What it does |
|---|---|
| **Estimate size (free)** | Extracts the document and reports characters, figures, the number of requests and approximate tokens. Nothing is sent to the provider |
| **Translate into** | Target language (简体中文, 繁體中文, English, 日本語, Deutsch, Français, or type another) |
| **Layout** | A = translation only · B = original + translation, paragraph by paragraph |
| **PDF pages** | Translate a page range only, e.g. `1-10, 15` |
| **Also make a bilingual PDF** | `<name>_对照.pdf`: original \| translation in two aligned columns (also made automatically with layout B) |
| **Also make an HTML translation / a bilingual HTML** | Extra outputs that open in any browser (see [Output files](#output-files)). **Open HTML** opens them after a run |
| **PDF layout** (Advanced) | *Auto* (default): landscape decks → slides, everything else → document. *Document*: text is re-flowed, figures translated in place. *Slides*: every page kept as a translated picture plus its text |
| **Advanced options** | PDF layout, base URL, vision model, Claude effort, source language, parallel requests, characters per request, academic rules on/off, figure/table/footnote switches, reference list on/off, term pass, PDF on/off, glossary file, extra instructions, output folder |
| **📖 Help / 使用说明** | Shows the bilingual guide at any time |
| **Quit DocTranslator** | Stops the program, including a running translation. Closing the browser tab only hides the page: the program and any running translation keep going in the background, and a double-click on the icon reopens the page |

Settings such as provider, model per provider and options are saved automatically. **The API key is not saved.** Paste it again after each start.

---

## How it works

```text
 Input file (PDF / EPUB / HTML / Markdown / TXT)
   │
   ▼
 1. Extract ─────────── headings, paragraphs, lists, notes, tables,
   │                     figures + every text label inside them
   ▼
 2. Scans & images ──── scanned page → vision model transcribes it
   │                     raster figure → RapidOCR finds the text
   ▼
 3. Terminology ─────── your glossary + model-extracted terms → terms.json
   │
   ▼
 4. Chunk ───────────── pieces of ≤ N characters (default 3,000),
   │                     long paragraphs split at sentence ends
   ▼
 5. Translate ───────── one independent request per piece:
   │                     rules + terms in this piece + short context + piece
   ▼
 6. Check & retry ───── missing segments re-sent; every result cached
   │
   ▼
 7. Re-assemble ─────── paragraphs joined, figures re-drawn with translated text
   │
   ▼
 Markdown (+ 译者说明, tables, figures, legends)  →  LaTeX  →  PDF
```

### 1. Extraction

- **PDF** ([`extract_pdf.py`](doctrans/extract_pdf.py), PyMuPDF): reads the text layer with positions and fonts.
  - Removes running headers, footers and page numbers.
  - Detects one or two columns and puts the text in reading order.
  - Classifies heading levels from font sizes and finds lists, footnotes and figure/table captions.
  - Repairs hyphenation, including soft hyphens.
  - Joins paragraphs across column and page breaks.
  - Figures are found from embedded images and from clusters of vector drawings, and expanded to include their nearby labels. Every text span inside a figure becomes a *label* with its exact box, size, colour, weight and rotation.
  - Ruled tables are read cell by cell.
  - **Columns** are found from where the paragraphs actually sit, so one, two, three or more columns and sidebars work. Wide items (title, abstract) divide the page into bands; inside a band each column is read top to bottom. Figures and tables are placed where they stand on the page; a figure across the columns comes after the text above it, with its source line.
  - **Footnotes**: a small-type block that starts with a note marker, with only small type below it in its column, starts the footnote zone – also when notes fill half the page (law reviews) and outweigh the body text. Footnotes continued from the previous page are recognised and joined.
  - **Clean-up**: rotated margin stamps ("Downloaded from …") and browser print headers/footers are dropped; fake spaces inside words ("go v ernment") are removed; bold is recognised from publishers' font names ("….B"); numbered section headings set in body type ("2.1 Data") are recognised; inline links and superscripts are put back into their line; drop caps are joined; frames and rules around a title or abstract do not make it a figure.
  - **Display formulas** (blocks set in math fonts or symbols, with their "(n)" number) are rendered as images and never translated.
  - **Landscape pages** are slides only when they carry little running text; printed web pages and landscape reports are documents.
  - Pages without a text layer are flagged as *scanned*.
  - **Scans with an OCR text layer** (JSTOR and library downloads, "searchable PDF" scans) are recognised by their invisible text (render mode 3) over a full-page picture. The picture is not treated as a figure; the OCR text is translated as normal body text. Because OCR guesses a font size per line, sizes are normalised per block, footnote blocks are kept together, and numbered section headings ("2.1 Stalin as Dictator") are recognised even when they are no larger than body text.
  - Figures whose words are pixels of a picture with an invisible OCR layer are repainted (like photos) instead of overlaid, so translation and original never overlap.
  - Drop caps ("T" + "HE existence…") are joined; running headers/footers include stamps repeated on every page (e.g. "This content downloaded from … UTC") and page numbers sitting above them.
- **Slide decks** (PDF layout *Auto* with mostly landscape pages, or *Slides*): reflowing a slide destroys it, so each page is handled as one picture.
  - All text on the page becomes overlay labels. Lines that are wrapped parts of one sentence are joined first, so whole sentences are translated (a line is a wrap only if it runs to the edge of its text box, does not end a sentence and the next line does not start a new bullet or number). Stacked category names, legend entries and table cells stay separate so each translation stays next to its bar or row.
  - The slide title (largest text near the top) becomes a heading; bullet points, sentences and notes are also written below the picture as normal text.
  - Headers, footers and category names that repeat across slides are translated once.
- **EPUB / HTML** ([`extract_html.py`](doctrans/extract_html.py)): follows the EPUB spine and maps HTML structure (headings, paragraphs, lists, quotes, tables, images, footnote containers) to the same block model.
- **Markdown / TXT** ([`extract_md.py`](doctrans/extract_md.py)): parsed directly; local images become figures.

What was extracted is saved as `<name>_source.md`, so you can check it.

### 2. Scans and raster figures

- **Scanned pages** are sent as images to the *vision model*, which transcribes them to Markdown before translation.
- **Raster figures** (PNG/JPG charts, photos with text) are read with RapidOCR. If RapidOCR is not installed, the vision model lists the text for the legend instead.

### 3. Terminology

- Entries from your glossary file that actually occur in the document are collected.
- A **term pass** sends one request with a sample of the document, asking for 20–80 key terms and their renderings. The result is saved as `terms.json`. Edit it and re-run to force your own renderings.
- Each translation request then carries **only the terms that occur in that piece**, at most 40.

### 4. Chunking: one request per piece

The document is cut into pieces of at most **Characters per request** (default 3,000). The model is called **once per piece**, and the calls are **independent**: there is no chat history, so nothing builds up in the model's context however long the book is. Each request contains:

1. The **background rules**: a condensed academic-translation convention set plus the output protocol (about 3,300 characters, identical for every request, so providers that cache prompts reuse it cheaply).
2. The **terminology** for this piece.
3. About **300 characters of the preceding text**, for continuity only, not translated.
4. The **piece itself**, as numbered `<seg id="…">` segments.

Paragraphs longer than the limit are split at sentence boundaries and joined again after translation. Figure and table labels are sent in their own requests together with the figure caption, so short labels are translated concisely and in context. Requests run in parallel (*Parallel requests*, default 4; 2 for GWDG).

For small models (8B class) set *Characters per request* to 1,000–1,500. For large models 3,000–6,000 is fine.

### 5. Validation, retries and cache

- Every reply is checked for the expected segment ids.
- A translation that is implausibly long or short for its source (for example, the context snippet leaked into a heading, or a weak model merged neighbouring segments) is re-sent on its own.
- Missing or truncated segments are re-sent, the request halved each time.
- Network errors and rate limits (429) are retried with back-off.
- Every translated segment is stored in `<output>/.cache/translations.jsonl`. A crash, a quota stop or a re-run after editing `terms.json` only pays for what is missing.
- Changing the background rules or extra instructions changes the cache key, so the affected passages are translated again.
- Segments that still fail are kept in the original language and counted in the 译者说明 and `report.json`.

### 6. Figures back in place

- **Vector figures** (most journal and report PDFs) ([`figures.py`](doctrans/figures.py)): the original glyphs are removed with a *text-only redaction*, so lines, bars and colours stay untouched. The translation is typeset into the same box with the same colour, weight and rotation, shrunk if needed. The region is then rendered to PNG.
- **Raster figures**: each OCR box is filled with the local background colour and the translation is drawn with a CJK font.
- **What is never sent:** numbers, years, units and tick labels.
- **What is kept:** the untouched original as `images/*_orig.png`, plus a legend under each figure listing `original → translation`.

### 7. Assembly and output

- Translations are put back into the document structure.
- For CJK targets, the 术语（English） brackets are kept only at their **first occurrence in the whole document**.
- [`writer.py`](doctrans/writer.py) writes the Markdown with a 译者说明 at the top: model, date, scope, conventions and any source-quality warnings.
- [`latex.py`](doctrans/latex.py) converts it to LaTeX (ctex) and compiles it twice with xelatex.

---

## Supported providers

| Preset | Default model | Key | Notes |
|---|---|---|---|
| GWDG ChatAI (Academic Cloud) | `qwen3.5-397b-a17b` | [KISSKI LLM service](https://kisski.gwdg.de/en/leistungen/2-02-llm-service) | Free for many German academic users. Low rate limits, so 2 parallel requests. `<think>` reasoning is stripped |
| DeepSeek | `deepseek-chat` | [platform.deepseek.com](https://platform.deepseek.com/api_keys) | No vision model |
| OpenAI | `gpt-4.1` | [platform.openai.com](https://platform.openai.com/api-keys) | |
| Anthropic (Claude) | `claude-opus-5-5` | [console.anthropic.com](https://console.anthropic.com/settings/keys) | Native SDK, prompt caching of the background rules, optional *effort* |
| Qwen / DashScope (阿里云百炼) | `qwen-plus` | [bailian.console.aliyun.com](https://bailian.console.aliyun.com/?apiKey=1) | Vision: `qwen-vl-max` |
| Moonshot / Kimi | `moonshot-v1-32k` | [platform.moonshot.cn](https://platform.moonshot.cn/console/api-keys) | No vision model |
| Zhipu GLM (智谱) | `glm-4-plus` | [open.bigmodel.cn](https://open.bigmodel.cn/usercenter/apikeys) | Vision: `glm-4v-plus` |
| Google Gemini | `gemini-2.5-flash` | [aistudio.google.com](https://aistudio.google.com/apikey) | Via the OpenAI-compatible endpoint |
| OpenRouter | (type one) | [openrouter.ai](https://openrouter.ai/keys) | Many models behind one key |
| Ollama (local) | `qwen2.5:14b` | none | Runs on your own machine. Use small *Characters per request* |
| Custom (OpenAI-compatible) | (type one) | yours | Any server that speaks the OpenAI chat API (vLLM, LM Studio, institutional gateways …) |
| Mock | — | none | No API. Returns 【译】… so you can test layout, figures and PDF for free |

Model names change often. The presets are only defaults: **type any model name**, or click **List models**.
The *vision model* is only used for scanned pages, and for raster figures when RapidOCR is not installed.

---

## Translation conventions

With *Academic translation rules* on (default), every request carries [`doctrans/skill_prompt.md`](doctrans/skill_prompt.md), a condensed version of an academic-translation skill (about 1,800 characters):

- **A. Faithful and complete**: no summarising, skipping, merging or reordering.
- **B. Terminology**: one source term gets one rendering throughout, using the established rendering of the field, not a literal calque.
- **C. 术语（English）** at the first occurrence for technical terms, names, institutions and laws. Titles as 《书名》（*Title*）. *CJK targets only.*
- **D. 【译注】**: short factual flags where the source is plainly wrong or inconsistent. The text is translated as written.
- **E. China-related vocabulary**: standard renderings (伪军, 户籍, 国有企业, 乡镇企业 …), with Chinese quotations restored where known. *CJK targets only.*
- **F. Non-English terms in the source**: kept or transliterated consistently, glossed once.
- **G. Unchanged**: quotations are translated; maths, symbols, numbers and numbering stay as they are.
- **H. Bibliography**: left in the original language. This is the default option *Keep reference list / bibliography in the original*: everything under a heading such as References, Bibliography, Literaturverzeichnis, Quellen, 参考文献 or 引用文献 (and slides titled like that) is not sent for translation, which also saves cost. Untick it, or use `--translate-references`, to translate the list; author names, years and page numbers are then kept as they are.

Edit `skill_prompt.md` to change the rules; text between `[CJK] … [/CJK]` is only sent for Chinese/Japanese targets. Footnotes and endnotes stay in the original by default (*Translate footnotes / endnotes* switches that on).

---

## Output files

By default every document gets its own folder `outputs/<name>_translated/`:

```
<name>_translated/
├── <name>_译文.md        translation (layout A or B), 译者说明 at the top
├── <name>_译文.pdf       typeset PDF (if xelatex is available)
├── <name>_译文.tex       LaTeX source of the PDF
├── <name>_source.md      the extracted source text – check this when something looks wrong
├── <name>_译文.html       HTML translation (optional)
├── <name>_对照.html       bilingual HTML: original | translation (optional)
├── <name>_对照.pdf        bilingual PDF: two aligned columns (optional, and with layout B)
├── html_pages/           page backgrounds for the HTML files (PDF page layout)
├── images/               translated figures + untouched originals (*_orig.png)
├── terms.json            document glossary from the term pass (editable)
├── report.json           tokens used, number of requests, failures, warnings, duration
└── .cache/               translated segments (delete to re-translate everything)
```

The download list in the app also offers a ZIP of the whole folder.

**About the HTML files.** They share one look, modelled on newspaper-style comparison pages: a header with a blue accent bar (source line, original and translated title in blue), large readable text, a toolbar to switch between *Both / Translation only / Original only* and to make the text larger or smaller (remembered in the browser), a collapsible translator's note, a column header (*Original | Translation*), then paragraph pairs – original on the left, translation on a warm background on the right – with headings as full-width section bands and interview questions (bold, or short paragraphs ending in “?”) in red italics. Light and dark mode; one column on narrow screens.
- *Reading layout* (default for everything except slide decks – papers, two-column articles, scans, books, reports with figures and charts, EPUB/HTML/Markdown): one clean column of text; figures and tables appear as cards in their place in the text, caption above or below as in the document, the translated chart clickable for full size, the figure's original → translation list expandable underneath, sources and notes in small print. The bilingual file pairs every paragraph, figure and table with its original, row by row.
- *Page layout* (default for slide decks; choose it under *Advanced options → HTML layout for PDFs* for any PDF): every page keeps its real size and design. Its background is the original page with only the translated text removed (lines, colours, images, page numbers stay); the translation sits in the same boxes as real text, shrunk by the browser until it fits; translated figures and slides are laid over their area. The bilingual file shows the original page and the translated page side by side. Best for slides and designed one-column pages; two-column papers and scans read better in the reading layout.
- On narrow screens the two columns stack. The HTML files use the `images/` and `html_pages/` folders next to them, so keep the folder together (or share the ZIP).

---

## Command line

The web app is the main interface, but everything works from a terminal too:

```powershell
$env:GWDG_API_KEY = "..."                      # or DOCTRANS_API_KEY, or --api-key
python -m doctrans paper.pdf --preset "GWDG ChatAI (Academic Cloud)"
python -m doctrans book.epub --preset DeepSeek --layout B --chunk-chars 2000
python -m doctrans report.pdf --pages 1-20 --target English --no-pdf
python -m doctrans paper.pdf --estimate                                # size only, no API call
python -m doctrans paper.pdf --preset "Mock (no API – test layout)"    # free dry run
```

Options: `--preset --provider --base-url --api-key --model --vision-model --target --source --pages --layout {A,B} --glossary --instructions --concurrency --chunk-chars --out --no-figures --no-legend --no-tables --no-term-pass --no-pdf --no-brackets --no-academic-rules --translate-notes --translate-references --pdf-mode --html --html-bilingual --html-layout {auto,page,reading} --pdf-bilingual --estimate`. See `python -m doctrans --help`.

---

## Configuration files

| File | Purpose |
|---|---|
| `%USERPROFILE%\.doctrans\settings.json` | Your last provider, model per provider and options. **Never contains API keys** |
| [`doctrans/skill_prompt.md`](doctrans/skill_prompt.md) | Background translation rules sent with every request |
| [`doctrans/glossary.md`](doctrans/glossary.md) | Default glossary: a Markdown table `\| English \| 中文 \|`. Any `.md` table, `.csv`/`.tsv` (source,target) or `.json` (`[{"source","target"}]`) can be chosen under *Advanced options* |
| `outputs/<name>_translated/terms.json` | Per-document term list. Edit it and re-run |
| [`doctrans/config.py`](doctrans/config.py) | Provider presets (base URL, default models, key links) |

---

## Privacy and security

- **Local**: the app listens only on `127.0.0.1`, your own computer. It is not reachable from the network.
- **Your documents** are sent only to the provider you select, in the pieces described above. With *Mock* or a local Ollama model nothing leaves your machine.
- **API keys are never written to disk.** They are held in memory while the program runs, so switching providers back and forth keeps them, and are gone after *Quit*. They are not in the settings file, the cache, `report.json`, logs or outputs. Error messages are scrubbed (`[key hidden]`), and the browser is asked not to offer saving the key. Environment variables you set yourself (e.g. `GWDG_API_KEY`) are read but never copied.
- **No telemetry**: Gradio analytics, its update check and Hugging Face Hub telemetry are switched off. The only outside connections are the requests to your provider (and MiKTeX package downloads, if you allow those in MiKTeX).
- Costs are charged by the provider to your own account. Use **Estimate size** first.

---

## Limitations

- **Slide mode** keeps the layout but the main text appears twice (in the picture and below it). Very dense slides get small overlay text: the text below the picture is the readable version. Text inside photos/screenshots on slides is not translated. Portrait reports with slide-like pages may need *PDF layout → Slides* set by hand.
- **PDF structure is inferred** from fonts and positions. Unusual layouts can come out in the wrong order or be taken for figures: three or more columns, sidebars, drop caps, covers, magazine layouts. Check `<name>_source.md`.
- **Scanned PDFs without a text layer** need a vision-capable model, and quality depends on it. There is no local OCR for full pages. Scans *with* an OCR layer are translated from that layer, so OCR errors in the source (misread words, merged columns) carry into the translation; tables and charts inside such scans stay as part of the page picture and are not translated.
- **Mathematics**: display formulas are kept as images (not editable, not translated); inline maths inside sentences stays as extracted text. Formulas set as ordinary text without math fonts or symbols may not be recognised.
- **Unusual layouts** still go wrong sometimes (complex magazine pages, tables of contents with page numbers, reference numbers set in their own column). Check `<name>_source.md`; every new kind of failure should get a test in `tests/test_layouts.py`.
- **Dense figures**: when a translation is much longer than the original label, the font is shrunk to fit. The legend under the figure always has the full text.
- **Raster OCR**: RapidOCR reads Chinese and English best. Umlauts and accents in *raster* images may be misread (the model usually still understands them). Vector PDF figures are not affected.
- **Tables** without full ruling are translated as images, not as editable tables.
- **Footnotes** are detected heuristically. In some layouts they end up in the body text, or the reverse.
- **Machine translation**: the output is a draft for a scholar to check, not a publishable translation. Weak models may ignore the bracket or 【译注】 conventions, or translate inconsistently across pieces. The term pass and glossary reduce this but do not remove it.
- **Cross-piece context** is limited to about 300 characters of preceding text. Pronouns or references that span pieces can be translated less well than in a single long request.
- **Rate limits**: providers such as GWDG allow few requests per minute. Long books then take time. Requests are retried automatically.
- **HTML page layout** (slides by default, other PDFs on request) places each paragraph back into its original box: if a translation is much longer than the source the font shrinks (down to about 45 %), and paragraphs that continued on the next page are split at a punctuation mark close to the original proportion. Fonts are the browser's sans-serif, not the PDF's own fonts.
- **Formats**: DOCX, PPTX and images as input are not supported yet; convert to PDF or HTML first. Output is Markdown/PDF, not DOCX.
- **Platform**: the launcher, shortcut and *Open output folder* are Windows-only. On macOS/Linux start with `python3 app.py`.
- **PDF output** needs a TeX distribution with `ctex`. CJK fonts come from the operating system (Windows: Microsoft YaHei / SimSun).

---

## Troubleshooting

| Problem | Fix |
|---|---|
| "Python was not found" | Install Python 3.10–3.13 and tick *Add python.exe to PATH*, then start again |
| Package installation failed | Check internet / VPN / proxy and double-click `DocTranslator.bat` again |
| The page does not open | See `outputs/app_log.txt`. If port 7860 is taken by another program, close that program |
| "The provider rejected the API key" | Copy the whole key; check the selected provider matches the key |
| "Model name not found" | Click **List models** and pick one, or type the exact name |
| Rate-limit / 429 errors | Lower *Parallel requests* (Advanced). Finished passages are cached, so just run again |
| Some passages left in the original | Click **Translate** again: only failures are retried |
| *Also make a PDF* is greyed out | MiKTeX/xelatex not found. Install it, then **Quit** and restart DocTranslator |
| PDF build hangs or fails | MiKTeX → Settings → *Always install missing packages on-the-fly*; look at `<name>_译文.log` |
| Text in wrong order / odd "figures" | Unusual PDF layout: check `<name>_source.md`; try a page range; or convert the PDF to HTML/EPUB first |
| Show the first-start screen again | Delete `.first_run_done` in the program folder |

---

## Sharing with others

- **From GitHub**: others clone or download this repository and follow [Quick start](#quick-start-windows).
- **As a small zip**: double-click `tools\Make share package.bat`. It writes `DocTranslator_share_<date>.zip` (about 100 KB) next to the program folder, with the program, the bundled glossary and `INSTALL.txt`. Your outputs, caches and settings are left out, and the build stops if anything personal would be included.

On the recipient's first start, the bilingual requirements screen guides them through the rest.

---

## Project structure

```
DocTranslator/
├── DocTranslator.bat            launcher: first-start check, package install, starts the app
├── Create desktop shortcut.bat  desktop icon (calls the .ps1)
├── app.py                       web UI (Gradio): layout, events, quit, help
├── INSTALL.txt                  bilingual install & usage guide (short version in the app's Help panel)
├── requirements.txt             required Python packages
├── requirements-optional.txt    RapidOCR (text in raster images)
├── assets/icon.ico
├── docs/                        bilingual texts for the launcher and the in-app Help panel
├── tools/make_package.py        builds the share zip
├── tests/test_layouts.py        regression tests on synthetic PDFs (no API needed)
└── doctrans/                    the translation engine (usable without the UI)
    ├── pipeline.py      orchestration: extract → OCR/transcribe → collect → translate → write → PDF
    ├── extract_pdf.py   PDF → blocks (columns, headings, notes, tables, figures + labels)
    ├── extract_html.py  EPUB / HTML → blocks
    ├── extract_md.py    Markdown / TXT → blocks
    ├── figures.py       OCR, vector redaction + typesetting, raster repaint
    ├── translator.py    prompts, term pass, batching, parallel requests, retries, cache, bracket de-duplication
    ├── budget.py        chunking: piece size, sentence splitting
    ├── skill_prompt.md  condensed academic-translation rules (sent with every request)
    ├── glossary.md      default glossary
    ├── llm.py           Anthropic + OpenAI-compatible + mock adapters, model listing, error messages, key redaction
    ├── writer.py        Markdown output + 译者说明
    ├── latex.py         Markdown → LaTeX → PDF
    ├── config.py        settings, provider presets, settings file (no keys)
    ├── models.py        data classes (Document, Block, Figure, Label)
    └── cli.py           command line
```

---

## Development

```powershell
python -m pip install -r requirements.txt -r requirements-optional.txt
python app.py                                                     # UI with console output
python -m doctrans sample.pdf --preset "Mock (no API – test layout)" --pages 1-3
```

- The **Mock** provider makes the full pipeline testable without an API key or cost: extraction, figure overlay, chunking, assembly and PDF.
- **Regression tests**: `python tests/test_layouts.py` (or `python -m pytest tests`). Each test builds a small synthetic PDF for a layout that once went wrong – scanned page with OCR layer, two columns with boxes past the middle, slide deck, wrapped figure text vs. legends/categories, drop caps, implausible model replies, full run with HTML, three columns, printed web page, display formula, law-review footnotes, publisher font names, broken spaces, margin stamps, framed abstracts – and checks the result. Add a test whenever a new kind of document goes wrong.
- Every run writes `<name>_source.md` (what was extracted) and `report.json` (requests, failures, warnings). These are the first places to look when tuning extraction.
- Add a provider: one entry in `PRESETS` (and optionally `KEY_URLS`) in [`config.py`](doctrans/config.py). Any OpenAI-compatible endpoint works without code changes.

See [CHANGELOG.md](CHANGELOG.md) for the version history.

---

## Acknowledgements

Built on [PyMuPDF](https://pymupdf.readthedocs.io/) (PDF reading, redaction and rendering), [Gradio](https://www.gradio.app/) (web UI), [RapidOCR](https://github.com/RapidAI/RapidOCR) (OCR), [Beautiful Soup](https://www.crummy.com/software/BeautifulSoup/) and [lxml](https://lxml.de/) (EPUB/HTML), [Pillow](https://python-pillow.org/), the [OpenAI](https://github.com/openai/openai-python) and [Anthropic](https://github.com/anthropics/anthropic-sdk-python) Python SDKs, and [ctex](https://ctan.org/pkg/ctex) / XeLaTeX for typesetting.

---

## License

DocTranslator's own code is released under the [MIT License](LICENSE).

The packages it installs keep their own licences. In particular, **PyMuPDF is licensed under AGPL-3.0** (or a commercial licence from Artifex). Using DocTranslator as it is (installing the dependencies with pip and running it) is fine. If you **redistribute** DocTranslator bundled together with PyMuPDF, for example as a single installer or a frozen executable, or run a modified version as a network service for others, the AGPL terms of PyMuPDF apply to that combined distribution.
