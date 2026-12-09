"""
Next-PO-number suggestion.

The counter is only a suggestion for the review form: the PO number the user
submits is what goes on the PO, and issuing a final PO advances the counter
past it. Storage, in order of preference:

1. GCS (set GCS_BUCKET) — persistent, works on serverless hosts.
2. backend/data/po_counter.txt — persistent on a VM / Docker volume.
3. /tmp/po_counter.txt — used when the app directory is read-only (e.g.
   Vercel). Not persistent across cold starts, so the suggestion can lag;
   the user corrects it in the form.
"""
import fcntl
import logging
import os
import re
import tempfile
from pathlib import Path

_DEFAULT_START = 30
_GCS_BUCKET = os.environ.get("GCS_BUCKET")
_GCS_OBJECT = "po_counter.txt"
_PRIMARY_FILE = Path(__file__).parent / "data" / "po_counter.txt"
_FALLBACK_FILE = Path(tempfile.gettempdir()) / "po_counter.txt"


def _fmt(n: int) -> str:
    return f"PO-{n:03d}"


def parse_po_number(po_number: str) -> int | None:
    """'PO-089' -> 89; None if there is no number in it."""
    m = re.search(r"(\d+)\s*$", po_number or "")
    return int(m.group(1)) if m else None


def _counter_file() -> Path:
    """The local counter file, falling back to /tmp on a read-only filesystem."""
    for path in (_PRIMARY_FILE, _FALLBACK_FILE):
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            if not path.exists():
                seed = _PRIMARY_FILE.read_text().strip() if _PRIMARY_FILE.exists() else str(_DEFAULT_START)
                path.write_text(seed)
            with open(path, "r+"):
                pass
            return path
        except OSError:
            continue
    raise OSError("no writable location for po_counter.txt")


def _gcs_blob():
    from google.cloud import storage  # type: ignore

    return storage.Client().bucket(_GCS_BUCKET).blob(_GCS_OBJECT)


def peek_next_po_number() -> str:
    if _GCS_BUCKET:
        blob = _gcs_blob()
        return _fmt(int(blob.download_as_text().strip()) if blob.exists() else _DEFAULT_START)
    return _fmt(int(_counter_file().read_text().strip() or _DEFAULT_START))


def mark_po_number_used(po_number: str) -> None:
    """Advance the counter so the next suggestion is after `po_number`."""
    n = parse_po_number(po_number)
    if n is None:
        return
    if _GCS_BUCKET:
        blob = _gcs_blob()
        current = int(blob.download_as_text().strip()) if blob.exists() else _DEFAULT_START
        if n + 1 > current:
            blob.upload_from_string(str(n + 1))
        return
    with open(_counter_file(), "r+") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        current = int(f.read().strip() or _DEFAULT_START)
        if n + 1 > current:
            f.seek(0)
            f.write(str(n + 1))
            f.truncate()


def _archived_slugs() -> list[str]:
    import po_store  # local import: po_store is optional for counter-only use

    return po_store.stored_po_slugs()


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
        archived = [n for n in map(parse_po_number, _archived_slugs()) if n is not None]
    except Exception:  # archive unreachable: fall back to the counter
        logging.getLogger("po").exception("could not list archived POs")
        archived = []
    if archived and max(archived) + 1 > (parse_po_number(suggestion) or 0):
        return f"PO-{max(archived) + 1:03d}"
    return suggestion
