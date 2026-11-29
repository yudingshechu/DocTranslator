"""Markdown / plain text → Document."""
from __future__ import annotations

import re
import shutil
from pathlib import Path
from urllib.parse import unquote

from .models import Block, Document, Figure

IMG_RE = re.compile(r"^!\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)\s*$")


def parse_markdown(text: str) -> list[Block]:
    """Shared by the .md extractor and scanned-page transcription."""
    blocks: list[Block] = []
    lines = text.replace("\r\n", "\n").split("\n")
    i = 0
    para: list[str] = []

    def flush():
        if para:
            t = " ".join(s.strip() for s in para).strip()
            if t:
                blocks.append(Block(kind="para", text=t))
            para.clear()

    while i < len(lines):
        ln = lines[i]
        s = ln.strip()
        if s.startswith("```") or s.startswith("~~~"):
            flush()
            fence = s[:3]
            j = i + 1
            while j < len(lines) and not lines[j].strip().startswith(fence):
                j += 1
            blocks.append(Block(kind="code", text="\n".join(lines[i:j + 1]), translate=False))
            i = j + 1
            continue
        if not s:
            flush()
            i += 1
            continue
        m = re.match(r"^(#{1,6})\s+(.*)$", s)
        if m:
            flush()
            blocks.append(Block(kind="heading", text=m.group(2).strip(), level=min(len(m.group(1)), 4)))
            i += 1
            continue
        if s.startswith("|") and i + 1 < len(lines) and re.match(r"^\|?\s*:?-{2,}", lines[i + 1].strip()):
            flush()
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                r = lines[i].strip()
                if not re.match(r"^\|?[\s:\-|]+\|?$", r):
                    rows.append([c.strip() for c in r.strip("|").split("|")])
                i += 1
            blocks.append(Block(kind="table", rows=rows))
            continue
        m = IMG_RE.match(s)
        if m:
            flush()
            blocks.append(Block(kind="figure", text=m.group(2),
                                caption=Block(kind="para", text=m.group(1)) if m.group(1) else None))
            i += 1
            continue
        if re.match(r"^([-*+]|\d+[.)])\s+", s):
            flush()
            blocks.append(Block(kind="list", text=s))
            i += 1
            continue
        if s.startswith(">"):
            flush()
            q = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                q.append(lines[i].strip().lstrip(">").strip())
                i += 1
            blocks.append(Block(kind="quote", text=" ".join(q)))
            continue
        if re.match(r"^(-{3,}|\*{3,}|_{3,})$", s) or s.startswith("<!--"):
            flush()
            blocks.append(Block(kind="code", text=s, translate=False))
            i += 1
            continue
        para.append(ln)
        i += 1
    flush()
    return blocks


def extract_md(path: str, settings, out_dir: Path, log=print) -> Document:
    src = Path(path)
    (out_dir / "images").mkdir(parents=True, exist_ok=True)
    text = src.read_text(encoding="utf-8", errors="replace")
    D = Document(title=src.stem, source_path=path, source_format="md")
    blocks = parse_markdown(text)
    n = 0
    for b in blocks:
        if b.kind == "figure":
            href = b.text
            p = (src.parent / unquote(href)).resolve()
            if href.startswith(("http://", "https://")) or not p.exists():
                b.kind, b.translate = "code", False
                b.text = f"![{b.caption.text if b.caption else ''}]({href})"
                b.caption = None
                continue
            n += 1
            name = f"img{n:03d}"
            dst = out_dir / "images" / f"{name}_orig{p.suffix.lower()}"
            shutil.copyfile(p, dst)
            b.figure = Figure(kind="raster", name=name, image_path=str(dst), caption=b.caption,
                              orig_path=f"images/{dst.name}")
            b.caption = None
    first_h = next((b for b in blocks if b.kind == "heading"), None)
    if first_h:
        D.title = re.sub(r"[*_`]", "", first_h.text)
    D.blocks = blocks
    log(f"Markdown: {len(blocks)} blocks, {n} local images")
    return D
