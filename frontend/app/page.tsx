"use client";
import { useEffect, useState, useSyncExternalStore } from "react";
import Link from "next/link";
import { POPayload } from "../lib/types";
import UploadStep from "../components/UploadStep";
import ReviewForm from "../components/ReviewForm";
import { ReviewFormSkeleton } from "../components/Skeleton";
import { getPoPayload, type GeneratedPo } from "../lib/api";

type Stage = "upload" | "review" | "done";

export default function Home() {
  const [stage, setStage] = useState<Stage>("upload");
  const [payload, setPayload] = useState<POPayload | null>(null);
  const [downloadUrl, setDownloadUrl] = useState<string | null>(null);
  const [filename, setFilename] = useState<string>("");
  const [poNumber, setPoNumber] = useState<string>("");
  const [saved, setSaved] = useState<GeneratedPo["saved"]>("yes");
  const [loadError, setLoadError] = useState<string | null>(null);
  // "Edit / re-issue" from the All POs page links here with ?from=<PO slug>
  const fromSlug = useSyncExternalStore(
    () => () => {},
    () => new URLSearchParams(window.location.search).get("from"),
    () => null,
  );
  const loadingSaved = Boolean(fromSlug) && payload === null && loadError === null;

  useEffect(() => {
    if (!fromSlug) return;
    getPoPayload(fromSlug)
      .then((p) => { setPayload(p); setStage("review"); })
      .catch((e: unknown) => setLoadError(e instanceof Error ? e.message : "Could not load that PO"));
  }, [fromSlug]);

  function handleExtracted(p: POPayload) {
    setPayload(p);
    setStage("review");
  }

  function handleGenerated({ blob, filename: fname, poNumber: num, saved: wasSaved }: GeneratedPo) {
    setSaved(wasSaved);
    if (downloadUrl) URL.revokeObjectURL(downloadUrl);
    const url = URL.createObjectURL(blob);
    setDownloadUrl(url);
    setFilename(fname);
    setPoNumber(num);
    const a = document.createElement("a");
    a.href = url;
    a.download = fname;
    a.click();
    setStage("done");
  }

  return (
    <main className="min-h-screen bg-gray-50">
      {loadError && stage === "upload" && (
        <p className="mx-auto mt-4 max-w-xl rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">⚠ {loadError}</p>
      )}
      {stage === "upload" && loadingSaved && <ReviewFormSkeleton />}
      {stage === "upload" && !loadingSaved && <UploadStep onExtracted={handleExtracted} />}
      {stage === "review" && payload && (
        <ReviewForm
          initialPayload={payload}
          onGenerated={handleGenerated}
          onBack={() => setStage("upload")}
        />
      )}
      {stage === "done" && (
        <div className="min-h-screen flex flex-col lg:flex-row items-center lg:items-start justify-center gap-6 bg-gray-50 px-4 py-8">
          <div className="rounded-2xl bg-white border border-gray-200 shadow-sm p-10 flex flex-col items-center gap-5 max-w-sm w-full lg:sticky lg:top-8">
            <div className="h-14 w-14 rounded-full bg-green-100 flex items-center justify-center">
              <svg className="h-7 w-7 text-green-600" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
              </svg>
            </div>
            <div className="text-center">
              <h2 className="text-lg font-semibold text-gray-900">{poNumber} generated</h2>
              <p className="mt-1 text-sm text-gray-500">{filename} downloaded automatically.</p>
              {saved === "yes" && (
                <p className="mt-2 text-sm text-green-700">
                  Saved to <Link href="/pos" className="underline">All POs</Link>.
                </p>
              )}
              {saved === "no" && (
                <p className="mt-2 text-sm text-red-700">
                  ⚠ Could not save it to All POs. Keep the downloaded file, or generate it again.
                </p>
              )}
              {saved === "draft" && <p className="mt-2 text-sm text-gray-500">Drafts are not saved to All POs.</p>}
            </div>
            <a
              href={downloadUrl ?? "#"}
              download={filename}
              className="w-full text-center rounded-lg border border-sky-300 px-4 py-2 text-sm text-sky-600 hover:bg-sky-50 transition-colors"
            >
              Download again
            </a>
            <button
              onClick={() => {
                if (downloadUrl) URL.revokeObjectURL(downloadUrl);
                window.history.replaceState(null, "", "/"); // drop ?from= so we start fresh
                setStage("upload"); setPayload(null); setDownloadUrl(null);
              }}
              className="w-full rounded-lg bg-sky-500 hover:bg-sky-600 px-4 py-2 text-sm font-semibold text-white transition-colors"
            >
              Generate another PO
            </button>
          </div>
          {downloadUrl && (
            <iframe
              src={downloadUrl}
              title={`${poNumber} preview`}
              className="w-full max-w-3xl h-[85vh] rounded-xl border border-gray-200 bg-white shadow-sm"
            />
          )}
        </div>
      )}
    </main>
  );
}
