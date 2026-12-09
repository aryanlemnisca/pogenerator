"""
Render a Purchase Order PDF in the BioAI "Service PO" template style.

Built with ReportLab and bundled fonts, so it needs no system libraries and
renders identically on Vercel, Docker or a laptop. Unlike the old xlsx
output, the layout is computed here: long descriptions wrap, many items
paginate with a repeated table header, and nothing gets clipped by fixed
row heights.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from schemas import POPayload

TEMPLATE_DIR = Path(__file__).parent / "po_template"
COMPANY_PATH = TEMPLATE_DIR / "company.json"
ANNEXURE_PATH = TEMPLATE_DIR / "annexure.txt"
FONT_DIR = TEMPLATE_DIR / "fonts"

TWO_PLACES = Decimal("0.01")


# ---------------------------------------------------------------- numbers ---

def _d(x: float | None) -> Decimal:
    return Decimal(str(x)) if x is not None else Decimal(0)


def _round(x: Decimal) -> Decimal:
    return x.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def format_inr(x: Decimal) -> str:
    """12345678.5 -> '1,23,45,678.50' (Indian digit grouping)."""
    x = _round(x)
    sign = "-" if x < 0 else ""
    whole, frac = f"{abs(x):.2f}".split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups + [tail])
    return f"{sign}{whole}.{frac}"


def format_number(x: float | None) -> str:
    """Quantities / percentages: drop a trailing .0, keep real decimals."""
    if x is None:
        return ""
    d = Decimal(str(x)).normalize()
    s = format(d, "f")
    return s


_ONES = [
    "", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine",
    "Ten", "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen",
    "Seventeen", "Eighteen", "Nineteen",
]
_TENS = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]


def _two_digits(n: int) -> str:
    if n < 20:
        return _ONES[n]
    return (_TENS[n // 10] + (" " + _ONES[n % 10] if n % 10 else "")).strip()


def _three_digits(n: int) -> str:
    hundred, rest = divmod(n, 100)
    parts = []
    if hundred:
        parts.append(f"{_ONES[hundred]} Hundred")
    if rest:
        parts.append(_two_digits(rest))
    return " ".join(parts)


def _int_to_indian_words(n: int) -> str:
    if n == 0:
        return "Zero"
    parts = []
    crore, n = divmod(n, 10_000_000)
    lakh, n = divmod(n, 100_000)
    thousand, n = divmod(n, 1000)
    if crore:
        parts.append(f"{_int_to_indian_words(crore)} Crore")
    if lakh:
        parts.append(f"{_two_digits(lakh)} Lakh")
    if thousand:
        parts.append(f"{_two_digits(thousand)} Thousand")
    if n:
        parts.append(_three_digits(n))
    return " ".join(parts)


def amount_in_words(x: Decimal) -> str:
    x = _round(x)
    rupees = int(x)
    paise = int((x - rupees) * 100)
    words = f"Indian Rupees {_int_to_indian_words(rupees)}"
    if paise:
        words += f" and {_two_digits(paise)} Paise"
    return words + " only"


# ----------------------------------------------------------------- context ---

@dataclass
class _Line:
    n: int
    description: str
    catalog_number: str
    brand: str
    qty: str
    rate: str
    discount: str
    taxable: str
    gst: str
    amount: str


_NULLISH = {"null", "none", "n/a", "na", "nil", "-", "--", "undefined"}


def clean(s: str | None) -> str:
    """Strip whitespace and drop placeholder values the extractor sometimes emits."""
    s = (s or "").strip()
    return "" if s.lower() in _NULLISH else s


def clean_contact(s: str | None) -> str:
    """'Telephone: 080-1; M: null; a@b.in' -> 'Telephone: 080-1 · a@b.in'."""
    parts = []
    for raw in re.split(r"[;·|]", s or ""):
        part = raw.strip()
        value = part.split(":", 1)[1] if ":" in part else part
        if clean(value):
            parts.append(part)
    return " · ".join(parts)


def _company() -> dict:
    return json.loads(COMPANY_PATH.read_text())


def build_context(payload: POPayload) -> dict:
    meta, vendor = payload.meta, payload.vendor

    lines: list[_Line] = []
    taxable_total = Decimal(0)
    gst_by_rate: dict[Decimal, Decimal] = {}
    show_discount = False

    for i, item in enumerate(payload.items, start=1):
        qty, rate = _d(item.qty.value), _d(item.rate.value)
        disc, gst_pct = _d(item.discount_percent.value), _d(item.gst_percent.value)
        taxable = _round(qty * rate * (1 - disc / 100))
        gst_amt = _round(taxable * gst_pct / 100)
        taxable_total += taxable
        gst_by_rate[gst_pct] = gst_by_rate.get(gst_pct, Decimal(0)) + gst_amt
        if disc:
            show_discount = True
        lines.append(
            _Line(
                n=i,
                description=clean(item.description.value),
                catalog_number=clean(item.catalog_number.value),
                brand=clean(item.brand.value),
                qty=format_number(item.qty.value),
                rate=format_inr(rate),
                discount=f"{format_number(item.discount_percent.value)}%" if disc else "—",
                taxable=format_inr(taxable),
                gst=f"{format_number(item.gst_percent.value) or '0'}%",
                amount=format_inr(taxable + gst_amt),
            )
        )

    gst_total = sum(gst_by_rate.values(), Decimal(0))
    grand_total = taxable_total + gst_total
    gst_rows = [
        {"label": f"GST @ {format_number(float(rate)) or '0'}%", "amount": format_inr(amt)}
        for rate, amt in sorted(gst_by_rate.items())
        if amt or len(gst_by_rate) == 1
    ]

    reference = clean(meta.ref_number.value)
    quote_date = clean(meta.quote_date.value)
    if reference and quote_date:
        reference = f"Quotation {reference} dated {quote_date}"
    elif quote_date:
        reference = f"Quotation dated {quote_date}"
    elif reference:
        reference = f"Quotation {reference}"

    meta_rows = [
        ("Date", clean(meta.date.value), "Place of supply", clean(meta.place_of_supply.value)),
        ("PO type", clean(meta.po_type.value), "Reference", reference),
        ("Delivery", clean(meta.delivery_date.value), "Dispatch", clean(meta.dispatch_instructions.value)),
    ]
    extras = [
        (label, clean(v.value))
        for label, v in (("Inco terms", meta.inco_terms), ("PO revision", meta.po_revision))
        if clean(v.value)
    ]
    if extras:
        extras += [("", "")] * (len(extras) % 2)
        for a, b in zip(extras[::2], extras[1::2]):
            meta_rows.append((a[0], a[1], b[0], b[1]))

    milestones = [m.model_dump() for m in payload.payment_milestones if m.label or m.amount or m.terms]
    if not milestones and clean(meta.payment_terms.value):
        milestones = [{"label": "Payment terms", "amount": clean(meta.payment_terms.value), "terms": ""}]

    return {
        "company": _company(),
        "po_number": clean(meta.po_number.value),
        "is_draft": payload.is_draft,
        "meta_rows": meta_rows,
        "vendor": {
            "name": clean(vendor.name.value),
            "address_lines": [clean(l.value) for l in vendor.address_lines if clean(l.value)],
            "gst": clean(vendor.gst.value),
            "cin": clean(vendor.cin.value),
            "contact": clean_contact(vendor.contact_line.value),
        },
        "lines": lines,
        "show_discount": show_discount,
        "taxable_total": format_inr(taxable_total),
        "gst_rows": gst_rows,
        "grand_total": format_inr(grand_total),
        "amount_words": amount_in_words(grand_total),
        "milestones": milestones,
        "prepared_by": clean(payload.prepared_by),
        "prepared_by_title": clean(payload.prepared_by_title),
        "authorized_signature": clean(payload.authorized_signature),
        "authorized_signatory_title": clean(payload.authorized_signatory_title),
    }




# --------------------------------------------------------------- rendering ---

from xml.sax.saxutils import escape as _esc  # noqa: E402

from reportlab.lib import colors  # noqa: E402
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT, TA_RIGHT  # noqa: E402
from reportlab.lib.pagesizes import A4  # noqa: E402
from reportlab.lib.styles import ParagraphStyle  # noqa: E402
from reportlab.lib.units import mm  # noqa: E402
from reportlab.pdfbase import pdfmetrics  # noqa: E402
from reportlab.pdfbase.ttfonts import TTFont  # noqa: E402
from reportlab.pdfgen import canvas as rl_canvas  # noqa: E402
from reportlab.platypus import (  # noqa: E402
    BaseDocTemplate, CondPageBreak, Frame, HRFlowable, KeepTogether, PageBreak,
    PageTemplate, Paragraph, Spacer, Table, TableStyle,
)

PAGE_W, PAGE_H = A4
MARGIN_L, MARGIN_R, MARGIN_T, MARGIN_B = 22 * mm, 18 * mm, 27 * mm, 38 * mm
CONTENT_W = PAGE_W - MARGIN_L - MARGIN_R

BLUE = colors.HexColor("#4F81BD")
BLUE_TEXT = colors.HexColor("#4472C4")
GRID = colors.HexColor("#D6DFEB")
LABEL_BG = colors.HexColor("#EEF2F8")
VALUE_BG = colors.HexColor("#F7F9FC")
CARD_BG = colors.HexColor("#F4F7FB")
INK = colors.HexColor("#222222")
MUTED = colors.HexColor("#555555")


def _register_fonts() -> None:
    if "Carlito" in pdfmetrics.getRegisteredFontNames():
        return
    for name, file in [
        ("Carlito", "Carlito-Regular.ttf"), ("Carlito-Bold", "Carlito-Bold.ttf"),
        ("Carlito-Italic", "Carlito-Italic.ttf"), ("Carlito-BoldItalic", "Carlito-BoldItalic.ttf"),
        ("LiberationSans", "LiberationSans-Regular.ttf"), ("LiberationSans-Bold", "LiberationSans-Bold.ttf"),
    ]:
        pdfmetrics.registerFont(TTFont(name, str(FONT_DIR / file)))
    pdfmetrics.registerFontFamily(
        "Carlito", normal="Carlito", bold="Carlito-Bold", italic="Carlito-Italic", boldItalic="Carlito-BoldItalic",
    )


def _style(name: str, **kw) -> ParagraphStyle:
    base = dict(fontName="Carlito", fontSize=9.5, leading=12.8, textColor=INK)
    base.update(kw)
    return ParagraphStyle(name, **base)


S = {
    "body": _style("body"),
    "cell": _style("cell", fontSize=9, leading=12),
    "cell_r": _style("cell_r", fontSize=9, leading=12, alignment=TA_RIGHT),
    "cell_c": _style("cell_c", fontSize=9, leading=12, alignment=TA_CENTER),
    "sub": _style("sub", fontSize=7.5, leading=9.5, textColor=colors.HexColor("#666666")),
    "th": _style("th", fontName="Carlito-Bold", fontSize=7.5, leading=9.5, textColor=colors.white),
    "th_r": _style("th_r", fontName="Carlito-Bold", fontSize=7.5, leading=9.5, textColor=colors.white, alignment=TA_RIGHT),
    "th_c": _style("th_c", fontName="Carlito-Bold", fontSize=7.5, leading=9.5, textColor=colors.white, alignment=TA_CENTER),
    "k": _style("k", fontName="Carlito-Bold", fontSize=7.5, leading=10, textColor=MUTED),
    "label": _style("label", fontName="Carlito-Bold", fontSize=7.5, leading=10, textColor=BLUE_TEXT),
    "party_name": _style("party_name", fontName="Carlito-Bold", fontSize=12, leading=15, spaceBefore=1, spaceAfter=1.5),
    "party": _style("party", fontSize=9.5, leading=13.5),
    "title": _style("title", fontName="Carlito-Bold", fontSize=15, leading=18),
    "po_no": _style("po_no", fontName="Carlito-Bold", fontSize=15, leading=18, textColor=BLUE_TEXT, alignment=TA_RIGHT),
    "section": _style("section", fontName="Carlito-Bold", fontSize=8, leading=10, textColor=BLUE_TEXT, spaceBefore=5 * mm, spaceAfter=1.5 * mm),
    "tot": _style("tot", fontSize=9.5, leading=12),
    "tot_r": _style("tot_r", fontSize=9.5, leading=12, alignment=TA_RIGHT),
    "grand": _style("grand", fontName="Carlito-Bold", fontSize=12, leading=15),
    "grand_r": _style("grand_r", fontName="Carlito-Bold", fontSize=12, leading=15, alignment=TA_RIGHT),
    "words": _style("words", fontName="Carlito-Italic", spaceBefore=2.5 * mm),
    "card_amt": _style("card_amt", fontName="Carlito-Bold", fontSize=13, leading=16, textColor=BLUE_TEXT, spaceBefore=1, spaceAfter=1),
    "card_terms": _style("card_terms", fontSize=8, leading=10.5),
    "sig_head": _style("sig_head", fontName="Carlito-Bold"),
    "sig_name": _style("sig_name", fontName="Carlito-Bold"),
    "sig_muted": _style("sig_muted", fontSize=8.5, leading=11, textColor=MUTED),
    "h2": _style("h2", fontName="Carlito-Bold", fontSize=13, leading=16),
    "lead": _style("lead", fontSize=10.5, leading=15, spaceBefore=3 * mm, spaceAfter=3 * mm),
    "annex": _style("annex", fontSize=8.6, leading=11.9, alignment=TA_JUSTIFY, spaceAfter=1.6 * mm),
    "rev": _style("rev", fontSize=7.5, leading=10, textColor=colors.HexColor("#777777"), spaceBefore=4 * mm),
}


def _p(text: str, style: str) -> Paragraph:
    """Paragraph from plain (user) text: escaped, newlines kept."""
    return Paragraph(_esc(text).replace("\n", "<br/>"), S[style])


def _annexure_paragraphs() -> list[str]:
    lines = ANNEXURE_PATH.read_text(encoding="utf-8").splitlines()
    return [l for l in lines if l.strip() and not l.startswith("#")]


class _NumberedCanvas(rl_canvas.Canvas):
    """Defers pages so the footer can print 'Page X of Y'."""

    def __init__(self, *args, footer_label: str = "", **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_pages: list[dict] = []
        self._footer_label = footer_label

    def showPage(self):
        self._saved_pages.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total = len(self._saved_pages)
        for state in self._saved_pages:
            self.__dict__.update(state)
            self.setFont("LiberationSans", 6.5)
            self.setFillColor(colors.HexColor("#777777"))
            self.drawCentredString(
                PAGE_W / 2, 11 * mm, f"{self._footer_label}  ·  Page {self._pageNumber} of {total}"
            )
            super().showPage()
        super().save()


def _draw_page(c: rl_canvas.Canvas, company: dict, is_draft: bool) -> None:
    """Fixed artwork on every page: corner accent, header, footer band + text, draft mark."""
    c.saveState()

    def poly(points, color, alpha=1.0):
        c.setFillColor(color)
        c.setFillAlpha(alpha)
        path = c.beginPath()
        (x0, y0), *rest = points
        path.moveTo(x0 * mm, PAGE_H - y0 * mm)
        for x, y in rest:
            path.lineTo(x * mm, PAGE_H - y * mm)
        path.close()
        c.drawPath(path, stroke=0, fill=1)

    # top-right corner accent (coordinates in mm from the top-left corner)
    poly([(163, 2.2), (210, 2.2), (210, 30)], colors.HexColor("#DCE6F2"))
    poly([(171, 2.2), (210, 2.2), (210, 25)], colors.HexColor("#B8CCE4"))
    poly([(181, 2.2), (210, 2.2), (210, 19)], colors.HexColor("#95B3D7"))
    poly([(190, 2.2), (210, 9), (210, 27)], BLUE, 0.85)
    poly([(196, 2.2), (210, 2.2), (210, 9)], BLUE)
    c.setFillAlpha(1)

    # header wordmark
    c.setFillColor(colors.HexColor("#111111"))
    c.setFont("Carlito-Bold", 26)
    c.drawString(MARGIN_L, PAGE_H - 21 * mm, company["brand"])

    # footer band and company lines
    c.setFillColor(BLUE)
    c.rect(13 * mm, 24.5 * mm, 184 * mm, 9.5 * mm, stroke=0, fill=1)
    c.setFillColor(colors.HexColor("#111111"))
    c.setFont("Carlito", 9.5)
    c.drawCentredString(PAGE_W / 2, 20.5 * mm, company["legal_name"])
    c.setFont("LiberationSans", 7.5)
    c.drawCentredString(PAGE_W / 2, 17.2 * mm, company["registered_office"])
    c.drawCentredString(PAGE_W / 2, 14.2 * mm, company["footer_contact"])

    if is_draft:
        c.setFillColor(colors.Color(0.78, 0.12, 0.12, alpha=0.08))
        c.setFont("Carlito-Bold", 120)
        c.translate(PAGE_W / 2, PAGE_H / 2)
        c.rotate(35)
        c.drawCentredString(0, -40, "DRAFT")

    c.restoreState()


def _title_block(ctx: dict) -> list:
    badge = (
        '<font name="Carlito-Bold" size="8" color="#C00000">[ DRAFT ]</font>&nbsp;&nbsp;'
        if ctx["is_draft"] else ""
    )
    title = Table(
        [[_p("PURCHASE ORDER", "title"), Paragraph(badge + _esc(ctx["po_number"]), S["po_no"])]],
        colWidths=[CONTENT_W * 0.6, CONTENT_W * 0.4],
    )
    title.setStyle(TableStyle([
        ("LINEBELOW", (0, 0), (-1, 0), 1, BLUE),
        ("VALIGN", (0, 0), (-1, -1), "BOTTOM"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 0), (-1, -1), 1 * mm), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5 * mm),
    ]))
    return [
        HRFlowable(width="82%", thickness=1.5, color=BLUE, hAlign="LEFT", spaceBefore=0, spaceAfter=3 * mm),
        title,
        Spacer(1, 5 * mm),
    ]


def _meta_table(ctx: dict) -> Table:
    rows = []
    for k1, v1, k2, v2 in ctx["meta_rows"]:
        rows.append([
            _p(k1.upper(), "k"), _p((v1 or "—") if k1 else "", "cell"),
            _p(k2.upper(), "k"), _p((v2 or "—") if k2 else "", "cell"),
        ])
    t = Table(rows, colWidths=[CONTENT_W * w for w in (0.17, 0.33, 0.17, 0.33)])
    t.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.75, GRID),
        ("BACKGROUND", (0, 0), (0, -1), LABEL_BG), ("BACKGROUND", (2, 0), (2, -1), LABEL_BG),
        ("BACKGROUND", (1, 0), (1, -1), VALUE_BG), ("BACKGROUND", (3, 0), (3, -1), VALUE_BG),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 2.2 * mm), ("RIGHTPADDING", (0, 0), (-1, -1), 2.2 * mm),
        ("TOPPADDING", (0, 0), (-1, -1), 1.6 * mm), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.8 * mm),
    ]))
    return t


def _parties_table(ctx: dict) -> Table:
    v, dt = ctx["vendor"], ctx["company"]["deliver_to"]
    supplier = [_p("SUPPLIER", "label"), _p(v["name"], "party_name")]
    supplier += [_p(l, "party") for l in v["address_lines"]]
    if v["gst"]:
        supplier.append(_p(f"GSTIN: {v['gst']}", "party"))
    if v["cin"]:
        supplier.append(_p(f"CIN: {v['cin']}", "party"))
    if v["contact"]:
        supplier.append(_p(v["contact"], "party"))
    deliver = [_p("DELIVER TO / BILL TO", "label"), _p(dt["name"], "party_name")]
    deliver += [_p(l, "party") for l in dt["lines"]]
    t = Table([[supplier, deliver]], colWidths=[CONTENT_W / 2] * 2)
    t.setStyle(TableStyle([
        ("BOX", (0, 0), (0, 0), 0.75, GRID), ("BOX", (1, 0), (1, 0), 0.75, GRID),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 2.5 * mm), ("RIGHTPADDING", (0, 0), (-1, -1), 2.5 * mm),
        ("TOPPADDING", (0, 0), (-1, -1), 2 * mm), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5 * mm),
    ]))
    return t


def _items_table(ctx: dict) -> Table:
    disc = ctx["show_discount"]
    head = ["#", "DESCRIPTION", "QTY", "RATE"] + (["DISC."] if disc else []) + ["TAXABLE (INR)", "GST", "AMOUNT INCL. GST"]
    fracs = [0.05, None, 0.05, 0.10] + ([0.06] if disc else []) + [0.12, 0.06, 0.15]
    fracs[1] = 1 - sum(f for f in fracs if f)
    rows = [[
        Paragraph(h, S["th_c"] if i == 0 else S["th"] if i == 1 else S["th_r"]) for i, h in enumerate(head)
    ]]
    for l in ctx["lines"]:
        desc = [_p(l.description, "cell")]
        sub = " · ".join(x for x in (f"Cat. # {l.catalog_number}" if l.catalog_number else "", l.brand) if x)
        if sub:
            desc.append(_p(sub, "sub"))
        nums = [l.qty, l.rate] + ([l.discount] if disc else []) + [l.taxable, l.gst, l.amount]
        rows.append([_p(str(l.n), "cell_c"), desc] + [_p(x, "cell_r") for x in nums])
    t = Table(rows, colWidths=[CONTENT_W * f for f in fracs], repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), BLUE),
        ("GRID", (0, 0), (-1, 0), 0.75, BLUE),
        ("GRID", (0, 1), (-1, -1), 0.75, GRID),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 1.8 * mm), ("RIGHTPADDING", (0, 0), (-1, -1), 1.8 * mm),
        ("TOPPADDING", (0, 0), (-1, -1), 1.5 * mm), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.8 * mm),
    ]))
    return t


def _totals_block(ctx: dict) -> list:
    rows = [[_p("Taxable value", "tot"), _p(ctx["taxable_total"], "tot_r")]]
    rows += [[_p(g["label"], "tot"), _p(g["amount"], "tot_r")] for g in ctx["gst_rows"]]
    rows.append([_p("Total", "grand"), _p(f"₹ {ctx['grand_total']}", "grand_r")])
    w = CONTENT_W * 0.48
    t = Table(rows, colWidths=[w * 0.55, w * 0.45], hAlign="RIGHT")
    t.setStyle(TableStyle([
        ("LINEABOVE", (0, -1), (-1, -1), 1.5, colors.HexColor("#333333")),
        ("LINEBELOW", (0, -1), (-1, -1), 1.5, colors.HexColor("#333333")),
        ("LEFTPADDING", (0, 0), (-1, -1), 0.5 * mm), ("RIGHTPADDING", (0, 0), (-1, -1), 0.5 * mm),
        ("TOPPADDING", (0, 0), (-1, -1), 1.1 * mm), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.3 * mm),
        ("TOPPADDING", (0, -1), (-1, -1), 1.6 * mm), ("BOTTOMPADDING", (0, -1), (-1, -1), 2 * mm),
    ]))
    return [KeepTogether([
        Spacer(1, 4 * mm), t,
        _p(f"Amount in words: {ctx['amount_words']}, inclusive of GST.", "words"),
    ])]


def _payment_block(ctx: dict) -> list:
    ms = ctx["milestones"]
    if not ms:
        return []
    cells = []
    for m in ms:
        cell = []
        if m.get("label"):
            cell.append(_p(m["label"].upper(), "label"))
        if m.get("amount"):
            cell.append(_p(m["amount"], "card_amt"))
        if m.get("terms"):
            cell.append(_p(m["terms"], "card_terms"))
        cells.append(cell)
    t = Table([cells], colWidths=[CONTENT_W / len(cells)] * len(cells))
    style = [
        ("BACKGROUND", (0, 0), (-1, -1), CARD_BG),
        ("BOX", (0, 0), (-1, -1), 0.75, GRID),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 2.5 * mm), ("RIGHTPADDING", (0, 0), (-1, -1), 2.5 * mm),
        ("TOPPADDING", (0, 0), (-1, -1), 1.8 * mm), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.4 * mm),
    ]
    style += [("LINEBEFORE", (i, 0), (i, 0), 2.2, BLUE) for i in range(len(cells))]
    t.setStyle(TableStyle(style))
    return [KeepTogether([_p("PAYMENT TERMS", "section"), t])]


def _signature_block(ctx: dict) -> list:
    def col(head, name, title, extra=None):
        out = [_p(head, "sig_head"), Spacer(1, 10 * mm), _p(name, "sig_name")]
        if title:
            out.append(_p(title, "sig_muted"))
        if extra:
            out.append(_p(extra, "sig_muted"))
        return out

    t = Table(
        [[
            col("Prepared by", ctx["prepared_by"], ctx["prepared_by_title"]),
            col("Authorised signatory", ctx["authorized_signature"], ctx["authorized_signatory_title"],
                ctx["company"]["deliver_to"]["name"]),
        ]],
        colWidths=[CONTENT_W / 2] * 2,
    )
    t.setStyle(TableStyle([
        ("LINEABOVE", (0, 0), (-1, 0), 2, colors.HexColor("#333333")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 1.5 * mm),
        ("TOPPADDING", (0, 0), (-1, -1), 1.5 * mm),
    ]))
    return [KeepTogether([Spacer(1, 7 * mm), t])]


def _annexure() -> list:
    return [
        PageBreak(),
        _p("Annexure — PO terms and conditions", "h2"),
        HRFlowable(width="100%", thickness=1.5, color=BLUE, spaceBefore=1 * mm, spaceAfter=0),
        _p("The terms and conditions in this annexure apply to this purchase order. "
           "Invoices must accompany all supplies or services.", "lead"),
        *[Paragraph(text, S["annex"]) for text in _annexure_paragraphs()],
        _p("Rev 1.0", "rev"),
    ]


def generate_po_pdf(payload: POPayload) -> bytes:
    import io

    _register_fonts()
    ctx = build_context(payload)
    buf = io.BytesIO()
    doc = BaseDocTemplate(
        buf, pagesize=A4,
        leftMargin=MARGIN_L, rightMargin=MARGIN_R, topMargin=MARGIN_T, bottomMargin=MARGIN_B,
        title=f"{ctx['po_number']} — Purchase Order", author=ctx["company"]["deliver_to"]["name"],
    )
    frame = Frame(MARGIN_L, MARGIN_B, CONTENT_W, PAGE_H - MARGIN_T - MARGIN_B, id="body",
                  leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
    doc.addPageTemplates([PageTemplate(
        id="po", frames=[frame],
        onPage=lambda c, d: _draw_page(c, ctx["company"], ctx["is_draft"]),
    )])
    story = [
        *_title_block(ctx),
        _meta_table(ctx),
        Spacer(1, 5 * mm),
        _parties_table(ctx),
        CondPageBreak(30 * mm),
        _p("LINE ITEMS" if len(ctx["lines"]) > 1 else "LINE ITEM", "section"),
        _items_table(ctx),
        *_totals_block(ctx),
        *_payment_block(ctx),
        *_signature_block(ctx),
        *_annexure(),
    ]
    label = ctx["po_number"] + ("  ·  DRAFT" if ctx["is_draft"] else "")
    doc.build(story, canvasmaker=lambda *a, **k: _NumberedCanvas(*a, footer_label=label, **k))
    return buf.getvalue()
