// Skeleton tiles used wherever the app waits on the API (the upload step keeps
// its own spreadsheet animation).

export function Tile({ className = "" }: { className?: string }) {
  return <div aria-hidden className={`skeleton ${className}`} />;
}

const ROW_WIDTHS = ["w-16", "w-40", "w-20", "w-16", "w-8", "w-24", "w-28", "w-32"];

export function PosTableSkeleton({ rows = 6 }: { rows?: number }) {
  return (
    <div role="status" aria-label="Loading saved POs" className="overflow-hidden rounded-xl border border-gray-200 bg-white shadow-sm">
      <div className="flex gap-6 bg-gray-50 px-4 py-3">
        {ROW_WIDTHS.map((w, i) => <Tile key={i} className={`h-3 ${w}`} />)}
      </div>
      <div className="divide-y divide-gray-100">
        {Array.from({ length: rows }).map((_, r) => (
          <div key={r} className="flex items-center gap-6 px-4 py-3.5">
            {ROW_WIDTHS.map((w, i) => <Tile key={i} className={`h-4 ${w}`} />)}
          </div>
        ))}
      </div>
    </div>
  );
}

function SectionSkeleton({ fields, cols }: { fields: number; cols: string }) {
  return (
    <section className="rounded-xl border border-gray-200 bg-white p-5 shadow-sm">
      <Tile className="mb-4 h-3 w-28" />
      <div className={`grid gap-4 ${cols}`}>
        {Array.from({ length: fields }).map((_, i) => (
          <div key={i} className="flex flex-col gap-1.5">
            <Tile className="h-3 w-20" />
            <Tile className="h-8 w-full" />
          </div>
        ))}
      </div>
    </section>
  );
}

export function ReviewFormSkeleton() {
  return (
    <div role="status" aria-label="Loading PO" className="min-h-screen bg-gray-50">
      <div className="border-b border-gray-200 bg-white shadow-sm">
        <div className="mx-auto flex max-w-5xl items-center justify-between px-4 py-3">
          <Tile className="h-5 w-48" />
          <Tile className="h-9 w-32 rounded-lg" />
        </div>
      </div>
      <div className="mx-auto flex max-w-5xl flex-col gap-5 px-4 py-6">
        <SectionSkeleton fields={9} cols="grid-cols-2 sm:grid-cols-3" />
        <SectionSkeleton fields={6} cols="grid-cols-2" />
        <section className="rounded-xl border border-gray-200 bg-white p-5 shadow-sm">
          <Tile className="mb-4 h-3 w-28" />
          {Array.from({ length: 4 }).map((_, i) => <Tile key={i} className="mb-2 h-9 w-full" />)}
        </section>
      </div>
    </div>
  );
}

/** An A4-shaped tile sketching the PO layout, shown while the PDF is generated. */
export function PoDocumentSkeleton() {
  return (
    <div className="aspect-[210/297] w-full overflow-hidden rounded-lg bg-white p-[7%] shadow-xl">
      <div className="flex items-start justify-between">
        <Tile className="h-6 w-2/5" />
        <Tile className="h-10 w-1/5 rounded-none rounded-bl-3xl" />
      </div>
      <div className="mt-5 flex items-center justify-between border-b border-gray-100 pb-2">
        <Tile className="h-4 w-1/3" />
        <Tile className="h-4 w-1/6" />
      </div>
      <div className="mt-4 grid grid-cols-4 gap-1.5">
        {Array.from({ length: 12 }).map((_, i) => <Tile key={i} className={`h-4 ${i % 2 ? "" : "opacity-70"}`} />)}
      </div>
      <div className="mt-4 grid grid-cols-2 gap-3">
        {[0, 1].map((c) => (
          <div key={c} className="flex flex-col gap-1.5 rounded border border-gray-100 p-2">
            <Tile className="h-2.5 w-1/3" />
            <Tile className="h-4 w-3/4" />
            {Array.from({ length: 4 }).map((_, i) => <Tile key={i} className="h-2.5 w-full" />)}
          </div>
        ))}
      </div>
      <Tile className="mt-4 h-5 w-full rounded-sm" />
      {Array.from({ length: 3 }).map((_, i) => <Tile key={i} className="mt-1.5 h-6 w-full rounded-sm opacity-80" />)}
      <div className="mt-3 ml-auto flex w-2/5 flex-col gap-1.5">
        <Tile className="h-3 w-full" />
        <Tile className="h-3 w-full" />
        <Tile className="h-5 w-full" />
      </div>
      <div className="mt-5 grid grid-cols-2 gap-6 border-t-2 border-gray-200 pt-2">
        <Tile className="h-3 w-2/3" />
        <Tile className="h-3 w-2/3" />
      </div>
    </div>
  );
}
