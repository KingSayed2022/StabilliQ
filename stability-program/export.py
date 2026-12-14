"""One document model (title + sections of tables) written to Word or PDF."""
from html import escape
from docx import Document
from docx.enum.section import WD_ORIENT
from PySide6.QtGui import QTextDocument, QPdfWriter, QPageSize, QPageLayout

def write(path, title, sections, images=()):
    if path.lower().endswith(".pdf"):
        body = f"<h2>{escape(title)}</h2>"
        for head, table in sections:
            body += f"<h3>{escape(head)}</h3><table border=1 cellspacing=0 cellpadding=4 width='100%'>"
            body += "".join("<tr>" + "".join(f"<td>{escape(str(v))}</td>" for v in r) + "</tr>" for r in table)
            body += "</table>"
        body += "".join(f"<p><img src='{escape(i)}' width='600'></p>" for i in images)
        pdf = QPdfWriter(path)
        pdf.setPageSize(QPageSize(QPageSize.A4))
        pdf.setPageOrientation(QPageLayout.Landscape)
        doc = QTextDocument()
        doc.setHtml(body)
        doc.print_(pdf)
        return
    doc = Document()
    s = doc.sections[0]
    s.orientation = WD_ORIENT.LANDSCAPE
    s.page_width, s.page_height = s.page_height, s.page_width
    doc.add_heading(title, 1)
    for head, table in sections:
        doc.add_heading(head, 2)
        t = doc.add_table(rows=len(table), cols=len(table[0]))
        t.style = "Table Grid"
        for row, values in zip(t.rows, table):
            for cell, v in zip(row.cells, values):
                cell.text = str(v)
    for i in images:
        doc.add_picture(i, width=s.page_width - s.left_margin - s.right_margin - 1800000)
    doc.save(path)
