"use client";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { listPos, poPdfUrl, PoSummary } from "../../lib/api";
import { PosTableSkeleton } from "../../components/Skeleton";

function formatSavedAt(iso: string) {
  const d = new Date(iso);
  return Number.isNaN(d.getTime())
    ? iso
    : d.toLocaleString("en-IN", { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
}

export default function AllPos() {
  const [pos, setPos] = useState<PoSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState("");

  useEffect(() => {
    listPos().then(setPos).catch((e: unknown) => setError(e instanceof Error ? e.message : "Failed to load"));
  }, []);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!pos || !q) return pos ?? [];
    return pos.filter((p) =>
      [p.po_number, p.vendor, p.reference, p.prepared_by, p.date].some((f) => f?.toLowerCase().includes(q)),
    );
  }, [pos, query]);

  return (
    <div className="mx-auto w-full max-w-6xl px-4 py-8">
      <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-gray-900">All purchase orders</h1>
          <p className="text-sm text-gray-500">Every final PO generated here. Drafts are not saved.</p>
        </div>
        <div className="flex items-center gap-3">
          <input
            className="w-64 rounded-lg border border-gray-300 bg-white px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-sky-400"
            placeholder="Search PO #, vendor, reference…"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          <Link href="/" className="rounded-lg bg-sky-500 px-4 py-1.5 text-sm font-semibold text-white hover:bg-sky-600">
            New PO
          </Link>
        </div>
      </div>

      {error && <p className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">⚠ {error}</p>}
      {!error && pos === null && <PosTableSkeleton />}
      {pos && filtered.length === 0 && (
        <p className="rounded-xl border border-gray-200 bg-white px-4 py-10 text-center text-sm text-gray-500">
          {pos.length === 0 ? "No POs saved yet. Generate a final PO and it will appear here." : "No POs match your search."}
        </p>
      )}

      {filtered.length > 0 && (
        <div className="overflow-x-auto rounded-xl border border-gray-200 bg-white shadow-sm">
          <table className="min-w-full text-sm">
            <thead className="bg-gray-50 text-left text-xs uppercase tracking-wider text-gray-500">
              <tr>
                <th className="px-4 py-2.5">PO #</th>
                <th className="px-4 py-2.5">Vendor</th>
                <th className="px-4 py-2.5">PO date</th>
                <th className="px-4 py-2.5 text-right">Total (₹)</th>
                <th className="px-4 py-2.5 text-right">Items</th>
                <th className="px-4 py-2.5">Prepared by</th>
                <th className="px-4 py-2.5">Saved</th>
                <th className="px-4 py-2.5"></th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {filtered.map((p) => (
                <tr key={p.slug} className="hover:bg-gray-50">
                  <td className="px-4 py-2.5 font-semibold text-sky-700">
                    <a href={poPdfUrl(p.slug)} target="_blank" rel="noreferrer" className="hover:underline">{p.po_number}</a>
                  </td>
                  <td className="px-4 py-2.5 text-gray-800">{p.vendor}</td>
                  <td className="px-4 py-2.5 whitespace-nowrap text-gray-600">{p.date}</td>
                  <td className="px-4 py-2.5 text-right font-mono">{p.total}</td>
                  <td className="px-4 py-2.5 text-right text-gray-600">{p.item_count}</td>
                  <td className="px-4 py-2.5 text-gray-600">{p.prepared_by}</td>
                  <td className="px-4 py-2.5 whitespace-nowrap text-gray-500">{formatSavedAt(p.saved_at)}</td>
                  <td className="px-4 py-2.5 whitespace-nowrap text-right">
                    <a href={poPdfUrl(p.slug)} target="_blank" rel="noreferrer" className="mr-3 text-sky-600 hover:text-sky-800">View</a>
                    <a href={poPdfUrl(p.slug, true)} className="mr-3 text-sky-600 hover:text-sky-800">Download</a>
                    <Link href={`/?from=${encodeURIComponent(p.slug)}`} className="text-gray-500 hover:text-gray-800" title="Open in the form to edit and re-issue">
                      Edit / re-issue
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
