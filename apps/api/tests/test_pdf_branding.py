from types import SimpleNamespace

from app.core import pdf_branding
from app.core.pdf_branding import (
    ORGANIZATION_PDF_FOOTER,
    PLATFORM_PDF_BRAND,
    draw_organization_pdf_footer,
    draw_platform_pdf_header,
    organization_pdf_page,
)


class RecordingCanvas:
    def __init__(self):
        self.calls = []

    def saveState(self): self.calls.append(("saveState",))
    def restoreState(self): self.calls.append(("restoreState",))
    def setStrokeColor(self, value): self.calls.append(("setStrokeColor",))
    def setLineWidth(self, value): self.calls.append(("setLineWidth", value))
    def line(self, *args): self.calls.append(("line", *args))
    def setFillColor(self, value): self.calls.append(("setFillColor",))
    def setFont(self, *args): self.calls.append(("setFont", *args))
    def drawCentredString(self, *args): self.calls.append(("drawCentredString", *args))
    def drawString(self, *args): self.calls.append(("drawString", *args))
    def drawImage(self, *args, **kwargs): self.calls.append(("drawImage", *args))
    def roundRect(self, *args, **kwargs): self.calls.append(("roundRect", *args))
    def circle(self, *args, **kwargs): self.calls.append(("circle", *args))


def test_organization_pdf_footer_is_exact_and_drawn_on_each_callback():
    canvas = RecordingCanvas()

    draw_organization_pdf_footer(canvas, None)
    draw_organization_pdf_footer(canvas, None)

    footer_calls = [call for call in canvas.calls if call[0] == "drawCentredString"]
    assert len(footer_calls) == 2
    assert all(call[3] == ORGANIZATION_PDF_FOOTER for call in footer_calls)
    assert ORGANIZATION_PDF_FOOTER == "Powered by OneCore Technologies Ltd"


def test_platform_pdf_branding_is_onecore_only_and_has_no_powered_by_footer():
    canvas = RecordingCanvas()

    draw_platform_pdf_header(canvas, None)

    visible_text = [call[-1] for call in canvas.calls if call[0] in {"drawString", "drawCentredString"}]
    assert visible_text == [PLATFORM_PDF_BRAND]
    assert ORGANIZATION_PDF_FOOTER not in visible_text
    assert not any(call[0] == "drawCentredString" for call in canvas.calls)


def test_organization_pdf_page_uses_the_organization_identity_and_footer(monkeypatch):
    brand = SimpleNamespace(
        display_name="Acme Kenya Ltd", logo_url="", support_email="office@example.test",
        support_phone="+254700000000", website_url="https://example.test",
    )
    organization = SimpleNamespace(name="Acme Kenya")
    identity = SimpleNamespace(data={"legal_name":"Acme Kenya Limited","trading_name":"Acme Kenya","address_line1":"Westlands Road","city":"Nairobi","country":"Kenya","contact_email":"legal@example.test","contact_phone":"+254700000000","website_url":"https://example.test"})
    class Query:
        def __init__(self, model): self.model = model
        def filter_by(self, **kwargs): return self
        def first(self):
            if self.model.__name__ == "OrganizationBrandProfile": return brand
            if self.model.__name__ == "Organization": return organization
            if self.model.__name__ == "Record": return identity
            return None
    class FakeDB:
        def query(self, model): return Query(model)

    monkeypatch.setattr(pdf_branding, "_private_object_client", lambda: None)
    callback = organization_pdf_page(FakeDB(), 7)
    canvas = RecordingCanvas()
    callback(canvas, None)

    visible_text = [call[-1] for call in canvas.calls if call[0] in {"drawString", "drawCentredString"}]
    assert "Acme Kenya" in visible_text
    assert "Westlands Road | Nairobi | Kenya | legal@example.test | +254700000000 | https://example.test" in visible_text
    assert ORGANIZATION_PDF_FOOTER in visible_text
