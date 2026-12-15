"""Utilitaires d'export Excel / PDF partagés par plusieurs routeurs (demande du
15/12/2026 : « rajouter une option de téléchargement de différents rapports en
formats excel, pdf etc. [...] étaler aux besoins de notre plateforme »).

Génération à la volée (pas de fichier stocké côté serveur) : chaque endpoint
d'export construit les lignes/colonnes à partir de l'état réel de la base,
jamais d'un instantané figé.
"""
from io import BytesIO
from typing import Dict, List, Optional, Sequence

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

HEADER_FILL = PatternFill(start_color="1B2A4A", end_color="1B2A4A", fill_type="solid")
HEADER_FONT = Font(color="FFFFFF", bold=True, name="Arial", size=10.5)
BODY_FONT = Font(name="Arial", size=10)


def build_xlsx_table(title: str, headers: Sequence[str], rows: List[Sequence]) -> bytes:
    """Construit un classeur Excel (une feuille) à partir d'un en-tête et de
    lignes déjà formatées en chaînes/valeurs affichables."""
    wb = Workbook()
    ws = wb.active
    ws.title = title[:31] or "Export"

    for col_idx, header in enumerate(headers, start=1):
        cell = ws.cell(row=1, column=col_idx, value=header)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    ws.freeze_panes = "A2"
    ws.row_dimensions[1].height = 28

    for r_idx, row in enumerate(rows, start=2):
        for c_idx, value in enumerate(row, start=1):
            cell = ws.cell(row=r_idx, column=c_idx, value=value)
            cell.font = BODY_FONT
            cell.alignment = Alignment(vertical="top", wrap_text=True)

    for col_idx in range(1, len(headers) + 1):
        ws.column_dimensions[get_column_letter(col_idx)].width = 26

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def build_pdf_table(
    title: str,
    subtitle: Optional[str],
    headers: Sequence[str],
    rows: List[Sequence],
    generated_note: Optional[str] = None,
) -> bytes:
    """Construit un PDF paysage listant un tableau (export du calendrier des
    rapports, du registre des obligations, de la bibliothèque réglementaire...)."""
    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=landscape(A4),
        leftMargin=1.2 * cm,
        rightMargin=1.2 * cm,
        topMargin=1.2 * cm,
        bottomMargin=1.2 * cm,
        title=title,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("CIPTitle", parent=styles["Title"], fontSize=15, spaceAfter=2)
    sub_style = ParagraphStyle("CIPSub", parent=styles["Normal"], fontSize=9, textColor=colors.HexColor("#555555"))
    cell_style = ParagraphStyle("CIPCell", parent=styles["Normal"], fontSize=7.5, leading=9.5)
    header_style = ParagraphStyle("CIPHeader", parent=styles["Normal"], fontSize=8, textColor=colors.white, leading=10)

    elements = [Paragraph(title, title_style)]
    if subtitle:
        elements.append(Paragraph(subtitle, sub_style))
    if generated_note:
        elements.append(Paragraph(generated_note, sub_style))
    elements.append(Spacer(1, 10))

    table_data = [[Paragraph(h, header_style) for h in headers]]
    for row in rows:
        table_data.append([Paragraph("" if v is None else str(v), cell_style) for v in row])

    n_cols = len(headers)
    avail_width = landscape(A4)[0] - 2.4 * cm
    col_width = avail_width / n_cols
    table = Table(table_data, colWidths=[col_width] * n_cols, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1B2A4A")),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CCCCCC")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F3F5F9")]),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    elements.append(table)
    doc.build(elements)
    return buf.getvalue()


def build_pdf_fiche(title: str, subtitle: Optional[str], sections: List[Dict]) -> bytes:
    """PDF « fiche » (une entrée détaillée) : chaque section est
    {"heading": str optionnel, "fields": [(label, valeur), ...]} ou
    {"heading": str, "table": {"headers": [...], "rows": [[...]]}} pour un
    historique."""
    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4,
        leftMargin=1.6 * cm, rightMargin=1.6 * cm, topMargin=1.6 * cm, bottomMargin=1.6 * cm,
        title=title,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("CIPTitle", parent=styles["Title"], fontSize=16, spaceAfter=2)
    sub_style = ParagraphStyle("CIPSub", parent=styles["Normal"], fontSize=9.5, textColor=colors.HexColor("#555555"), spaceAfter=10)
    heading_style = ParagraphStyle("CIPHeading", parent=styles["Heading3"], fontSize=11.5, spaceBefore=12, spaceAfter=6, textColor=colors.HexColor("#1B2A4A"))
    label_style = ParagraphStyle("CIPLabel", parent=styles["Normal"], fontSize=9, textColor=colors.HexColor("#555555"))
    value_style = ParagraphStyle("CIPValue", parent=styles["Normal"], fontSize=10, leading=13)
    cell_style = ParagraphStyle("CIPCell", parent=styles["Normal"], fontSize=8.5, leading=11)
    header_style = ParagraphStyle("CIPHeader", parent=styles["Normal"], fontSize=8.5, textColor=colors.white)

    elements = [Paragraph(title, title_style)]
    if subtitle:
        elements.append(Paragraph(subtitle, sub_style))

    for section in sections:
        heading = section.get("heading")
        if heading:
            elements.append(Paragraph(heading, heading_style))
        if "fields" in section:
            data = [
                [Paragraph(label, label_style), Paragraph(("—" if value in (None, "") else str(value)), value_style)]
                for label, value in section["fields"]
            ]
            t = Table(data, colWidths=[5 * cm, 12 * cm])
            t.setStyle(TableStyle([
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LINEBELOW", (0, 0), (-1, -1), 0.3, colors.HexColor("#E3E6ED")),
            ]))
            elements.append(t)
        elif "table" in section:
            tbl = section["table"]
            headers = tbl["headers"]
            table_data = [[Paragraph(h, header_style) for h in headers]]
            for row in tbl["rows"]:
                table_data.append([Paragraph("—" if v in (None, "") else str(v), cell_style) for v in row])
            n_cols = len(headers)
            avail_width = A4[0] - 3.2 * cm
            t = Table(table_data, colWidths=[avail_width / n_cols] * n_cols, repeatRows=1)
            t.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1B2A4A")),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CCCCCC")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F3F5F9")]),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]))
            elements.append(t)
            if not tbl["rows"]:
                elements.append(Paragraph("Aucune donnée.", sub_style))

    doc.build(elements)
    return buf.getvalue()
