# Changelog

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
