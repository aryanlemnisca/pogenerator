// frontend/lib/api.ts
import { POPayload } from "./types";
import { clearToken, getToken, setToken } from "./auth";

// In production the frontend and API share an origin behind Caddy, so the
// default is relative URLs. `next dev` talks to the local uvicorn on :8000.
const BASE_URL =
  process.env.NEXT_PUBLIC_API_URL ??
  (process.env.NODE_ENV === "development" ? "http://localhost:8000" : "");

/** fetch() with the login token; a 401 signs the user out (the gate then shows the login screen). */
async function authFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  const token = getToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  const res = await fetch(`${BASE_URL}${path}`, { ...init, headers });
  if (res.status === 401) {
    clearToken();
    throw new Error("Your session has expired. Please log in again.");
  }
  return res;
}

export async function login(password: string): Promise<void> {
  const res = await fetch(`${BASE_URL}/api/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ password }),
  });
  if (res.status === 401) throw new Error("Wrong password");
  if (!res.ok) throw new Error("Could not log in. Please try again.");
  setToken((await res.json()).token as string);
}

export async function getNextPoNumber(): Promise<string> {
  const res = await authFetch(`/api/next-po-number`);
  if (!res.ok) throw new Error("Failed to fetch PO number");
  const data = await res.json();
  return data.po_number as string;
}

export async function extractFromPdf(file: File): Promise<POPayload> {
  const form = new FormData();
  form.append("file", file);
  const res = await authFetch(`/api/extract`, {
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
  /** "yes" = archived, "no" = archiving failed, "draft" = drafts are not archived */
  saved: "yes" | "no" | "draft";
}

export interface PoSummary {
  po_number: string;
  slug: string;
  filename: string;
  vendor: string;
  date: string;
  reference: string;
  total: string;
  item_count: number;
  prepared_by: string;
  saved_at: string;
}

export async function listPos(): Promise<PoSummary[]> {
  const res = await authFetch(`/api/pos`, { cache: "no-store" });
  if (!res.ok) throw new Error("Could not load saved POs");
  return (await res.json()).pos as PoSummary[];
}

// Plain links can't send headers, so the token goes in the query string.
export function poPdfUrl(slug: string, download = false): string {
  const q = new URLSearchParams({ token: getToken() ?? "" });
  if (download) q.set("download", "true");
  return `${BASE_URL}/api/pos/${encodeURIComponent(slug)}/pdf?${q}`;
}

export async function getPoPayload(slug: string): Promise<POPayload> {
  const res = await authFetch(`/api/pos/${encodeURIComponent(slug)}/payload`, { cache: "no-store" });
  if (!res.ok) throw new Error("Could not load that PO");
  return res.json() as Promise<POPayload>;
}

export async function generatePo(payload: POPayload): Promise<GeneratedPo> {
  const res = await authFetch(`/api/generate-po`, {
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
    saved: (res.headers.get("X-PO-Saved") ?? "no") as GeneratedPo["saved"],
  };
}
