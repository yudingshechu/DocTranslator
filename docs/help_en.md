### Requirements

| | Needed for | Notes |
|---|---|---|
| **Python 3.10 – 3.13** | everything | [python.org](https://www.python.org/downloads/). Tick **"Add python.exe to PATH"** during setup |
| **Internet on first start** | installing packages | About 300 MB, installed automatically once |
| **API key** | real translations | From your AI provider (GWDG/KISSKI, DeepSeek, OpenAI, Claude, Qwen …). Never saved: paste it after each start |
| **MiKTeX** (optional) | PDF output | [miktex.org](https://miktex.org/download). In *MiKTeX Console → Settings* choose *Always install missing packages on-the-fly*. Without it you still get Markdown plus translated figures |

### How to use

1. **File**: drop a file into the page, or paste a file or folder path.
2. **Provider**: choose your AI provider and paste your API key. Choose or type a model name.
   - **List models** shows what the provider offers.
   - **Test connection** checks the key and model with one tiny request.
3. **Translate**. Results go to `outputs\<file>_translated\` inside the DocTranslator folder. Use **Open output folder** to see them.

More controls:

- **Estimate size (free)**: shows how much text the document has, before you spend anything.
- **Mock (no API – test layout)**: a provider that tries the whole workflow for free.
- **Also make a bilingual PDF**: two columns, original left and translation right, paragraph by paragraph.
- **Also make an HTML translation / a bilingual HTML**: extra files that open in any browser – papers, scans and reports as clean text with figure and table cards, slide decks page by page; the bilingual one shows original and translation side by side. **Open HTML** opens them. (*Advanced → HTML layout for PDFs* to force page or reading layout.)
- **PDF layout** (Advanced): *Auto* treats landscape slide decks as slides – each slide stays a picture with the translation inside, plus its text below. Choose *Document* or *Slides* to override.
- **Advanced options**: parallel requests, characters per request, glossary, footnotes, reference list (kept in the original by default), PDF on/off, extra instructions.
- **Quit DocTranslator**: stops the program. Closing the tab only hides it; the program keeps running in the background.

### Problems

| Problem | Fix |
|---|---|
| Provider rejected the API key | Copy the whole key; check that the provider matches the key |
| Model name not found | Click **List models** and pick one |
| Rate-limit errors (429) | Lower *Parallel requests* under Advanced options, then click Translate again |
| Some passages left in the original | Click **Translate** again: only failures are retried |
| "Also make a PDF" is greyed out | Install MiKTeX, then **Quit** and start DocTranslator again |
| Page does not open | See `outputs\app_log.txt` |

### Privacy

- Documents go only to the AI provider you choose.
- API keys are never written to disk.
- No telemetry.
- The app runs only on your own computer (`127.0.0.1`).

The full guide is in `INSTALL.txt` in the program folder.
