"use client";
import { useState } from "react";
import { PaymentMilestone, POPayload } from "../lib/types";
import type { GeneratedPo } from "../lib/api";
import FieldWithFlag from "./FieldWithFlag";
import ItemsTable from "./ItemsTable";
import { PoDocumentSkeleton } from "./Skeleton";

interface Props {
  initialPayload: POPayload;
  onGenerated: (result: GeneratedPo) => void;
  onBack: () => void;
}

const META_KEYS = [
  "po_number", "date", "po_type", "ref_number", "quote_date", "delivery_date",
  "place_of_supply", "dispatch_instructions", "payment_terms",
] as const;

// Shown in the form but never flagged: most POs leave these blank.
const OPTIONAL_META_KEYS = ["inco_terms", "po_revision"] as const;

type MetaKey = typeof META_KEYS[number] | typeof OPTIONAL_META_KEYS[number];

const META_LABELS: Record<MetaKey, string> = {
  po_number: "PO Number",
  date: "Date",
  po_type: "PO Type",
  ref_number: "Quotation Ref #",
  quote_date: "Quotation Date",
  delivery_date: "Delivery",
  place_of_supply: "Place of Supply",
  dispatch_instructions: "Dispatch",
  payment_terms: "Payment Terms",
  inco_terms: "Inco Terms (optional)",
  po_revision: "PO Revision (optional)",
};

const inputCls =
  "w-full rounded-lg border border-gray-300 bg-white px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-sky-400";

export default function ReviewForm({ initialPayload, onGenerated, onBack }: Props) {
  const [payload, setPayload] = useState<POPayload>(initialPayload);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function setMeta(key: MetaKey, value: string, wasFound: boolean) {
    setPayload((prev) => ({
      ...prev,
      meta: { ...prev.meta, [key]: { value, was_found: wasFound } },
    }));
  }

  function setVendorField(key: "name" | "gst" | "contact_line" | "cin", value: string) {
    setPayload((prev) => ({
      ...prev,
      vendor: { ...prev.vendor, [key]: { value, was_found: true } },
    }));
  }

  function setAddressLine(idx: number, value: string) {
    setPayload((prev) => {
      const lines = [...prev.vendor.address_lines];
      lines[idx] = { value, was_found: true };
      return { ...prev, vendor: { ...prev.vendor, address_lines: lines } };
    });
  }

  function setMilestone(idx: number, key: keyof PaymentMilestone, value: string) {
    setPayload((prev) => {
      const next = [...prev.payment_milestones];
      next[idx] = { ...next[idx], [key]: value };
      return { ...prev, payment_milestones: next };
    });
  }

  function addMilestone() {
    setPayload((prev) => ({
      ...prev,
      payment_milestones: [...prev.payment_milestones, { label: "", amount: "", terms: "" }],
    }));
  }

  function removeMilestone(idx: number) {
    setPayload((prev) => ({
      ...prev,
      payment_milestones: prev.payment_milestones.filter((_, i) => i !== idx),
    }));
  }

  async function handleGenerate() {
    setLoading(true);
    setError(null);
    try {
      const { generatePo } = await import("../lib/api");
      onGenerated(await generatePo(payload));
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Generation failed. Please try again.");
    } finally {
      setLoading(false);
    }
  }

  const m = payload.meta;
  const v = payload.vendor;

  const flaggedCount = [
    ...META_KEYS.map((k) => !m[k].was_found),
    !v.name.was_found, !v.gst.was_found, !v.contact_line.was_found,
    ...v.address_lines.map((l) => !l.was_found),
    ...payload.items.flatMap((item) => [
      !item.catalog_number.was_found, !item.brand.was_found,
      !item.description.was_found, !item.qty.was_found,
      !item.rate.was_found, !item.gst_percent.was_found,
    ]),
  ].filter(Boolean).length;

  return (
    <div className="min-h-screen bg-gray-50">
      {loading && (
        <div role="status" aria-live="polite"
          className="fixed inset-0 z-50 flex items-center justify-center bg-gray-900/30 backdrop-blur-[2px] px-4">
          <div className="flex w-full max-w-sm flex-col items-center gap-4">
            <PoDocumentSkeleton />
            <p className="rounded-full bg-white px-4 py-1.5 text-sm font-medium text-gray-700 shadow">
              Generating {payload.is_draft ? "draft " : ""}{payload.meta.po_number.value || "PO"}…
            </p>
          </div>
        </div>
      )}
      {/* Sticky top bar */}
      <div className="sticky top-0 z-10 bg-white border-b border-gray-200 shadow-sm">
        <div className="mx-auto max-w-5xl px-4 py-3 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <button
              onClick={onBack}
              disabled={loading}
              className="flex items-center gap-1.5 text-sm text-gray-500 hover:text-gray-800 transition-colors disabled:opacity-40"
            >
              <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 19l-7-7 7-7" />
              </svg>
              Back
            </button>
            <span className="text-gray-300">|</span>
            <h2 className="text-base font-semibold text-gray-800">Review Purchase Order</h2>
          </div>
          <div className="flex items-center gap-3">
            {flaggedCount > 0 && (
              <span className="text-xs bg-yellow-100 text-yellow-700 px-2 py-1 rounded-full">
                {flaggedCount} field{flaggedCount !== 1 ? "s" : ""} need attention
              </span>
            )}
            <button
              onClick={handleGenerate}
              disabled={loading}
              className={[
                "flex items-center rounded-lg px-5 py-2 text-sm font-semibold text-white transition-all",
                loading
                  ? "bg-gray-400 cursor-not-allowed"
                  : "bg-sky-500 hover:bg-sky-600 shadow-sm active:scale-95",
              ].join(" ")}
            >
              {loading ? "Generating…" : payload.is_draft ? "Generate Draft" : "Generate PO"}
            </button>
          </div>
        </div>
      </div>

      <div className="mx-auto max-w-5xl px-4 py-6 flex flex-col gap-5">

        {/* PO Metadata */}
        <section className="rounded-xl bg-white border border-gray-200 p-5 shadow-sm">
          <h3 className="mb-4 text-xs font-semibold uppercase tracking-wider text-gray-400">PO Metadata</h3>
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-3">
            {META_KEYS.map((key) => (
              <FieldWithFlag
                key={key}
                label={META_LABELS[key]}
                value={m[key].value}
                wasFound={m[key].was_found}
                onChange={(val, found) => setMeta(key, val, found)}
                helpText={key === "po_number" ? "Suggested from the counter. Check it against the last PO issued." : undefined}
              />
            ))}
            {OPTIONAL_META_KEYS.map((key) => (
              <FieldWithFlag
                key={key}
                label={META_LABELS[key]}
                value={m[key].value}
                wasFound={true}
                onChange={(val, found) => setMeta(key, val, found)}
              />
            ))}
          </div>
        </section>

        {/* Vendor */}
        <section className="rounded-xl bg-white border border-gray-200 p-5 shadow-sm">
          <h3 className="mb-4 text-xs font-semibold uppercase tracking-wider text-gray-400">Vendor</h3>
          <div className="grid grid-cols-2 gap-4">
            <FieldWithFlag label="Vendor Name" value={v.name.value} wasFound={v.name.was_found} onChange={(val) => setVendorField("name", val)} />
            <FieldWithFlag label="GST Number" value={v.gst.value} wasFound={v.gst.was_found} onChange={(val) => setVendorField("gst", val)} />
            {v.address_lines.map((line, i) => (
              <FieldWithFlag
                key={i}
                label={`Address Line ${i + 1}`}
                value={line.value}
                wasFound={line.was_found}
                onChange={(val) => setAddressLine(i, val)}
              />
            ))}
            <FieldWithFlag
              label="Contact"
              value={v.contact_line.value}
              wasFound={v.contact_line.was_found}
              onChange={(val) => setVendorField("contact_line", val)}
            />
            <FieldWithFlag
              label="CIN (optional)"
              value={v.cin.value}
              wasFound={true}
              onChange={(val) => setVendorField("cin", val)}
            />
          </div>
        </section>

        {/* Items */}
        <section className="rounded-xl bg-white border border-gray-200 p-5 shadow-sm">
          <h3 className="mb-4 text-xs font-semibold uppercase tracking-wider text-gray-400">
            Line Items ({payload.items.length})
          </h3>
          <ItemsTable items={payload.items} onChange={(items) => setPayload((prev) => ({ ...prev, items }))} />
        </section>

        {/* Payment milestones */}
        <section className="rounded-xl bg-white border border-gray-200 p-5 shadow-sm">
          <div className="mb-1 flex items-center justify-between">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-gray-400">Payment Milestones</h3>
            <button onClick={addMilestone} className="text-xs font-medium text-sky-600 hover:text-sky-800">
              + Add milestone
            </button>
          </div>
          <p className="mb-3 text-xs text-gray-400">
            Optional. Leave empty and the PO shows a single &quot;Payment terms&quot; card with the value above.
            For service POs, add e.g. &quot;Advance — 50%&quot; / &quot;₹ 50,000&quot; / &quot;Payable before start&quot;.
          </p>
          {payload.payment_milestones.map((ms, i) => (
            <div key={i} className="mb-2 grid grid-cols-[1fr_1fr_2fr_auto] gap-2">
              <input className={inputCls} placeholder="Label, e.g. Advance — 50%" value={ms.label}
                onChange={(e) => setMilestone(i, "label", e.target.value)} />
              <input className={inputCls} placeholder="Amount, e.g. ₹ 50,000" value={ms.amount}
                onChange={(e) => setMilestone(i, "amount", e.target.value)} />
              <input className={inputCls} placeholder="Terms, e.g. Due within 15 days of invoice" value={ms.terms}
                onChange={(e) => setMilestone(i, "terms", e.target.value)} />
              <button onClick={() => removeMilestone(i)} className="px-2 text-gray-400 hover:text-red-600" aria-label="Remove milestone">
                ✕
              </button>
            </div>
          ))}
        </section>

        {/* Signatories */}
        <section className="rounded-xl bg-white border border-gray-200 p-5 shadow-sm">
          <h3 className="mb-4 text-xs font-semibold uppercase tracking-wider text-gray-400">Signatories</h3>
          <div className="grid grid-cols-2 gap-4">
            <div className="flex flex-col gap-1">
              <label className="text-xs font-medium text-gray-600">Prepared By</label>
              <input className={inputCls} value={payload.prepared_by}
                onChange={(e) => setPayload((prev) => ({ ...prev, prepared_by: e.target.value }))} />
            </div>
            <div className="flex flex-col gap-1">
              <label className="text-xs font-medium text-gray-600">Authorised Signatory</label>
              <input className={inputCls} value={payload.authorized_signature}
                onChange={(e) => setPayload((prev) => ({ ...prev, authorized_signature: e.target.value }))} />
            </div>
            <div className="flex flex-col gap-1">
              <label className="text-xs font-medium text-gray-600">Prepared By — Title (optional)</label>
              <input className={inputCls} value={payload.prepared_by_title}
                onChange={(e) => setPayload((prev) => ({ ...prev, prepared_by_title: e.target.value }))} />
            </div>
            <div className="flex flex-col gap-1">
              <label className="text-xs font-medium text-gray-600">Signatory — Title (optional)</label>
              <input className={inputCls} value={payload.authorized_signatory_title}
                onChange={(e) => setPayload((prev) => ({ ...prev, authorized_signatory_title: e.target.value }))} />
            </div>
          </div>
          <label className="mt-4 flex items-center gap-2 text-sm text-gray-700">
            <input type="checkbox" className="h-4 w-4 accent-sky-500" checked={payload.is_draft}
              onChange={(e) => setPayload((prev) => ({ ...prev, is_draft: e.target.checked }))} />
            Draft — adds a DRAFT badge and watermark, and does not use up the PO number
          </label>
        </section>

        {/* Error */}
        {error && (
          <div className="rounded-lg bg-red-50 border border-red-200 px-4 py-3">
            <p className="text-sm text-red-700">⚠ {error}</p>
          </div>
        )}

        {/* Bottom generate button (convenience duplicate) */}
        <div className="flex justify-end pb-6">
          <button
            onClick={handleGenerate}
            disabled={loading}
            className={[
              "flex items-center rounded-xl px-8 py-3 font-semibold text-white transition-all",
              loading
                ? "bg-gray-400 cursor-not-allowed"
                : "bg-sky-500 hover:bg-sky-600 shadow-sm hover:shadow-md active:scale-95",
            ].join(" ")}
          >
            {loading ? "Generating…" : payload.is_draft ? "Generate Draft" : "Generate PO"}
          </button>
        </div>
      </div>
    </div>
  );
}
