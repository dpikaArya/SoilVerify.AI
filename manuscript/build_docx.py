import csv
import re
import shutil
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt

MAN = Path(__file__).resolve().parent
DESKTOP = Path.home() / "Desktop"
IMAGE_RE = re.compile(r"!\[(.*?)\]\((.*?)\)")
TABLE_RE = re.compile(r"\[TABLE:\s*([^\]]+)\]")


def clean_inline(text):
    text = text.replace("**", "").replace("`", "")
    return text.strip()


def set_cell_text(cell, text, bold=False):
    cell.text = ""
    paragraph = cell.paragraphs[0]
    run = paragraph.add_run(text)
    run.bold = bold
    run.font.size = Pt(7)
    paragraph.paragraph_format.space_after = Pt(0)
    paragraph.paragraph_format.space_before = Pt(0)


def add_table(doc, filename):
    path = MAN / "tables" / filename
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.reader(handle))
    if not rows:
        return
    cols = max(len(r) for r in rows)
    rows = [r + [""] * (cols - len(r)) for r in rows]
    table = doc.add_table(rows=len(rows), cols=cols)
    table.style = "Light Grid Accent 1"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = True
    for i, row in enumerate(rows):
        for j, value in enumerate(row):
            set_cell_text(table.cell(i, j), value, bold=(i == 0))
    doc.add_paragraph()


def add_markdown(doc, markdown_path):
    lines = markdown_path.read_text(encoding="utf-8").splitlines()
    for raw in lines:
        line = raw.rstrip()
        if not line.strip():
            continue
        if line.startswith("# "):
            doc.add_heading(clean_inline(line[2:]), level=0)
            continue
        if line.startswith("## "):
            doc.add_heading(clean_inline(line[3:]), level=1)
            continue
        if line.startswith("### "):
            doc.add_heading(clean_inline(line[4:]), level=2)
            continue
        image = IMAGE_RE.match(line)
        if image:
            caption, rel_path = image.group(1), image.group(2)
            image_path = MAN / rel_path
            if image_path.exists():
                paragraph = doc.add_paragraph()
                paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
                paragraph.add_run().add_picture(str(image_path), width=Inches(6.3))
                cap = doc.add_paragraph(clean_inline(caption))
                cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
                cap.runs[0].italic = True
                cap.runs[0].font.size = Pt(9)
            continue
        table_match = TABLE_RE.match(line)
        if table_match:
            add_table(doc, table_match.group(1).strip())
            continue
        if line.startswith("- "):
            doc.add_paragraph(clean_inline(line[2:]), style="List Bullet")
            continue
        if re.match(r"^\d+\.\s", line):
            doc.add_paragraph(clean_inline(re.sub(r"^\d+\.\s", "", line)), style="List Number")
            continue
        if line.startswith("> "):
            quote = doc.add_paragraph(clean_inline(line[2:]))
            quote.paragraph_format.left_indent = Inches(0.3)
            continue
        if set(line.strip()) == {"-"}:
            doc.add_paragraph()
            continue
        doc.add_paragraph(clean_inline(line))


def build_docx(markdown_name, output_name):
    markdown_name = Path(markdown_name)
    output_name = Path(output_name)
    doc = Document()
    section = doc.sections[0]
    section.top_margin = Inches(0.7)
    section.bottom_margin = Inches(0.7)
    section.left_margin = Inches(0.7)
    section.right_margin = Inches(0.7)
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(10)
    doc.core_properties.title = clean_inline(markdown_name.stem.replace("_", " "))
    doc.core_properties.author = "SoilVerify.AI project"
    add_markdown(doc, MAN / markdown_name)
    output = MAN / output_name
    doc.save(output)
    return output


main_docx = build_docx("SoilVerifyAI_Research_Manuscript.md", "SoilVerifyAI_Research_Manuscript.docx")
supp_docx = build_docx("Supplementary_Materials.md", "Supplementary_Materials.docx")
DESKTOP.mkdir(parents=True, exist_ok=True)
desktop_copy = DESKTOP / "SoilVerifyAI_Research_Manuscript.docx"
shutil.copy2(main_docx, desktop_copy)
print(str(main_docx))
print(str(supp_docx))
print(str(desktop_copy))
