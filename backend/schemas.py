from pydantic import BaseModel, Field


class FlaggableStr(BaseModel):
    value: str = ""
    was_found: bool = False


class FlaggableFloat(BaseModel):
    value: float | None = None
    was_found: bool = False


class FlaggableInt(BaseModel):
    value: int | None = None
    was_found: bool = False


class LineItem(BaseModel):
    catalog_number: FlaggableStr
    brand: FlaggableStr
    description: FlaggableStr
    qty: FlaggableFloat
    rate: FlaggableFloat
    discount_percent: FlaggableFloat
    gst_percent: FlaggableFloat


class VendorBlock(BaseModel):
    name: FlaggableStr
    address_lines: list[FlaggableStr]
    gst: FlaggableStr
    contact_line: FlaggableStr
    cin: FlaggableStr = FlaggableStr()


class POMeta(BaseModel):
    po_number: FlaggableStr
    date: FlaggableStr
    payment_terms: FlaggableStr
    delivery_date: FlaggableStr
    ref_number: FlaggableStr
    place_of_supply: FlaggableStr
    quote_date: FlaggableStr = FlaggableStr()
    po_revision: FlaggableStr = FlaggableStr()
    po_type: FlaggableStr = FlaggableStr()
    inco_terms: FlaggableStr = FlaggableStr()
    dispatch_instructions: FlaggableStr = FlaggableStr()


class PaymentMilestone(BaseModel):
    """One card in the PAYMENT TERMS block, e.g. 'Advance — 50%' / '₹50,000' / 'Payable before start'."""
    label: str = ""
    amount: str = ""
    terms: str = ""


class POPayload(BaseModel):
    meta: POMeta
    vendor: VendorBlock
    items: list[LineItem]
    payment_milestones: list[PaymentMilestone] = Field(default_factory=list)
    prepared_by: str = "Leelakrishna"
    prepared_by_title: str = ""
    authorized_signature: str = "Shilpa Nargund"
    authorized_signatory_title: str = ""
    is_draft: bool = False
