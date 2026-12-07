"""Shared building blocks for the numbered PDF stage guides (docs/guides/).

Every stage guide builder (scripts/build_stage_NN_guide.py) uses these, so
all guides look the same and the layout is defined in one place.

Typical use:
    from nyc_taxi_fare.utils.pdf_guide import P, code, step, table, build_pdf
    story = [P("Overview", "h1"), ...]
    build_pdf(out_path, story, stage_title="Stage 01 - Business Understanding Guide")
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Image, KeepTogether, PageBreak, Paragraph, Preformatted, SimpleDocTemplate,
    Spacer, Table, TableStyle,
)

PROJECT_NAME = "NYC Taxi Fare Prediction"

# ---------------------------------------------------------------- fonts
# Arial for text, Consolas for code (Consolas also has the tree characters).
_FONTS = Path(r"C:\Windows\Fonts")
pdfmetrics.registerFont(TTFont("Body", str(_FONTS / "arial.ttf")))
pdfmetrics.registerFont(TTFont("Body-Bold", str(_FONTS / "arialbd.ttf")))
pdfmetrics.registerFont(TTFont("Body-Italic", str(_FONTS / "ariali.ttf")))
pdfmetrics.registerFont(TTFont("Mono", str(_FONTS / "consola.ttf")))
pdfmetrics.registerFont(TTFont("Mono-Bold", str(_FONTS / "consolab.ttf")))
pdfmetrics.registerFontFamily("Body", normal="Body", bold="Body-Bold",
                              italic="Body-Italic", boldItalic="Body-Bold")

# ---------------------------------------------------------------- colours
NAVY = colors.HexColor("#1F3A5F")
ACCENT = colors.HexColor("#2E75B6")
LIGHT = colors.HexColor("#F3F6FA")
CODE_BG = colors.HexColor("#F5F5F5")
BORDER = colors.HexColor("#D0D7DE")
GREY = colors.HexColor("#6A737D")
DONE = "<font color='#1E7B34'><b>Done</b></font>"
OK = "<font color='#1E7B34'><b>OK</b></font>"

# Tree-drawing pieces for folder structures
TREE_T, TREE_L, TREE_V = "\u251c\u2500\u2500 ", "\u2514\u2500\u2500 ", "\u2502   "

# ---------------------------------------------------------------- styles
STYLES = {
    "cover_title": ParagraphStyle("ct", fontName="Body-Bold", fontSize=26, leading=32,
                                  textColor=NAVY, alignment=TA_CENTER),
    "cover_sub": ParagraphStyle("cs", fontName="Body", fontSize=14, leading=20,
                                textColor=ACCENT, alignment=TA_CENTER),
    "cover_meta": ParagraphStyle("cm", fontName="Body", fontSize=10.5, leading=16,
                                 textColor=GREY, alignment=TA_CENTER),
    "h1": ParagraphStyle("h1", fontName="Body-Bold", fontSize=17, leading=22,
                         textColor=NAVY, spaceBefore=4, spaceAfter=8),
    "h2": ParagraphStyle("h2", fontName="Body-Bold", fontSize=11.5, leading=15,
                         textColor=ACCENT, spaceBefore=8, spaceAfter=3),
    "body": ParagraphStyle("b", fontName="Body", fontSize=10, leading=14.5, spaceAfter=4),
    "bullet": ParagraphStyle("bl", fontName="Body", fontSize=10, leading=14,
                             leftIndent=14, bulletIndent=4, spaceAfter=1),
    "note": ParagraphStyle("n", fontName="Body", fontSize=9.5, leading=13.5,
                           textColor=colors.HexColor("#5C4400")),
    "cell": ParagraphStyle("c", fontName="Body", fontSize=9, leading=12),
    "cell_b": ParagraphStyle("cb", fontName="Body-Bold", fontSize=9, leading=12,
                             textColor=colors.white),
    "code": ParagraphStyle("code", fontName="Mono", fontSize=8, leading=10.2),
}

MAX_CHARS = 98        # characters per printed code line (longer lines wrap)
MAX_BOX_LINES = 55    # printed lines per code box, so one box always fits on a page


# ---------------------------------------------------------------- text blocks
def P(text: str, style: str = "body") -> Paragraph:
    """Paragraph; text may contain simple markup such as <b>...</b>."""
    return Paragraph(text, STYLES[style])


def mono(text: str) -> str:
    """Inline monospaced text (file names, code) inside a paragraph."""
    return f"<font name='Mono'>{escape(text)}</font>"


def bullets(items: list[str]) -> list:
    return [Paragraph(t, STYLES["bullet"], bulletText="\u2022") for t in items]


def note(text: str) -> list:
    """Yellow call-out box for lessons learned and warnings."""
    t = Table([[Paragraph(text, STYLES["note"])]], colWidths=[170 * mm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#FFF8E1")),
        ("LINEBEFORE", (0, 0), (0, -1), 3, colors.HexColor("#F2B705")),
        ("LEFTPADDING", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    return [t, Spacer(1, 6)]


# ---------------------------------------------------------------- code boxes
def _code_chunks(text: str) -> list[str]:
    """Wrap long lines, then cut the text into page-sized pieces."""
    printed = []
    for line in text.rstrip("\n").splitlines() or [""]:
        while len(line) > MAX_CHARS:
            printed.append(line[:MAX_CHARS])
            line = "  " + line[MAX_CHARS:]
        printed.append(line)
    return ["\n".join(printed[i:i + MAX_BOX_LINES])
            for i in range(0, len(printed), MAX_BOX_LINES)]


def code(text: str, label: str | None = None) -> list:
    """Grey monospaced box(es) with an optional small caption above."""
    out = []
    if label:
        out.append(Paragraph(f"<font name='Mono-Bold' size='8.5' color='#6A737D'>"
                             f"{escape(label)}</font>", STYLES["body"]))
    for chunk in _code_chunks(text):
        box = Table([[Preformatted(chunk, STYLES["code"])]], colWidths=[170 * mm])
        box.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), CODE_BG),
            ("BOX", (0, 0), (-1, -1), 0.6, BORDER),
            ("LEFTPADDING", (0, 0), (-1, -1), 7), ("RIGHTPADDING", (0, 0), (-1, -1), 7),
            ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]))
        out.append(box)
    out.append(Spacer(1, 5))
    return out


# ---------------------------------------------------------------- images
def image(path: Path, caption: str | None = None, width_mm: float = 170,
          max_height_mm: float = 200) -> list:
    """A PNG scaled to the text width (aspect ratio kept), with an optional caption."""
    from reportlab.lib.utils import ImageReader
    w, h = ImageReader(str(path)).getSize()
    width = width_mm * mm
    height = width * h / w
    if height > max_height_mm * mm:                 # tall images: fit the height instead
        height = max_height_mm * mm
        width = height * w / h
    out = [Image(str(path), width=width, height=height)]
    if caption:
        out.append(Paragraph(f"<font size='8.5' color='#6A737D'>{escape(caption)}</font>",
                             STYLES["body"]))
    out.append(Spacer(1, 6))
    return [KeepTogether(out)]


# ---------------------------------------------------------------- tables
def table(header: list[str], rows: list[list], widths_mm: list[float]) -> list:
    """Navy header row, zebra rows; cells may contain simple markup."""
    data = [[Paragraph(escape(h), STYLES["cell_b"]) for h in header]]
    data += [[Paragraph(str(c), STYLES["cell"]) for c in r] for r in rows]
    t = Table(data, colWidths=[w * mm for w in widths_mm], repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT]),
        ("GRID", (0, 0), (-1, -1), 0.4, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    return [t, Spacer(1, 7)]


def meta_table(rows: list[tuple[str, str]]) -> Table:
    """Two-column key/value table used on the cover page."""
    t = Table([[P(f"<b>{a}</b>", "cell"), P(escape(b), "cell")] for a, b in rows],
              colWidths=[30 * mm, 120 * mm], hAlign="CENTER")
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, BORDER),
                           ("BACKGROUND", (0, 0), (0, -1), LIGHT),
                           ("TOPPADDING", (0, 0), (-1, -1), 4),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
    return t


# ---------------------------------------------------------------- page sections
def cover_page(subtitle: str, meta: list[tuple[str, str]]) -> list:
    """Title, subtitle and a key/value table, followed by a page break."""
    return [Spacer(1, 60 * mm),
            P(PROJECT_NAME, "cover_title"), Spacer(1, 6 * mm),
            P(escape(subtitle), "cover_sub"), Spacer(1, 4 * mm),
            P("Step-by-step record of every action, command, file and result", "cover_meta"),
            Spacer(1, 40 * mm), meta_table(meta), PageBreak()]


def step(num: int, title: str, what: str, why: list[str], files=(), commands=(),
         extra=(), result=None) -> list:
    """One step: What / Why / File content / Command / extra / Result, then a page break.

    files:    [(display path, file text)]
    commands: [(label, command text)]
    extra:    flowables or lists of flowables shown after the commands
    result:   list of flowables
    """
    flow = [KeepTogether([P(f"Step {num}: {escape(title)}", "h1"), P("What", "h2"), P(what)])]
    flow += [P("Why", "h2")] + bullets(why)
    for path, text in files:
        flow.append(P(f"File content: {mono(path)}", "h2"))
        flow += code(text)
    if commands:
        flow.append(P("Command", "h2"))
        for label, text in commands:
            flow += code(text, label)
    for item in extra:
        flow += item if isinstance(item, list) else [item]
    if result:
        flow.append(P("Result", "h2"))
        flow += result
    flow.append(PageBreak())
    return flow


# ---------------------------------------------------------------- helpers
def read_text(root: Path, rel: str) -> str:
    """Read a project file (path relative to the project root)."""
    return (root / rel).read_text(encoding="utf-8")


def run_pytest(root: Path, test_paths: list[str]) -> str:
    """Run the given tests now and return pytest's verbose output (blank lines removed)."""
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", *test_paths, "-v", "-p", "no:cacheprovider"],
        cwd=root, capture_output=True, text=True)
    return "\n".join(ln for ln in proc.stdout.splitlines() if ln.strip())


# ---------------------------------------------------------------- build
def build_pdf(out: Path, story: list, stage_title: str) -> Path:
    """Write the PDF: plain cover page, then header/footer with page numbers."""
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)

    def cover(canvas, doc):
        canvas.saveState()
        w, h = A4
        canvas.setFillColor(NAVY)
        canvas.rect(0, h - 18 * mm, w, 18 * mm, fill=1, stroke=0)
        canvas.rect(0, 0, w, 10 * mm, fill=1, stroke=0)
        canvas.restoreState()

    def decorate(canvas, doc):
        canvas.saveState()
        w, h = A4
        canvas.setStrokeColor(BORDER)
        canvas.setLineWidth(0.5)
        canvas.line(20 * mm, h - 14 * mm, w - 20 * mm, h - 14 * mm)
        canvas.line(20 * mm, 14 * mm, w - 20 * mm, 14 * mm)
        canvas.setFont("Body", 8)
        canvas.setFillColor(GREY)
        canvas.drawString(20 * mm, h - 12 * mm, PROJECT_NAME)
        canvas.drawRightString(w - 20 * mm, h - 12 * mm, stage_title)
        canvas.drawString(20 * mm, 10 * mm, out.name)
        canvas.drawRightString(w - 20 * mm, 10 * mm, f"Page {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(str(out), pagesize=A4,
                            leftMargin=20 * mm, rightMargin=20 * mm,
                            topMargin=20 * mm, bottomMargin=20 * mm,
                            title=f"{PROJECT_NAME} - {stage_title}",
                            author=f"{PROJECT_NAME} project")
    doc.build(story, onFirstPage=cover, onLaterPages=decorate)
    return out
