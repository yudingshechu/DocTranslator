"""Settings, provider presets and local settings storage."""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

SETTINGS_FILE = Path.home() / ".doctrans" / "settings.json"

# Model names change often; every field stays editable in the UI / CLI.
PRESETS: dict[str, dict] = {
    "Anthropic (Claude)": {"provider": "anthropic", "base_url": "",
                           "model": "claude-opus-5-5", "vision_model": "claude-opus-5-5",
                           "env": "ANTHROPIC_API_KEY"},
    "OpenAI": {"provider": "openai", "base_url": "https://api.openai.com/v1",
               "model": "gpt-4.1", "vision_model": "gpt-4.1", "env": "OPENAI_API_KEY"},
    "DeepSeek": {"provider": "openai", "base_url": "https://api.deepseek.com",
                 "model": "deepseek-chat", "vision_model": "", "env": "DEEPSEEK_API_KEY"},
    "Qwen / DashScope (阿里云百炼)": {"provider": "openai",
                                  "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
                                  "model": "qwen-plus", "vision_model": "qwen-vl-max",
                                  "env": "DASHSCOPE_API_KEY"},
    "Moonshot / Kimi": {"provider": "openai", "base_url": "https://api.moonshot.cn/v1",
                        "model": "moonshot-v1-32k", "vision_model": "", "env": "MOONSHOT_API_KEY"},
    "Zhipu GLM (智谱)": {"provider": "openai", "base_url": "https://open.bigmodel.cn/api/paas/v4",
                       "model": "glm-4-plus", "vision_model": "glm-4v-plus", "env": "ZHIPU_API_KEY"},
    "Google Gemini": {"provider": "openai",
                      "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
                      "model": "gemini-2.5-flash", "vision_model": "gemini-2.5-flash",
                      "env": "GEMINI_API_KEY"},
    # GWDG / KISSKI Chat AI (Academic Cloud). Key: kisski.gwdg.de → LLM Service.
    # Low per-minute rate limits → few parallel requests. Use "List models" in the UI for current IDs.
    "GWDG ChatAI (Academic Cloud)": {"provider": "openai",
                                     "base_url": "https://chat-ai.academiccloud.de/v1",
                                     "model": "qwen3.5-397b-a17b", "vision_model": "qwen3.5-397b-a17b",
                                     "env": "GWDG_API_KEY", "concurrency": 2},
    "OpenRouter": {"provider": "openai", "base_url": "https://openrouter.ai/api/v1",
                   "model": "", "vision_model": "", "env": "OPENROUTER_API_KEY"},
    "Ollama (local)": {"provider": "openai", "base_url": "http://localhost:11434/v1",
                       "model": "qwen2.5:14b", "vision_model": "", "env": ""},
    "Custom (OpenAI-compatible)": {"provider": "openai", "base_url": "", "model": "",
                                   "vision_model": "", "env": "DOCTRANS_API_KEY"},
    "Mock (no API – test layout)": {"provider": "mock", "base_url": "", "model": "mock",
                                    "vision_model": "mock", "env": ""},
}

# Where to get a key for each preset (shown as a link in the UI).
KEY_URLS = {
    "Anthropic (Claude)": "https://console.anthropic.com/settings/keys",
    "OpenAI": "https://platform.openai.com/api-keys",
    "DeepSeek": "https://platform.deepseek.com/api_keys",
    "Qwen / DashScope (阿里云百炼)": "https://bailian.console.aliyun.com/?apiKey=1",
    "Moonshot / Kimi": "https://platform.moonshot.cn/console/api-keys",
    "Zhipu GLM (智谱)": "https://open.bigmodel.cn/usercenter/apikeys",
    "Google Gemini": "https://aistudio.google.com/apikey",
    "GWDG ChatAI (Academic Cloud)": "https://kisski.gwdg.de/en/leistungen/2-02-llm-service",
    "OpenRouter": "https://openrouter.ai/keys",
}

TARGET_LANGUAGES = ["简体中文", "繁體中文", "English", "日本語", "Deutsch", "Français"]

# Default glossary: the academic-translation skill's glossary if this tool lives next to it
# (the original, kept up to date), otherwise the copy bundled in doctrans/glossary.md.
_SKILL_GLOSSARY = (Path(__file__).resolve().parents[2] / "academic-translation-v1" / "skills"
                   / "academic-translation" / "references" / "glossary.md")
_DEFAULT_GLOSSARY = _SKILL_GLOSSARY if _SKILL_GLOSSARY.exists() else Path(__file__).with_name("glossary.md")


@dataclass
class Settings:
    preset: str = "DeepSeek"
    provider: str = "openai"          # openai | anthropic | mock
    base_url: str = "https://api.deepseek.com"
    api_key: str = field(default="", repr=False)   # memory only – never written to disk
    model: str = "deepseek-chat"
    vision_model: str = ""            # only for raster figures without OCR / scanned pages
    effort: str = ""                  # Anthropic output_config.effort (low/medium/high); blank = default
    temperature: float | None = None  # None = provider default (some reasoning models reject it)

    source_lang: str = "auto"
    target_lang: str = "简体中文"
    layout: str = "A"                 # A = target only, B = interleaved bilingual
    bracket_terms: bool = True        # 术语（English） on first use
    translate_figures: bool = True
    figure_legend: bool = True        # list original → translation under each figure
    translate_tables: bool = True
    translate_notes: bool = False     # footnotes/endnotes (CLAUDE.md: keep untranslated)
    keep_references: bool = True      # reference list / bibliography stays in the original
    html_translation: bool = False    # also write <name>_译文.html
    pdf_bilingual: bool = False       # also write <name>_对照.pdf (original | translation, aligned)
    html_bilingual: bool = False      # also write <name>_对照.html (original | translation)
    html_layout: str = "auto"         # PDFs: auto | page | reading  (auto: two-column papers and
                                      # scans → reading layout; slides and single-column → page layout)
    term_pass: bool = True            # extract a document glossary before translating
    ocr_scanned: bool = True          # scanned pages → vision model transcription
    build_pdf: bool = True            # Markdown → LaTeX → PDF via xelatex
    pdf_mode: str = "auto"            # auto | document | slides (landscape decks → slides)

    pages: str = ""                   # e.g. "1-10,15" (PDF only); blank = all
    glossary_path: str = str(_DEFAULT_GLOSSARY) if _DEFAULT_GLOSSARY.exists() else ""
    extra_instructions: str = ""
    concurrency: int = 4
    batch_chars: int = 3000           # source characters per request (document is cut into such pieces)
    academic_rules: bool = True       # send the condensed academic-translation skill with every request
    figure_dpi: int = 200
    output_dir: str = ""              # blank = <input folder>/<stem>_translated
    # Per-provider memory: {preset: {"model", "vision_model", "base_url"}} – never contains keys
    profiles: dict = field(default_factory=dict)

    def profile(self, name: str) -> dict:
        """Preset defaults overlaid with whatever the user last used for that provider."""
        p = PRESETS[name]
        d = {"base_url": p["base_url"], "model": p["model"], "vision_model": p["vision_model"]}
        d.update({k: v for k, v in self.profiles.get(name, {}).items() if k in d and v is not None})
        return d

    def remember_profile(self) -> None:
        self.profiles[self.preset] = {"base_url": self.base_url, "model": self.model,
                                      "vision_model": self.vision_model}

    def resolved_api_key(self) -> str:
        if self.api_key:
            return self.api_key
        env = PRESETS.get(self.preset, {}).get("env") or ""
        for name in (env, "DOCTRANS_API_KEY"):
            if name and os.environ.get(name):
                return os.environ[name]
        return ""

    def apply_preset(self, name: str) -> None:
        p = PRESETS[name]
        self.preset = name
        self.provider = p["provider"]
        self.base_url = p["base_url"]
        self.model = p["model"]
        self.vision_model = p["vision_model"]
        if "concurrency" in p:
            self.concurrency = p["concurrency"]


def load_settings() -> Settings:
    s = Settings()
    if SETTINGS_FILE.exists():
        try:
            data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
            names = {f.name for f in fields(Settings)}
            for k, v in data.items():
                if k in names and k != "api_key":       # keys are never read from disk
                    setattr(s, k, v)
            s.profiles = {n: {k: v for k, v in (p or {}).items() if k != "api_key"}
                          for n, p in (s.profiles or {}).items()}
            if "api_key" in data or any("api_key" in (p or {}) for p in data.get("profiles", {}).values()):
                _write(s)                                 # scrub keys saved by older versions
            if data.get("batch_chars") == 5000 and "academic_rules" not in data:
                s.batch_chars = 3000          # old default -> smaller pieces
        except Exception:
            pass
    return s


def save_settings(s: Settings) -> Path:
    """Save preferences (provider, models, options). The API key is never written."""
    s.remember_profile()
    return _write(s)


def _write(s: Settings) -> Path:
    SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
    data = asdict(s)
    data.pop("api_key", None)
    for prof in data.get("profiles", {}).values():
        prof.pop("api_key", None)
    SETTINGS_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return SETTINGS_FILE
