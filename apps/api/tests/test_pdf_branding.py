from app.core.pdf_branding import ORGANIZATION_PDF_FOOTER, draw_organization_pdf_footer


class RecordingCanvas:
    def __init__(self):
        self.calls = []

    def saveState(self):
        self.calls.append(("saveState",))

    def restoreState(self):
        self.calls.append(("restoreState",))

    def setStrokeColor(self, value):
        self.calls.append(("setStrokeColor",))

    def setLineWidth(self, value):
        self.calls.append(("setLineWidth", value))

    def line(self, *args):
        self.calls.append(("line", *args))

    def setFillColor(self, value):
        self.calls.append(("setFillColor",))

    def setFont(self, *args):
        self.calls.append(("setFont", *args))

    def drawCentredString(self, *args):
        self.calls.append(("drawCentredString", *args))


def test_organization_pdf_footer_is_exact_and_drawn_on_each_callback():
    canvas = RecordingCanvas()

    draw_organization_pdf_footer(canvas, None)
    draw_organization_pdf_footer(canvas, None)

    footer_calls = [call for call in canvas.calls if call[0] == "drawCentredString"]
    assert len(footer_calls) == 2
    assert all(call[3] == ORGANIZATION_PDF_FOOTER for call in footer_calls)
    assert ORGANIZATION_PDF_FOOTER == "Powered by OneCore Technologies Ltd"
