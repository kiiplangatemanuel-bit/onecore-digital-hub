"""Shared footer policy for organisation-owned PDF documents.

Platform/Superadmin PDFs must not call this helper. Organisation PDF routes call it
for both first and subsequent pages so attribution is consistent in multi-page files.
"""
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm

ORGANIZATION_PDF_FOOTER = "Powered by OneCore Technologies Ltd"


def draw_organization_pdf_footer(pdf_canvas, document) -> None:
    """Draw mandatory OneCore attribution on every page of a tenant-owned PDF."""
    pdf_canvas.saveState()
    page_width, _ = A4
    pdf_canvas.setStrokeColor(colors.HexColor("#D7DEE8"))
    pdf_canvas.setLineWidth(0.5)
    pdf_canvas.line(18 * mm, 14 * mm, page_width - 18 * mm, 14 * mm)
    pdf_canvas.setFillColor(colors.HexColor("#596579"))
    pdf_canvas.setFont("Helvetica", 8)
    pdf_canvas.drawCentredString(page_width / 2, 9 * mm, ORGANIZATION_PDF_FOOTER)
    pdf_canvas.restoreState()
