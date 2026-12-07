"""Render the final article Markdown as an editable two-column DOCX and PDF."""
from __future__ import annotations
import re
from pathlib import Path
from xml.sax.saxutils import escape

from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (BaseDocTemplate, Frame, PageTemplate, Paragraph,
    Spacer, Image, Table, TableStyle, KeepTogether)
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

ROOT=Path(__file__).resolve().parents[2]
SOURCE=ROOT/"reports/articulo_investigacion.md"
DOCX_OUT=ROOT/"reports/articulo_investigacion.docx"
PDF_OUT=ROOT/"reports/articulo_investigacion.pdf"
BURGUNDY=RGBColor(128,0,32)
BURGUNDY_PDF=colors.HexColor("#800020")

def inline_markup(text:str)->str:
    text=escape(text)
    text=re.sub(r"\*\*(.+?)\*\*",r"<b>\1</b>",text)
    text=re.sub(r"\*(.+?)\*",r"<i>\1</i>",text)
    text=text.replace("–","&#8211;").replace("—","&#8212;")
    return text

def set_columns(section):
    cols=section._sectPr.xpath("./w:cols")
    if cols: node=cols[0]
    else:
        node=OxmlElement("w:cols")
        section._sectPr.append(node)
    node.set(qn("w:num"),"2")
    node.set(qn("w:space"),"360")

def docx_render(lines):
    doc=Document()
    sec=doc.sections[0]
    sec.top_margin=Inches(.55); sec.bottom_margin=Inches(.55)
    sec.left_margin=Inches(.55); sec.right_margin=Inches(.55)
    set_columns(sec)
    column_width = (sec.page_width - sec.left_margin - sec.right_margin - Inches(.25)) / 2
    normal=doc.styles["Normal"]
    normal.font.name="Arial"; normal.font.size=Pt(8.5); normal.font.color.rgb=RGBColor(35,35,35)
    normal.paragraph_format.space_after=Pt(3)
    for style_name,size in [("Heading 1",11),("Heading 2",9.5),("Title",14)]:
        st=doc.styles[style_name]; st.font.name="Arial"; st.font.size=Pt(size); st.font.bold=True; st.font.color.rgb=BURGUNDY
        st.paragraph_format.space_before=Pt(6); st.paragraph_format.space_after=Pt(3)
    i=0
    while i<len(lines):
        line=lines[i].strip()
        if not line: i+=1; continue
        if line.startswith("![") and "](" in line:
            match=re.match(r"!\[(.*?)\]\((.*?)\)",line)
            if match:
                path=(SOURCE.parent/match.group(2)).resolve()
                if path.exists():
                    doc.add_picture(str(path),width=Inches(3.05))
                    doc.paragraphs[-1].paragraph_format.keep_with_next = True
                    cap=doc.add_paragraph(match.group(1)); cap.alignment=1
                    for run in cap.runs: run.italic=True; run.font.size=Pt(7)
            i+=1; continue
        if line.startswith("|"):
            rows=[]
            while i<len(lines) and lines[i].strip().startswith("|"):
                cells=[c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(set(c)<=set("-: ") for c in cells): rows.append(cells)
                i+=1
            if rows:
                table=doc.add_table(rows=0,cols=len(rows[0])); table.style="Light Shading Accent 1"
                table.autofit = False
                fractions = [.32] + [.68 / (len(rows[0]) - 1)] * (len(rows[0]) - 1) if len(rows[0]) > 1 else [1]
                for column, fraction in zip(table.columns, fractions):
                    column.width = int(column_width * fraction)
                for ri,row in enumerate(rows):
                    docx_row = table.add_row()
                    if ri == 0:
                        docx_row._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
                    cells=docx_row.cells
                    for ci,val in enumerate(row):
                        cells[ci].text=re.sub(r"\*\*(.*?)\*\*",r"\1",val)
                        for run in cells[ci].paragraphs[0].runs:
                            run.font.name="Arial"; run.font.size=Pt(7)
                            if ri==0: run.bold=True; run.font.color.rgb=BURGUNDY
                continue
            continue
        if line.startswith("# "):
            p=doc.add_paragraph(style="Title"); p.add_run(re.sub(r"^#\s+","",line)); i+=1; continue
        if line.startswith("## "):
            p=doc.add_paragraph(re.sub(r"^##\s+","",line),style="Heading 1"); i+=1; continue
        if line.startswith("### "):
            p=doc.add_paragraph(re.sub(r"^###\s+","",line),style="Heading 2"); i+=1; continue
        p=doc.add_paragraph()
        if line.startswith("- ") or re.match(r"\d+\.\s",line):
            p.style="List Bullet" if line.startswith("- ") else "List Number"
            line=re.sub(r"^(?:-\s+|\d+\.\s+)","",line)
        text=re.sub(r"\*\*(.+?)\*\*",r"\1",line)
        r=p.add_run(text); r.font.name="Arial"; r.font.size=Pt(8.5)
        i+=1
    doc.save(DOCX_OUT)

def pdf_render(lines):
    font_dir=Path("C:/Windows/Fonts")
    if (font_dir/"arial.ttf").exists():
        pdfmetrics.registerFont(TTFont("Arial",str(font_dir/"arial.ttf")))
        pdfmetrics.registerFont(TTFont("Arial-Bold",str(font_dir/"arialbd.ttf")))
        pdfmetrics.registerFont(TTFont("Arial-Italic",str(font_dir/"ariali.ttf")))
        pdfmetrics.registerFont(TTFont("Arial-BoldItalic",str(font_dir/"arialbi.ttf")))
        pdfmetrics.registerFontFamily("Arial",normal="Arial",bold="Arial-Bold",italic="Arial-Italic",boldItalic="Arial-BoldItalic")
        bodyfont="Arial"; boldfont="Arial-Bold"; italicfont="Arial-Italic"
    else:
        bodyfont="Helvetica"; boldfont="Helvetica-Bold"; italicfont="Helvetica-Oblique"
    styles=getSampleStyleSheet()
    body=ParagraphStyle("Body",parent=styles["BodyText"],fontName=bodyfont,fontSize=7.5,leading=9.1,
        alignment=TA_JUSTIFY,spaceAfter=3,textColor=colors.HexColor("#222222"))
    h1=ParagraphStyle("H1",parent=body,fontName=boldfont,fontSize=10.2,leading=12,
        textColor=BURGUNDY_PDF,spaceBefore=6,spaceAfter=3,keepWithNext=True)
    h2=ParagraphStyle("H2",parent=body,fontName=boldfont,fontSize=8.8,leading=10.2,
        textColor=BURGUNDY_PDF,spaceBefore=4,spaceAfter=2,keepWithNext=True)
    title=ParagraphStyle("TitleCustom",parent=body,fontName=boldfont,fontSize=13.5,leading=16,
        alignment=TA_CENTER,textColor=BURGUNDY_PDF,spaceAfter=8)
    caption=ParagraphStyle("Caption",parent=body,fontName=italicfont,fontSize=6.8,leading=8,
        alignment=TA_CENTER,spaceAfter=4)
    small=ParagraphStyle("Small",parent=body,fontSize=6.5,leading=7.5,alignment=TA_LEFT)
    reference = ParagraphStyle("Reference", parent=body, alignment=TA_LEFT)
    page_w,page_h=letter; margin=0.55*inch; gap=.22*inch
    col_w=(page_w-2*margin-gap)/2
    frame1=Frame(margin,margin,col_w,page_h-2*margin,leftPadding=2,rightPadding=2,topPadding=2,bottomPadding=2,id="left")
    frame2=Frame(margin+col_w+gap,margin,col_w,page_h-2*margin,leftPadding=2,rightPadding=2,topPadding=2,bottomPadding=2,id="right")
    pdf=BaseDocTemplate(str(PDF_OUT),pagesize=letter,leftMargin=margin,rightMargin=margin,topMargin=margin,bottomMargin=margin)
    pdf.addPageTemplates([PageTemplate(id="two-column",frames=[frame1,frame2])])
    story=[]; i=0
    while i<len(lines):
        line=lines[i].strip()
        if not line: i+=1; continue
        if line.startswith("![") and "](" in line:
            match=re.match(r"!\[(.*?)\]\((.*?)\)",line)
            if match:
                path=(SOURCE.parent/match.group(2)).resolve()
                if path.exists():
                    reader=ImageReader(str(path)); iw,ih=reader.getSize()
                    width=min(col_w-8,3.25*inch); height=width*ih/iw
                    group = [Image(str(path), width=width, height=height),
                             Paragraph(inline_markup(match.group(1)), caption)]
                    if story and isinstance(story[-1], Paragraph) and story[-1].text == "Figuras generadas":
                        group.insert(0, story.pop())
                    story.append(KeepTogether(group))
            i+=1; continue
        if line.startswith("|"):
            rows=[]
            while i<len(lines) and lines[i].strip().startswith("|"):
                cells=[c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(set(c)<=set("-: ") for c in cells): rows.append(cells)
                i+=1
            if rows:
                data=[[Paragraph(inline_markup(cell),small) for cell in row] for row in rows]
                fractions = [.32] + [.68 / (len(rows[0]) - 1)] * (len(rows[0]) - 1) if len(rows[0]) > 1 else [1]
                t=Table(data,colWidths=[(col_w-8)*fraction for fraction in fractions],repeatRows=1,hAlign="LEFT")
                t.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#f4e6ea")),
                    ("TEXTCOLOR",(0,0),(-1,0),BURGUNDY_PDF),("GRID",(0,0),(-1,-1),.25,colors.grey),
                    ("VALIGN",(0,0),(-1,-1),"TOP"),("LEFTPADDING",(0,0),(-1,-1),2),
                    ("RIGHTPADDING",(0,0),(-1,-1),2),("TOPPADDING",(0,0),(-1,-1),2),
                    ("BOTTOMPADDING",(0,0),(-1,-1),2)]))
                story.extend([t,Spacer(1,4)])
            continue
        if line.startswith("# "):
            story.append(Paragraph(inline_markup(line[2:]),title)); i+=1; continue
        if line.startswith("## "):
            story.append(Paragraph(inline_markup(line[3:]),h1)); i+=1; continue
        if line.startswith("### "):
            story.append(Paragraph(inline_markup(line[4:]),h2)); i+=1; continue
        if line.startswith("- ") or re.match(r"\d+\.\s",line):
            line="• "+re.sub(r"^(?:-\s+|\d+\.\s+)","",line)
        style = reference if re.match(r"^\[\d+\]", line) else body
        story.append(Paragraph(inline_markup(line), style)); i+=1
    pdf.build(story)

def main():
    lines=SOURCE.read_text(encoding="utf-8").splitlines()
    docx_render(lines); pdf_render(lines)
    print(f"Created {DOCX_OUT.name} and {PDF_OUT.name}")

if __name__=="__main__":main()
