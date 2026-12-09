// frontend/lib/api.ts
import { POPayload } from "./types";

// In production the frontend and API share an origin behind Caddy, so the
// default is relative URLs. `next dev` talks to the local uvicorn on :8000.
const BASE_URL =
  process.env.NEXT_PUBLIC_API_URL ??
  (process.env.NODE_ENV === "development" ? "http://localhost:8000" : "");

export async function getNextPoNumber(): Promise<string> {
  const res = await fetch(`${BASE_URL}/api/next-po-number`);
  if (!res.ok) throw new Error("Failed to fetch PO number");
  const data = await res.json();
  return data.po_number as string;
}

export async function extractFromPdf(file: File): Promise<POPayload> {
  const form = new FormData();
  form.append("file", file);
  const res = await fetch(`${BASE_URL}/api/extract`, {
    method: "POST",
    body: form,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Unknown error" }));
    throw new Error(err.detail ?? "Extraction failed");
  }
  return res.json() as Promise<POPayload>;
}

export interface GeneratedPo {
  blob: Blob;
  filename: string;
  poNumber: string;
}

export async function generatePo(payload: POPayload): Promise<GeneratedPo> {
  const res = await fetch(`${BASE_URL}/api/generate-po`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Unknown error" }));
    throw new Error(err.detail ?? "Generation failed");
  }
  // The server assigns the final PO number (another user may have taken the
  // one shown in the form), so take the filename from its response.
  const disposition = res.headers.get("Content-Disposition") ?? "";
  const match = disposition.match(/filename="?([^";]+)"?/);
  const poNumber = res.headers.get("X-PO-Number") ?? payload.meta.po_number.value;
  return {
    blob: await res.blob(),
    filename: match?.[1] ?? `${poNumber}.pdf`,
    poNumber,
  };
}
