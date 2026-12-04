"""Document model shared by all extractors, the translator and the writers."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Label:
    """One piece of text inside a figure.

    bbox is in PDF points (vector figures, page coordinates) or in image pixels
    (raster figures).
    """
    text: str
    bbox: tuple[float, float, float, float]
    size: float = 9.0          # font size (pt for vector, px for raster)
    color: int = 0x000000      # sRGB int
    bold: bool = False
    align: str = "left"        # left | center | right
    rotate: int = 0            # 0, 90, 180, 270 (counter-clockwise, PyMuPDF convention)
    translate: bool = True     # False for pure numbers, years, units ...
    zh: Optional[str] = None


@dataclass
class Figure:
    kind: str                          # "vector" (PDF region) | "raster" (image file)
    name: str                          # file stem, e.g. p008_fig01
    page: Optional[int] = None         # 0-based PDF page index
    rect: Optional[tuple[float, float, float, float]] = None   # PDF region
    image_path: Optional[str] = None   # raster source image (already on disk)
    labels: list[Label] = field(default_factory=list)
    caption: Optional["Block"] = None
    out_path: Optional[str] = None     # translated image (relative to output dir)
    orig_path: Optional[str] = None    # original image (relative to output dir)
    note: str = ""                     # warnings shown under the figure
    # Slide mode: the whole page is one figure; its title and main text are also written as text.
    slide: bool = False
    equation: bool = False             # display formula kept as an image, never translated or OCR'd
    title_idx: list[int] = field(default_factory=list)   # labels forming the slide title
    text_idx: list[int] = field(default_factory=list)    # labels listed as readable text


@dataclass
class Block:
    kind: str                 # heading | para | list | quote | note | table | figure | code | scanned
    text: str = ""
    level: int = 0            # heading level 1..4
    page: Optional[int] = None
    translate: bool = True
    zh: Optional[str] = None
    rows: Optional[list[list[str]]] = None       # table cells (source)
    zh_rows: Optional[list[list[str]]] = None    # table cells (translated)
    caption: Optional["Block"] = None            # table caption
    figure: Optional[Figure] = None
    image_path: Optional[str] = None             # scanned page render
    bbox: Optional[tuple[float, float, float, float]] = None  # used during PDF ordering
    # Page-layout HTML (PDF only): where the text sits on the page and how it looks.
    size: float = 0.0                             # font size in pt
    bold: bool = False
    color: int = 0
    parts: list = field(default_factory=list)     # [[page, bbox, n_chars], …] (paragraphs may span pages)
    cell_boxes: Optional[list] = None             # table: bbox per cell (or None), aligned with rows


@dataclass
class Document:
    title: str
    source_path: str
    blocks: list[Block] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    source_format: str = ""
    page_sizes: dict = field(default_factory=dict)   # PDF: page index -> (width, height) in pt
    ocr_pages: set = field(default_factory=set)      # PDF: scanned pages with an invisible OCR text layer
    two_col_pages: set = field(default_factory=set)  # PDF: pages read as two text columns
