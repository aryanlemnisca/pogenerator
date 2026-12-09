"""
Render a Purchase Order PDF in the BioAI "Service PO" template style.

HTML (Jinja2) + CSS → PDF via WeasyPrint. Unlike the old openpyxl/xlsx path,
the layout is computed by a real typesetter, so long descriptions, many line
items and the annexure always wrap and paginate the same way regardless of
which app the recipient opens the file in.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from schemas import POPayload

TEMPLATE_DIR = Path(__file__).parent / "po_template"
COMPANY_PATH = TEMPLATE_DIR / "company.json"

_env = Environment(
    loader=FileSystemLoader(TEMPLATE_DIR),
    autoescape=select_autoescape(["html"]),
    trim_blocks=True,
    lstrip_blocks=True,
)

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

    milestones = [m for m in payload.payment_milestones if m.label or m.amount or m.terms]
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


def render_html(payload: POPayload) -> str:
    return _env.get_template("po.html").render(**build_context(payload))


def generate_po_pdf(payload: POPayload) -> bytes:
    from weasyprint import HTML  # imported lazily: needs system pango libs

    html = render_html(payload)
    return HTML(string=html, base_url=str(TEMPLATE_DIR)).write_pdf()
