"""Tests for the PDF PO generator. Run from backend/: pytest tests/ -v"""
from decimal import Decimal

import pytest

from po_pdf import amount_in_words, build_context, clean_contact, format_inr, generate_po_pdf
from schemas import FlaggableFloat, FlaggableStr, LineItem, PaymentMilestone, POMeta, POPayload, VendorBlock


def fs(v, found=True):
    return FlaggableStr(value=v, was_found=found)


def ff(v, found=True):
    return FlaggableFloat(value=v, was_found=found)


def item(desc="PETRI DISH 90MM", qty=2, rate=5592, disc=18, gst=18, cat="T460091", brand="Tarsons"):
    return LineItem(
        catalog_number=fs(cat), brand=fs(brand), description=fs(desc),
        qty=ff(qty), rate=ff(rate), discount_percent=ff(disc), gst_percent=ff(gst),
    )


def payload(items=None, **kw):
    return POPayload(
        meta=POMeta(
            po_number=fs("PO-089"), date=fs("21 Nov 2026"), payment_terms=fs("30 days"),
            delivery_date=fs("10 Dec 2026"), ref_number=fs("2617888"), quote_date=fs("18 Nov 2026"),
            place_of_supply=fs("Karnataka"), po_type=fs("Goods"),
        ),
        vendor=VendorBlock(
            name=fs("VASA SCIENTIFIC CO."),
            address_lines=[fs("95/1, 11TH CROSS, MALLESWARAM"), fs("")],
            gst=fs("29AAMPP7088B1Z8"),
            contact_line=fs("Telephone: 080-23566386; M: null; enquiry@vasascientific.in"),
        ),
        items=items if items is not None else [item()],
        **kw,
    )


def test_format_inr_indian_grouping():
    assert format_inr(Decimal("0")) == "0.00"
    assert format_inr(Decimal("999.5")) == "999.50"
    assert format_inr(Decimal("1234.567")) == "1,234.57"
    assert format_inr(Decimal("123456.78")) == "1,23,456.78"
    assert format_inr(Decimal("12345678")) == "1,23,45,678.00"


def test_amount_in_words():
    assert amount_in_words(Decimal("3172.84")) == (
        "Indian Rupees Three Thousand One Hundred Seventy Two and Eighty Four Paise only"
    )
    assert amount_in_words(Decimal("1250000")) == "Indian Rupees Twelve Lakh Fifty Thousand only"
    assert amount_in_words(Decimal("10000000")) == "Indian Rupees One Crore only"


def test_contact_drops_null_parts():
    assert clean_contact("Telephone: 080-1; M: null; a@b.in") == "Telephone: 080-1 · a@b.in"
    assert clean_contact("M: None;") == ""


def test_totals_and_gst_breakdown():
    ctx = build_context(payload([item(qty=1, rate=3555, disc=15, gst=5), item(qty=2, rate=5592, disc=18, gst=18)]))
    # 3555*0.85 = 3021.75 ; 2*5592*0.82 = 9170.88
    assert ctx["taxable_total"] == "12,192.63"
    assert [g["label"] for g in ctx["gst_rows"]] == ["GST @ 5%", "GST @ 18%"]
    assert ctx["gst_rows"][0]["amount"] == "151.09"
    assert ctx["gst_rows"][1]["amount"] == "1,650.76"
    assert ctx["grand_total"] == "13,994.48"
    assert ctx["show_discount"] is True


def pdf_text(p: POPayload) -> str:
    fitz = pytest.importorskip("fitz")  # pymupdf, test-only
    with fitz.open(stream=generate_po_pdf(p), filetype="pdf") as doc:
        return "\n".join(page.get_text() for page in doc)


def test_discount_column_hidden_when_no_discounts():
    ctx = build_context(payload([item(disc=0)]))
    assert ctx["show_discount"] is False
    assert "DISC." not in pdf_text(payload([item(disc=0)]))


def test_reference_and_default_payment_card():
    ctx = build_context(payload())
    assert ("PO type", "Goods", "Reference", "Quotation 2617888 dated 18 Nov 2026") in ctx["meta_rows"]
    assert ctx["milestones"] == [{"label": "Payment terms", "amount": "30 days", "terms": ""}]


def test_explicit_milestones_override_payment_terms():
    p = payload(payment_milestones=[
        PaymentMilestone(label="Advance — 50%", amount="₹ 50,000", terms="Before start"),
        PaymentMilestone(),  # blank rows from the form are ignored
    ])
    ctx = build_context(p)
    assert len(ctx["milestones"]) == 1 and ctx["milestones"][0]["label"] == "Advance — 50%"


def test_pdf_content_and_escaping():
    text = pdf_text(payload([item(desc="Tips <1000 µL> & racks")]))
    assert "Tips <1000 µL> & racks" in text
    assert "M: null" not in text
    for s in ("PURCHASE ORDER", "DELIVER TO / BILL TO", "Authorised signatory", "23) Jurisdiction:",
              "PO-089  ·  Page 1 of"):
        assert s in text


def test_draft_marking():
    assert "DRAFT" in pdf_text(payload(is_draft=True))
    assert "DRAFT" not in pdf_text(payload())


@pytest.mark.parametrize("n_items", [1, 7, 30])
def test_pdf_renders(n_items):
    pdf = generate_po_pdf(payload([item() for _ in range(n_items)]))
    assert pdf.startswith(b"%PDF")


def test_counter_advances_past_submitted_number(tmp_path, monkeypatch):
    import po_counter

    monkeypatch.setattr(po_counter, "_GCS_BUCKET", None)
    monkeypatch.setattr(po_counter, "_PRIMARY_FILE", tmp_path / "ro" / "po_counter.txt")
    monkeypatch.setattr(po_counter, "_FALLBACK_FILE", tmp_path / "po_counter.txt")
    assert po_counter.peek_next_po_number() == "PO-030"
    po_counter.mark_po_number_used("PO-089")
    assert po_counter.peek_next_po_number() == "PO-090"
    po_counter.mark_po_number_used("PO-050")  # an older number never moves it back
    assert po_counter.peek_next_po_number() == "PO-090"
    assert po_counter.parse_po_number("no digits") is None
