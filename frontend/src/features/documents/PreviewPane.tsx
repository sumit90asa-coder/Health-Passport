import { ChevronLeft, ChevronRight, ExternalLink } from "lucide-react";
import type { DocumentDetail } from "../../types/document";
import { getPreviewUrl, getSharedPreviewUrl } from "../../lib/api";

interface PreviewPaneProps {
  document: DocumentDetail;
  activePage: number;
  highlightQuote: string | null;
  highlightBox?: number[] | null;
  onPageChange: (page: number) => void;
  shareToken?: string;
}

function renderHighlightedText(text: string, quote: string | null) {
  if (!quote || !quote.trim()) return text;
  const lowerText = text.toLowerCase();
  const lowerQuote = quote.trim().toLowerCase();
  const idx = lowerText.indexOf(lowerQuote);
  if (idx === -1) return text;

  const before = text.slice(0, idx);
  const match = text.slice(idx, idx + quote.trim().length);
  const after = text.slice(idx + quote.trim().length);
  return (
    <>
      {before}
      <mark className="rounded bg-amber-200 px-0.5 text-slate-900">{match}</mark>
      {after}
    </>
  );
}

export function PreviewPane({
  document,
  activePage,
  highlightQuote,
  highlightBox = null,
  onPageChange,
  shareToken,
}: PreviewPaneProps) {
  const totalPages = Math.max(document.page_count, document.pages.length, 1);
  const pageData = document.pages.find((p) => p.page_number === activePage);
  const isPdf = document.mime_type === "application/pdf";
  const previewUrl = shareToken
    ? getSharedPreviewUrl(shareToken, document.id, activePage)
    : getPreviewUrl(document.id, activePage);

  return (
    <div className="flex flex-col overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xs">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 px-4 py-3">
        <div className="text-sm font-semibold text-slate-900">
          Source preview · Page {activePage} of {totalPages}
        </div>
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            aria-label="Previous page"
            disabled={activePage <= 1}
            onClick={() => onPageChange(activePage - 1)}
            className="inline-flex h-8 w-8 items-center justify-center rounded-md border border-slate-200 text-slate-700 hover:bg-slate-50 disabled:opacity-40"
          >
            <ChevronLeft className="h-4 w-4" />
          </button>
          <button
            type="button"
            aria-label="Next page"
            disabled={activePage >= totalPages}
            onClick={() => onPageChange(activePage + 1)}
            className="inline-flex h-8 w-8 items-center justify-center rounded-md border border-slate-200 text-slate-700 hover:bg-slate-50 disabled:opacity-40"
          >
            <ChevronRight className="h-4 w-4" />
          </button>
          <a
            href={previewUrl}
            target="_blank"
            rel="noreferrer"
            className="ml-1 inline-flex h-8 items-center gap-1 rounded-md border border-slate-200 px-2.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            Open original
            <ExternalLink className="h-3.5 w-3.5" />
          </a>
        </div>
      </div>

      <div className="bg-slate-100 p-3">
        {isPdf ? (
          <iframe
            key={previewUrl}
            src={previewUrl}
            title={`${document.original_filename} page ${activePage}`}
            className="h-72 w-full rounded-md border border-slate-200 bg-white sm:h-80"
          />
        ) : (
          <div className="relative mx-auto w-fit max-w-full">
            <img
              src={previewUrl}
              alt={document.original_filename}
              className="block max-h-80 rounded-md border border-slate-200 bg-white object-contain"
            />
            {highlightBox && highlightBox.length === 4 && (
              <div
                aria-label="Highlighted source region"
                style={{
                  left: `${highlightBox[0] * 100}%`,
                  top: `${highlightBox[1] * 100}%`,
                  width: `${Math.max((highlightBox[2] - highlightBox[0]) * 100, 1)}%`,
                  height: `${Math.max((highlightBox[3] - highlightBox[1]) * 100, 1)}%`,
                }}
                className="pointer-events-none absolute rounded-xs border-2 border-amber-500 bg-amber-300/25"
              />
            )}
          </div>
        )}
      </div>

      <div className="border-t border-slate-200 p-4">
        <div className="mb-2 flex items-center justify-between text-xs text-slate-500">
          <span className="font-medium uppercase tracking-wide">
            Extracted text (page {activePage})
          </span>
          <span>Method: {pageData?.extraction_method ?? "pending"}</span>
        </div>
        <pre className="max-h-56 overflow-auto whitespace-pre-wrap rounded-lg border border-slate-200 bg-slate-50 p-3 font-mono text-xs leading-relaxed text-slate-800">
          {pageData?.extracted_text
            ? renderHighlightedText(pageData.extracted_text, highlightQuote)
            : "No text was extracted for this page."}
        </pre>
      </div>
    </div>
  );
}
