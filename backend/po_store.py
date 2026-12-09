"""
Archive of issued POs so anyone on the team can browse and re-download them.

Each PO is stored under `pos/<PO-number>/` as `po.pdf` (the issued document)
and `meta.json` (a summary for the list view plus the full form payload, so a
PO can be reopened and re-issued). Re-issuing the same PO number overwrites it.

Backend: a private Vercel Blob store when BLOB_READ_WRITE_TOKEN (or
BLOB_STORE_ID on Vercel) is set, otherwise a local folder (data/pos) for
Docker/VM installs and local development.
"""
from __future__ import annotations

import json
import os
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

LOCAL_DIR = Path(__file__).parent / "data" / "pos"
PREFIX = "pos/"
_SLUG_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def valid_slug(slug: str) -> bool:
    return bool(_SLUG_RE.match(slug))


def _use_blob() -> bool:
    return bool(os.environ.get("BLOB_READ_WRITE_TOKEN") or os.environ.get("BLOB_STORE_ID"))


# ------------------------------------------------------------ primitives ---

def _put(path: str, data: bytes, content_type: str) -> None:
    if _use_blob():
        from vercel.blob.sync import put_blob

        put_blob(path, data, access="private", content_type=content_type,
                 add_random_suffix=False, allow_overwrite=True)
        return
    target = LOCAL_DIR.parent / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)


def _get(path: str) -> bytes | None:
    if _use_blob():
        from vercel.blob import BlobNotFoundError
        from vercel.blob.sync import get_blob

        try:
            return get_blob(path, access="private").body
        except BlobNotFoundError:
            return None
    target = LOCAL_DIR.parent / path
    return target.read_bytes() if target.exists() else None


def _list_meta_paths() -> list[str]:
    if _use_blob():
        from vercel.blob.sync import query_blobs

        return [b.pathname for b in query_blobs(prefix=PREFIX) if b.pathname.endswith("/meta.json")]
    if not LOCAL_DIR.exists():
        return []
    return [f"{PREFIX}{p.parent.name}/meta.json" for p in LOCAL_DIR.glob("*/meta.json")]


# ------------------------------------------------------------------- api ---

def save_po(slug: str, pdf: bytes, summary: dict, payload: dict) -> None:
    meta = {**summary, "saved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "payload": payload}
    _put(f"{PREFIX}{slug}/po.pdf", pdf, "application/pdf")
    # meta last: a PO only shows up in the list once its PDF is stored
    _put(f"{PREFIX}{slug}/meta.json", json.dumps(meta).encode(), "application/json")


def stored_po_slugs() -> list[str]:
    return [p[len(PREFIX):].split("/", 1)[0] for p in _list_meta_paths()]


def list_pos() -> list[dict]:
    paths = _list_meta_paths()
    with ThreadPoolExecutor(max_workers=16) as pool:
        raws = list(pool.map(_get, paths))
    out = []
    for raw in raws:
        if not raw:
            continue
        meta = json.loads(raw)
        meta.pop("payload", None)
        out.append(meta)
    return out


def get_pdf(slug: str) -> bytes | None:
    return _get(f"{PREFIX}{slug}/po.pdf")


def get_payload(slug: str) -> dict | None:
    raw = _get(f"{PREFIX}{slug}/meta.json")
    return json.loads(raw).get("payload") if raw else None
