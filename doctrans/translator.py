"""Batching, prompts, caching, glossary and post-processing for translation."""
from __future__ import annotations

import csv
import hashlib
import json
import re
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .budget import est_tokens, make_plan, split_text
from .llm import LLM, LLMError

CJK_TARGETS = {"简体中文", "繁體中文", "日本語"}
SEG_RE = re.compile(r'<seg id="([^"]+)">(.*?)</seg>', re.S)
SKILL_FILE = Path(__file__).with_name("skill_prompt.md")


@dataclass
class Seg:
    id: str
    text: str
    kind: str                     # body | label | cell
    setters: list[Callable[[str], None]] = field(default_factory=list)
    ctx: str = ""                 # figure/table caption, for labels and cells
    group: str = ""               # figure/table id, keeps a figure's labels in one request
    zh: str | None = None


# ----------------------------------------------------------------------- glossary
def load_glossary(path: str) -> list[tuple[str, str]]:
    """Markdown table (| en | zh |), CSV/TSV (src,tgt) or JSON [{source,target}]."""
    if not path or not Path(path).exists():
        return []
    p = Path(path)
    text = p.read_text(encoding="utf-8", errors="replace")
    pairs: list[tuple[str, str]] = []
    if p.suffix.lower() == ".json":
        for it in json.loads(text):
            if it.get("source") and it.get("target"):
                pairs.append((it["source"], it["target"]))
        return pairs
    if p.suffix.lower() in (".csv", ".tsv"):
        delim = "\t" if p.suffix.lower() == ".tsv" else ","
        for row in csv.reader(text.splitlines(), delimiter=delim):
            if len(row) >= 2 and row[0].strip() and row[1].strip():
                pairs.append((row[0].strip(), row[1].strip()))
        return pairs
    for line in text.splitlines():
        if not line.strip().startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 2 or re.match(r"^:?-{2,}", cells[0]) or cells[0].lower() in ("english", "term", "source"):
            continue
        if cells[0] and cells[1]:
            pairs.append((cells[0], cells[1]))
    return pairs


def relevant_terms(pairs, doc_text: str, limit: int = 250) -> list[tuple[str, str]]:
    low = doc_text.lower()
    out = []
    for src, tgt in pairs:
        variants = [re.sub(r"\(.*?\)", "", v).strip().lower() for v in re.split(r"\s*/\s*", src)]
        if any(v and len(v) > 2 and re.search(r"(?<![a-z])" + re.escape(v), low) for v in variants):
            out.append((src, tgt))
        if len(out) >= limit:
            break
    return out


# ----------------------------------------------------------------------- prompts
def skill_text(s) -> str:
    """Condensed academic-translation skill (skill_prompt.md); [CJK] parts only for CJK targets."""
    if not getattr(s, "academic_rules", True) or not SKILL_FILE.exists():
        return ""
    t = re.sub(r"<!--.*?-->", "", SKILL_FILE.read_text(encoding="utf-8"), flags=re.S)
    keep = s.target_lang in CJK_TARGETS
    t = re.sub(r"\[CJK\](.*?)\[/CJK\]", (lambda m: m.group(1)) if keep else "", t, flags=re.S)
    if not getattr(s, "keep_references", True):   # user wants the bibliography translated
        t = re.sub(r"(?m)^H\. Bibliography.*$", "H. Bibliography entries are translated too; keep author "
                   "names, years, volume/page numbers and URLs as they are.", t)
    if not s.bracket_terms:                       # user turned bracketing off
        t = re.sub(r"(?m)^C\. At the FIRST.*$", "", t)
    if not keep:
        t = t.replace("【译注：…】", "[Translator's note: …]").replace("【译注】", "[Translator's note]")
    return re.sub(r"\n{3,}", "\n\n", t).strip()


def system_prompt(s) -> str:
    """Fixed background for every request: task, output protocol, academic rules, user instructions.
    Terms are NOT here - each request gets only the terms that occur in its own text."""
    src = "the source language (detect it)" if s.source_lang in ("", "auto") else s.source_lang
    tgt = s.target_lang
    rules = [
        f"Translate from {src} into {tgt}.",
        "",
        "Output protocol:",
        '1. Input segments are wrapped as <seg id="...">…</seg>. Output every segment exactly once, with the '
        "same id, in the same order, wrapped the same way — and nothing else (no commentary, no code fences).",
        "2. A segment may be only part of a longer paragraph: translate just that part, do not complete it.",
        "3. Keep inline Markdown (**bold**, *italic*), superscript note markers (¹ ² ³), URLs, e-mail addresses, "
        "formulas and all numbers exactly as written. In author–year citations keep names and years as in the "
        "original, e.g. (Baur et al., 2024).",
        "4. Headings: translate concisely and keep their numbering.",
        "5. Return a segment unchanged if it is already in the target language, "
        + ("a bibliography entry, " if getattr(s, "keep_references", True) else "")
        + "a pure number, a URL or code.",
        "6. When a request lists terminology, use exactly those renderings.",
    ]
    if tgt == "简体中文":
        rules.append("7. Use Simplified Chinese and Chinese full-width punctuation（，。：；！？“”）in running text.")
    elif tgt == "繁體中文":
        rules.append("7. Use Traditional Chinese (Taiwan usage) and full-width punctuation「」，。")
    if s.bracket_terms and tgt in CJK_TARGETS and not getattr(s, "academic_rules", True):
        rules.append("8. At the first occurrence of a technical term, person, institution or law, add the "
                     "original in full-width parentheses: 双重差分（difference-in-differences）. "
                     "Not everyday words.")
    skill = skill_text(s)
    head = skill if skill else "You are an expert translator of scholarly and professional documents."
    out = head + "\n\n" + "\n".join(rules)
    if s.extra_instructions.strip():
        out += "\n\nAdditional instructions from the user:\n" + s.extra_instructions.strip()
    return out


def terms_for(text: str, terms: list[tuple[str, str]], limit: int) -> list[tuple[str, str]]:
    """Glossary entries whose source term occurs in this piece of text."""
    low = text.lower()
    out = []
    for src, tgt in terms:
        for v in re.split(r"\s*/\s*", src):
            v = re.sub(r"\(.*?\)", "", v).strip().lower()
            if len(v) > 2 and re.search(r"(?<![a-z])" + re.escape(v), low):
                out.append((src, tgt))
                break
        if len(out) >= limit:
            break
    return out


def _terms_block(terms) -> str:
    if not terms:
        return ""
    return ("\nTerminology for this passage (source → target):\n"
            + "\n".join(f"- {a} → {b}" for a, b in terms) + "\n")


def body_user_prompt(segs: list[Seg], context: str, terms=()) -> str:
    head = "Translate the following segments.\n" + _terms_block(terms)
    if context:
        head += ("\n[CONTEXT ONLY – the end of the previous passage. Do NOT translate it and do NOT "
                 f"put it into any segment.]\n\"\"\"{context}\"\"\"\n[END OF CONTEXT]\n")
    return head + "\n" + "\n".join(f'<seg id="{x.id}">{x.text}</seg>' for x in segs)


def label_user_prompt(segs: list[Seg], ctx: str, terms=()) -> str:
    head = ("The segments below are short text items taken from figures and tables (titles, axis titles, "
            "legend entries, column headers, row labels, notes). Translate each one concisely so it fits "
            "the same space. Do NOT add the original in parentheses. Keep numbers, units and standard "
            "abbreviations (EU, USA, GDP …) in their usual target-language form. Every segment is a "
            "separate item: translate each one on its own and never move words from one segment to "
            "another, even if a segment looks like an incomplete fragment.\n") + _terms_block(terms)
    if ctx:
        head += f"\nCaption(s) for context:\n\"\"\"{ctx[:1500]}\"\"\"\n"
    return head + "\n" + "\n".join(f'<seg id="{x.id}">{x.text}</seg>' for x in segs)


# ----------------------------------------------------------------------- engine
class Translator:
    def __init__(self, settings, llm: LLM, cache_dir: Path, log=print, progress=None):
        self.s = settings
        self.llm = llm
        self.log = log
        self.progress = progress or (lambda done, total, msg="": None)
        cache_dir.mkdir(parents=True, exist_ok=True)
        self.cache_path = cache_dir / "translations.jsonl"
        self.cache: dict[str, str] = {}
        if self.cache_path.exists():
            for line in self.cache_path.read_text(encoding="utf-8").splitlines():
                try:
                    d = json.loads(line)
                    self.cache[d["k"]] = d["v"]
                except Exception:
                    pass
        self._lock = threading.Lock()
        self.terms: list[tuple[str, str]] = []
        self.failed: list[str] = []
        self.system = system_prompt(settings)
        self.plan = make_plan(settings)
        self.cjk = settings.target_lang in CJK_TARGETS
        self._sys_hash = hashlib.sha1(self.system.encode("utf-8")).hexdigest()[:12]

    # -- cache
    def _key(self, seg: Seg) -> str:
        raw = "|".join([self.s.provider, self.llm.model, self._sys_hash, seg.kind, seg.text])
        return hashlib.sha1(raw.encode("utf-8")).hexdigest()

    def _store(self, seg: Seg, value: str):
        k = self._key(seg)
        with self._lock:
            self.cache[k] = value
            with self.cache_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps({"k": k, "v": value}, ensure_ascii=False) + "\n")

    # -- term pass
    def build_terms(self, doc_text: str, out_dir: Path):
        pairs = relevant_terms(load_glossary(self.s.glossary_path), doc_text)
        if pairs:
            self.log(f"Glossary: {len(pairs)} entries relevant to this document")
        doc_terms: list[tuple[str, str]] = []
        tpath = out_dir / "terms.json"
        if tpath.exists():
            doc_terms = load_glossary(str(tpath))
            self.log(f"Using existing document term list ({len(doc_terms)} terms) – edit terms.json to change")
        elif self.s.term_pass and self.s.provider != "mock" and doc_text.strip():
            self.progress(0, 1, "Extracting key terms…")
            sample = _spread_sample(doc_text, self.plan.sample_chars)
            prompt = (
                "TERM-EXTRACTION. From the document excerpt below, list the 20–80 most important technical "
                "terms, proper names (people, institutions, laws, programmes, places) and recurring concepts, "
                f"each with its best {self.s.target_lang} rendering (use the established standard rendering "
                "where one exists; for people use the standard transliteration). Return only a JSON array: "
                '[{"source": "...", "target": "..."}]\n\n"""' + sample + '"""')
            try:
                raw = self.llm.chat("You build bilingual terminology lists for academic translation. Use the "
                                    "established renderings of the target-language scholarship. Output JSON only.",
                                    prompt, max_tokens=8000)
                m = re.search(r"\[.*\]", raw, re.S)
                items = json.loads(m.group(0)) if m else []
                doc_terms = [(i["source"], i["target"]) for i in items if i.get("source") and i.get("target")]
                tpath.write_text(json.dumps([{"source": a, "target": b} for a, b in doc_terms],
                                            ensure_ascii=False, indent=2), encoding="utf-8")
                self.log(f"Term pass: {len(doc_terms)} terms → {tpath.name}")
            except Exception as e:
                self.log(f"Term pass skipped: {e}")
        seen = {a.lower() for a, _ in doc_terms}
        self.terms = doc_terms + [(a, b) for a, b in pairs if a.lower() not in seen]

    # -- main
    def run(self, segs: list[Seg]) -> None:
        self.log(self.plan.describe())
        # Over-long paragraphs are cut at sentence boundaries so every piece fits the model's window.
        parts_of: dict[str, list[Seg]] = {}
        work: list[Seg] = []
        for sg in segs:
            limit = self.plan.body_chars if sg.kind == "body" else self.plan.label_chars
            pieces = split_text(sg.text, limit)
            if len(pieces) == 1:
                work.append(sg)
                continue
            parts = [Seg(id=f"{sg.id}p{i}", text=t.strip(), kind=sg.kind, ctx=sg.ctx, group=sg.group)
                     for i, t in enumerate(pieces)]
            parts_of[sg.id] = parts
            work += parts
        if parts_of:
            self.log(f"{len(parts_of)} long paragraph(s) split into {sum(map(len, parts_of.values()))} pieces")
        self._translate(work)
        joiner = "" if self.cjk else " "
        for sg in segs:
            parts = parts_of.get(sg.id)
            if parts:
                if all(p.zh is not None for p in parts):
                    sg.zh = joiner.join(p.zh for p in parts)
                elif any(p.zh is not None for p in parts):     # partial: keep what we have
                    sg.zh = joiner.join(p.zh if p.zh is not None else p.text for p in parts)
                    self.failed.append(sg.id)
                else:
                    self.failed.append(sg.id)
            elif sg.zh is None:
                self.failed.append(sg.id)
            value = sg.zh if sg.zh is not None else sg.text
            for st in sg.setters:
                st(value)

    def _translate(self, segs: list[Seg]) -> None:
        todo = []
        for sg in segs:
            k = self._key(sg)
            if k in self.cache:
                sg.zh = self.cache[k]
            else:
                todo.append(sg)
        cached = len(segs) - len(todo)
        if cached:
            self.log(f"{cached} segments from cache, {len(todo)} to translate")
        system = self.system
        jobs = self._batches(todo)
        total = len(jobs)
        done = 0
        self.progress(0, max(total, 1), f"Translating {len(todo)} segments in {total} requests")
        with ThreadPoolExecutor(max_workers=max(1, int(self.s.concurrency))) as ex:
            futs = {ex.submit(self._do_batch, system, kind, batch, ctx): batch for kind, batch, ctx in jobs}
            for f in as_completed(futs):
                try:
                    f.result()
                except LLMError as e:
                    self.log(f"!! request failed: {e}")
                    if "API key" in str(e) or "Authentication" in str(e) or "NotFound" in str(e):
                        for other in futs:
                            other.cancel()
                        raise
                done += 1
                self.progress(done, total, f"Translated {done}/{total} requests")

    def _batches(self, todo: list[Seg]):
        jobs = []
        body = [x for x in todo if x.kind == "body"]
        short = [x for x in todo if x.kind != "body"]
        cur, size = [], 0
        for x in body:
            if cur and size + len(x.text) > self.plan.body_chars:
                jobs.append(("body", cur, ""))
                cur, size = [], 0
            cur.append(x)
            size += len(x.text)
        if cur:
            jobs.append(("body", cur, ""))
        groups: dict[str, list[Seg]] = {}
        for x in short:
            groups.setdefault(x.group, []).append(x)
        cur, size, ctxs = [], 0, []
        for g, items in groups.items():
            if cur and (size > self.plan.label_chars or len(cur) > 150):
                jobs.append(("label", cur, "\n".join(dict.fromkeys(ctxs))))
                cur, size, ctxs = [], 0, []
            cur += items
            size += sum(len(i.text) for i in items)
            if items[0].ctx:
                ctxs.append(items[0].ctx)
        if cur:
            jobs.append(("label", cur, "\n".join(dict.fromkeys(ctxs))))
        # attach a little preceding context to each body batch
        prev_tail = ""
        out = []
        for kind, batch, ctx in jobs:
            if kind == "body":
                out.append((kind, batch, prev_tail))
                prev_tail = batch[-1].text[-self.plan.context_chars:]
            else:
                out.append((kind, batch, ctx))
        return out

    def _do_batch(self, system, kind, batch: list[Seg], ctx: str, depth: int = 0):
        text = "\n".join(x.text for x in batch)
        terms = terms_for(text + ("\n" + ctx if kind != "body" else ""), self.terms, self.plan.terms_per_req)
        user = body_user_prompt(batch, ctx, terms) if kind == "body" else label_user_prompt(batch, ctx, terms)
        max_out = self.plan.max_out(len(text), self.cjk)
        reply = self.llm.chat(system, user, max_tokens=max_out)
        got = {sid: txt.strip() for sid, txt in SEG_RE.findall(reply)}
        missing = []
        for x in batch:
            if x.id in got and got[x.id] and _implausible(x.text, got[x.id]) and depth < 2:
                missing.append(x)          # retried on its own (smaller request, no merging)
                continue
            if x.id in got and got[x.id]:
                x.zh = got[x.id]
                self._store(x, x.zh)
            else:
                missing.append(x)
        if missing and depth < 2:
            if len(missing) > 1:
                half = len(missing) // 2
                self._do_batch(system, kind, missing[:half], ctx, depth + 1)
                self._do_batch(system, kind, missing[half:], ctx, depth + 1)
            else:
                self._do_batch(system, kind, missing, ctx, depth + 1)


def _implausible(src: str, out: str) -> bool:
    """A translation far longer or shorter than its source: context leaked into it, neighbouring
    segments were merged into it, or most of it was dropped. Such segments are re-sent alone."""
    a, b = est_tokens(src), est_tokens(out)
    if b > 3 * a + 25:
        return True
    return a > 30 and b < 0.25 * a


def _spread_sample(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    n = 8
    step = len(text) // n
    piece = limit // n
    return "\n…\n".join(text[i * step: i * step + piece] for i in range(n))


# ----------------------------------------------------------------------- post-processing
_BRACKET_RE = re.compile(r"（([^（）]{2,160})）")


def dedupe_brackets(texts_in_order: list[tuple[object, str]], setter) -> None:
    """Keep 术语（English） only at the first occurrence across the whole document."""
    seen: set[str] = set()
    for obj, txt in texts_in_order:
        if not txt:
            continue

        def repl(m):
            inner = m.group(1)
            if not re.search(r"[A-Za-zÀ-ÿ]", inner) or re.search(r"[一-鿿]", inner):
                return m.group(0)
            if re.search(r"\d{4}", inner):        # citation such as (Baur et al., 2024)
                return m.group(0)
            key = re.sub(r"[*\s]+", " ", inner).strip().lower()
            if key in seen:
                return ""
            seen.add(key)
            return m.group(0)

        new = _BRACKET_RE.sub(repl, txt)
        if new != txt:
            setter(obj, new)
