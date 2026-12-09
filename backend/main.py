# backend/main.py
import io
import logging
import os
import re
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, StreamingResponse

import po_store
from gemini_extract import extract_from_pdf
from po_counter import mark_po_number_used, parse_po_number, peek_next_po_number
from po_pdf import build_context, generate_po_pdf
from schemas import POPayload

log = logging.getLogger("po")

app = FastAPI(title="PO Generator API")

_origins = os.getenv("ALLOWED_ORIGINS", "http://localhost:3000").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition", "X-PO-Number", "X-PO-Saved"],
)


def suggest_next_po_number() -> str:
    """Highest of the local counter, (archived POs + 1) and PO_NUMBER_FLOOR.

    PO_NUMBER_FLOOR covers POs issued before the archive existed (the
    Vercel counter is not persistent, so it would otherwise restart at 30).
    """
    suggestion = peek_next_po_number()
    floor = int(os.environ.get("PO_NUMBER_FLOOR", "0") or 0)
    if floor > (parse_po_number(suggestion) or 0):
        suggestion = f"PO-{floor:03d}"
    try:
        archived = [n for n in map(parse_po_number, po_store.stored_po_slugs()) if n is not None]
    except Exception:  # archive unreachable: fall back to the counter
        log.exception("could not list archived POs")
        archived = []
    if archived and max(archived) + 1 > (parse_po_number(suggestion) or 0):
        return f"PO-{max(archived) + 1:03d}"
    return suggestion


@app.get("/api/next-po-number")
def next_po_number():
    return {"po_number": suggest_next_po_number()}


@app.get("/api/pos")
def list_pos():
    pos = po_store.list_pos()
    pos.sort(key=lambda m: (parse_po_number(m.get("po_number", "")) or 0, m.get("saved_at", "")), reverse=True)
    return {"pos": pos}


def _check_slug(slug: str) -> None:
    if not po_store.valid_slug(slug):
        raise HTTPException(status_code=400, detail="invalid PO id")


@app.get("/api/pos/{slug}/pdf")
def get_po_pdf(slug: str, download: bool = False):
    _check_slug(slug)
    pdf = po_store.get_pdf(slug)
    if pdf is None:
        raise HTTPException(status_code=404, detail="PO not found")
    disposition = "attachment" if download else "inline"
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'{disposition}; filename="{slug}.pdf"'})


@app.get("/api/pos/{slug}/payload")
def get_po_payload(slug: str):
    _check_slug(slug)
    payload = po_store.get_payload(slug)
    if payload is None:
        raise HTTPException(status_code=404, detail="PO not found")
    return payload


@app.post("/api/extract")
async def extract(file: UploadFile = File(...)):
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are accepted")
    pdf_bytes = await file.read()
    try:
        payload = await extract_from_pdf(pdf_bytes)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Extraction failed: {exc}") from exc
    return payload


@app.post("/api/generate-po")
def generate(payload: POPayload):
    errors = []
    if not payload.vendor.name.value:
        errors.append("vendor name is required")
    if not payload.items:
        errors.append("at least one line item is required")
    for i, item in enumerate(payload.items):
        if not item.description.value:
            errors.append(f"item {i+1} description is required")
        if item.qty.value is None:
            errors.append(f"item {i+1} qty is required")
        if item.rate.value is None:
            errors.append(f"item {i+1} rate is required")
    if errors:
        raise HTTPException(status_code=422, detail="; ".join(errors))

    # The number in the form is what goes on the PO (it is pre-filled from
    # the counter and the user may correct it). A final PO advances the
    # counter past it; a draft leaves the counter alone.
    po_number = payload.meta.po_number.value.strip() or suggest_next_po_number()
    payload.meta.po_number.value = po_number

    vendor_slug = re.sub(r"[^a-z0-9]+", "_", payload.vendor.name.value.lower()).strip("_")[:30]
    po_slug = re.sub(r"[^A-Za-z0-9-]+", "_", po_number).strip("_") or "PO"
    filename = f"{po_slug}_{vendor_slug or 'vendor'}{'_DRAFT' if payload.is_draft else ''}.pdf"

    pdf_bytes = generate_po_pdf(payload)
    saved = "draft"
    if not payload.is_draft:
        mark_po_number_used(po_number)
        ctx = build_context(payload)
        summary = {
            "po_number": po_number,
            "slug": po_slug,
            "filename": filename,
            "vendor": payload.vendor.name.value.strip(),
            "date": payload.meta.date.value.strip(),
            "reference": payload.meta.ref_number.value.strip(),
            "total": ctx["grand_total"],
            "item_count": len(payload.items),
            "prepared_by": payload.prepared_by,
        }
        try:
            po_store.save_po(po_slug, pdf_bytes, summary, payload.model_dump())
            saved = "yes"
        except Exception:  # still hand the user their PDF; the UI warns them
            log.exception("failed to archive %s", po_number)
            saved = "no"

    return StreamingResponse(
        io.BytesIO(pdf_bytes),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-PO-Number": po_slug,
            "X-PO-Saved": saved,
        },
    )
