"""EPUB / HTML / XHTML → Document."""
from __future__ import annotations

import posixpath
import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from urllib.parse import unquote

from bs4 import BeautifulSoup, NavigableString, Tag

from .models import Block, Document, Figure

SUP = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")
BLOCK_TAGS = {"p", "h1", "h2", "h3", "h4", "h5", "h6", "li", "blockquote", "table", "img", "pre",
              "figure", "svg", "dt", "dd", "figcaption", "image"}
CONTAINER_TAGS = {"body", "div", "section", "article", "main", "aside", "header", "footer", "nav",
                  "ol", "ul", "dl", "span", "center", "hgroup", "a"}
NOTE_HINT = re.compile(r"foot|endnote|note|rearnote", re.I)


def _inline(el) -> str:
    """Element → text with **bold**, *italic*, superscript note markers."""
    out = []
    for node in el.children if isinstance(el, Tag) else [el]:
        if isinstance(node, NavigableString):
            out.append(str(node))
            continue
        if not isinstance(node, Tag):
            continue
        name = node.name.lower() if node.name else ""
        if name in ("script", "style"):
            continue
        if name == "br":
            out.append(" ")
            continue
        inner = _inline(node)
        if name == "sup":
            t = inner.strip().strip("[]()")
            out.append(t.translate(SUP) if t.isdigit() else f"^{t}^" if t else "")
        elif name in ("b", "strong") and inner.strip():
            out.append(f"**{inner.strip()}**")
        elif name in ("i", "em", "cite") and inner.strip():
            out.append(f"*{inner.strip()}*")
        else:
            out.append(inner)
    return re.sub(r"\s+", " ", "".join(out))


def _is_note_container(el: Tag) -> bool:
    for attr in ("epub:type", "role", "class", "id"):
        v = el.get(attr)
        if v and NOTE_HINT.search(" ".join(v) if isinstance(v, list) else str(v)):
            return True
    return False


class _Walker:
    def __init__(self, doc: Document, out_dir: Path, read_image, base: str):
        self.doc = doc
        self.out_dir = out_dir
        self.read_image = read_image     # (href relative to current doc) -> bytes | None
        self.base = base
        self.fig_no = 0

    def walk(self, el: Tag, note: bool = False):
        for child in el.children:
            if isinstance(child, NavigableString):
                t = str(child).strip()
                if t and el.name in ("div", "section", "body", "article", "td"):
                    self._para(t, note)
                continue
            if not isinstance(child, Tag) or not child.name:
                continue
            name = child.name.lower()
            if name in ("script", "style", "head", "title", "meta", "link"):
                continue
            is_note = note or _is_note_container(child)
            if name in ("h1", "h2", "h3", "h4", "h5", "h6"):
                t = _inline(child).strip()
                if t:
                    self.doc.blocks.append(Block(kind="heading", text=t, level=min(int(name[1]), 4)))
            elif name == "p" or name in ("dt", "dd"):
                if child.find(["img", "image"]) and not _inline(child).strip():
                    self.walk(child, is_note)
                else:
                    self._para(_inline(child).strip(), is_note)
            elif name == "li":
                if child.find(["p", "div", "ul", "ol"]):
                    self.walk(child, is_note)
                else:
                    t = _inline(child).strip()
                    if t:
                        self.doc.blocks.append(Block(kind="note" if is_note else "list", text="- " + t))
            elif name == "blockquote":
                if child.find("p"):
                    start = len(self.doc.blocks)
                    self.walk(child, is_note)
                    for b in self.doc.blocks[start:]:
                        if b.kind == "para":
                            b.kind = "quote"
                else:
                    t = _inline(child).strip()
                    if t:
                        self.doc.blocks.append(Block(kind="quote", text=t))
            elif name == "pre":
                self.doc.blocks.append(Block(kind="code", text=child.get_text(), translate=False))
            elif name == "table":
                self._table(child)
            elif name in ("img", "image"):
                self._image(child, None)
            elif name == "figure":
                cap = child.find("figcaption")
                imgs = child.find_all(["img", "image"])
                cap_block = Block(kind="para", text=_inline(cap).strip()) if cap else None
                if imgs:
                    for i, im in enumerate(imgs):
                        self._image(im, cap_block if i == len(imgs) - 1 else None)
                else:
                    self.walk(child, is_note)
            elif name == "svg":
                im = child.find("image")
                if im is not None:
                    self._image(im, None)
            else:
                self.walk(child, is_note)

    def _para(self, t: str, note: bool):
        if not t:
            return
        self.doc.blocks.append(Block(kind="note" if note else "para", text=t))

    def _table(self, el: Tag):
        rows = []
        for tr in el.find_all("tr"):
            cells = [_inline(td).strip() for td in tr.find_all(["td", "th"])]
            if any(cells):
                rows.append(cells)
        if not rows:
            return
        cap = el.find("caption")
        self.doc.blocks.append(Block(kind="table", rows=rows,
                                     caption=Block(kind="para", text=_inline(cap).strip()) if cap else None))

    def _image(self, el: Tag, caption: Block | None):
        href = el.get("src") or el.get("xlink:href") or el.get("href")
        if not href or href.startswith("data:"):
            return
        data = self.read_image(href)
        if not data:
            return
        self.fig_no += 1
        ext = Path(unquote(href)).suffix.lower() or ".png"
        if ext not in (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"):
            return
        name = f"img{self.fig_no:03d}"
        p = self.out_dir / "images" / f"{name}_orig{ext}"
        p.write_bytes(data)
        alt = (el.get("alt") or "").strip()
        if caption is None and alt and len(alt) > 3:
            caption = Block(kind="para", text=alt)
        fig = Figure(kind="raster", name=name, image_path=str(p), caption=caption,
                     orig_path=f"images/{p.name}")
        self.doc.blocks.append(Block(kind="figure", figure=fig))


def extract_epub(path: str, settings, out_dir: Path, log=print) -> Document:
    (out_dir / "images").mkdir(parents=True, exist_ok=True)
    z = zipfile.ZipFile(path)
    ns = {"c": "urn:oasis:names:tc:opendocument:xmlns:container",
          "opf": "http://www.idpf.org/2007/opf", "dc": "http://purl.org/dc/elements/1.1/"}
    container = ET.fromstring(z.read("META-INF/container.xml"))
    opf_path = container.find(".//c:rootfile", ns).get("full-path")
    opf = ET.fromstring(z.read(opf_path))
    opf_dir = posixpath.dirname(opf_path)
    title_el = opf.find(".//dc:title", ns)
    D = Document(title=(title_el.text or Path(path).stem) if title_el is not None else Path(path).stem,
                 source_path=path, source_format="epub")
    manifest = {it.get("id"): it for it in opf.find("opf:manifest", ns)}
    spine = [manifest[i.get("idref")] for i in opf.find("opf:spine", ns) if i.get("idref") in manifest]
    names = set(z.namelist())
    for item in spine:
        href = posixpath.normpath(posixpath.join(opf_dir, unquote(item.get("href"))))
        if href not in names:
            continue
        base = posixpath.dirname(href)

        def read_image(src, base=base):
            p = posixpath.normpath(posixpath.join(base, unquote(src.split("#")[0])))
            return z.read(p) if p in names else None

        soup = BeautifulSoup(z.read(href), "lxml-xml" if href.endswith(".xhtml") else "lxml")
        body = soup.find("body") or soup
        _Walker(D, out_dir, read_image, base).walk(body)
    log(f"EPUB: {len(spine)} spine items, {len(D.blocks)} blocks, "
        f"{sum(b.kind == 'figure' for b in D.blocks)} images")
    return D


def extract_html(path: str, settings, out_dir: Path, log=print) -> Document:
    (out_dir / "images").mkdir(parents=True, exist_ok=True)
    src = Path(path)
    soup = BeautifulSoup(src.read_bytes(), "lxml")
    t = soup.find("title")
    D = Document(title=t.get_text(strip=True) if t else src.stem, source_path=path, source_format="html")

    def read_image(href):
        p = (src.parent / unquote(href.split("#")[0])).resolve()
        return p.read_bytes() if p.exists() else None

    _Walker(D, out_dir, read_image, "").walk(soup.find("body") or soup)
    log(f"HTML: {len(D.blocks)} blocks")
    return D
