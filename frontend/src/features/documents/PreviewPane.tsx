import { useState } from "react";
import { ChevronLeft, ChevronRight, ExternalLink } from "lucide-react";
import type { DocumentDetail } from "../../types/document";
import { getPreviewUrl, getSharedPreviewUrl } from "../../lib/api";
import { useI18n } from "../../i18n/LanguageContext";
import { formatMessage } from "../../i18n/translations";
import {
  StructuredExtractedText,
  renderHighlightedText,
} from "./StructuredExtractedText";

interface PreviewPaneProps {
  document: DocumentDetail;
  activePage: number;
  highlightQuote: string | null;
  highlightBox?: number[] | null;
  onPageChange: (page: number) => void;
  shareToken?: string;
}

export function PreviewPane({
  document,
  activePage,
  highlightQuote,
  highlightBox = null,
  onPageChange,
  shareToken,
}: PreviewPaneProps) {
  const { t } = useI18n();
  const [viewMode, setViewMode] = useState<"structured" | "raw">("structured");
  const totalPages = Math.max(document.page_count, document.pages.length, 1);
  const pageData = document.pages.find((p) => p.page_number === activePage);
  const isPdf = document.mime_type === "application/pdf";
  const previewUrl = shareToken
    ? getSharedPreviewUrl(shareToken, document.id, activePage)
    : getPreviewUrl(document.id, activePage);

  return (
    <div className="glass-panel flex min-w-0 flex-col overflow-hidden rounded-[24px] sm:rounded-[28px]">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/60 bg-white/40 px-4 py-3 sm:py-3.5">
        <div className="text-sm font-semibold tracking-tight text-[#16171d]">
          {formatMessage(t.preview.title, { page: activePage, total: totalPages })}
        </div>
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            aria-label={t.preview.prevPage}
            disabled={activePage <= 1}
            onClick={() => onPageChange(activePage - 1)}
            className="inline-flex h-9 w-9 sm:h-8 sm:w-8 items-center justify-center rounded-xl border border-white/80 bg-white/80 text-[#262835] shadow-2xs transition hover:bg-white disabled:opacity-40"
          >
            <ChevronLeft className="h-4 w-4" />
          </button>
          <button
            type="button"
            aria-label={t.preview.nextPage}
            disabled={activePage >= totalPages}
            onClick={() => onPageChange(activePage + 1)}
            className="inline-flex h-9 w-9 sm:h-8 sm:w-8 items-center justify-center rounded-xl border border-white/80 bg-white/80 text-[#262835] shadow-2xs transition hover:bg-white disabled:opacity-40"
          >
            <ChevronRight className="h-4 w-4" />
          </button>
          <a
            href={previewUrl}
            target="_blank"
            rel="noreferrer"
            className="ml-1 inline-flex h-9 sm:h-8 items-center gap-1.5 rounded-xl border border-white/80 bg-white/85 px-3 text-xs font-medium text-[#16171d] shadow-2xs transition hover:bg-white"
          >
            {t.preview.openOriginal}
            <ExternalLink className="h-3.5 w-3.5" />
          </a>
        </div>
      </div>

      <div className="bg-gradient-to-br from-[#ebe8f7]/70 via-[#f4eef7]/70 to-[#fae9ed]/70 p-3 sm:p-3.5">
        {isPdf ? (
          <iframe
            key={previewUrl}
            src={previewUrl}
            title={`${document.original_filename} page ${activePage}`}
            className="h-64 w-full rounded-2xl border border-white/80 bg-white shadow-xs sm:h-80"
          />
        ) : (
          <div className="relative mx-auto w-fit max-w-full">
            <img
              src={previewUrl}
              alt={document.original_filename}
              className="block max-h-80 rounded-2xl border border-white/80 bg-white object-contain shadow-xs"
            />
            {highlightBox && highlightBox.length === 4 && (
              <div
                aria-label={t.preview.highlightedRegionAria}
                style={{
                  left: `${highlightBox[0] * 100}%`,
                  top: `${highlightBox[1] * 100}%`,
                  width: `${Math.max((highlightBox[2] - highlightBox[0]) * 100, 1)}%`,
                  height: `${Math.max((highlightBox[3] - highlightBox[1]) * 100, 1)}%`,
                }}
                className="pointer-events-none absolute rounded-sm border-2 border-amber-400 bg-amber-300/25 shadow-[0_0_20px_rgba(251,191,36,0.45)]"
              />
            )}
          </div>
        )}
      </div>

      <div className="border-t border-white/60 bg-white/45 p-3 sm:p-4">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2 text-xs text-[#545768]">
          <span className="font-semibold tracking-tight text-[#252734]">
            {formatMessage(t.preview.extractedTextTitle, { page: activePage })}
          </span>

          <div className="flex items-center gap-2">
            <div
              role="group"
              aria-label={t.preview.viewModeAria}
              className="inline-flex rounded-full border border-white/80 bg-white/65 p-0.5 shadow-2xs"
            >
              <button
                type="button"
                onClick={() => setViewMode("structured")}
                className={`rounded-full px-2.5 py-0.5 text-[11px] font-medium transition ${
                  viewMode === "structured"
                    ? "bg-[#16171d] text-white"
                    : "text-[#4e5161] hover:text-[#16171d]"
                }`}
              >
                {t.preview.formatted}
              </button>
              <button
                type="button"
                onClick={() => setViewMode("raw")}
                className={`rounded-full px-2.5 py-0.5 text-[11px] font-medium transition ${
                  viewMode === "raw"
                    ? "bg-[#16171d] text-white"
                    : "text-[#4e5161] hover:text-[#16171d]"
                }`}
              >
                {t.preview.rawText}
              </button>
            </div>

            <span className="rounded-full bg-white/80 px-2.5 py-0.5 text-[11px] font-medium">
              {formatMessage(t.preview.method, {
                method: pageData?.extraction_method ?? t.preview.pending,
              })}
            </span>
          </div>
        </div>

        {!pageData?.extracted_text ? (
          <p className="rounded-2xl border border-white/80 bg-white/80 p-4 text-xs text-[#545768]">
            {t.preview.noText}
          </p>
        ) : viewMode === "structured" ? (
          <div>
            <StructuredExtractedText
              text={pageData.extracted_text}
              highlightQuote={highlightQuote}
            />
          </div>
        ) : (
          <pre className="max-h-72 overflow-auto whitespace-pre-wrap rounded-2xl border border-white/80 bg-white/85 p-3.5 font-mono text-xs leading-relaxed text-[#1e202b] shadow-inner">
            {renderHighlightedText(pageData.extracted_text, highlightQuote)}
          </pre>
        )}
      </div>
    </div>
  );
}
