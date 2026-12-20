import { FileText, Image as ImageIcon, Trash2 } from "lucide-react";
import type { DocumentSummary } from "../../types/document";
import { StatusBadge, formatDocType } from "../../components/StatusBadge";
import { useI18n } from "../../i18n/LanguageContext";
import { formatMessage } from "../../i18n/translations";

interface DocumentListProps {
  documents: DocumentSummary[];
  selectedId: string | undefined;
  onSelect: (id: string) => void;
  onDelete: (id: string) => void;
  isLoading: boolean;
  isError: boolean;
}

export function DocumentList({
  documents,
  selectedId,
  onSelect,
  onDelete,
  isLoading,
  isError,
}: DocumentListProps) {
  const { t } = useI18n();

  if (isLoading) {
    return (
      <div className="glass-panel flex h-full min-h-[240px] items-center justify-center rounded-[28px] p-6 text-sm text-[#4e5161]">
        <div className="flex items-center gap-3">
          <div className="h-2.5 w-2.5 animate-pulse rounded-full bg-[#8a86ca]" />
          {t.vault.loading}
        </div>
      </div>
    );
  }

  if (isError) {
    return (
      <div
        role="alert"
        className="glass-panel flex h-full min-h-[240px] items-center justify-center rounded-[28px] border-rose-200/80 bg-rose-50/85 p-5 text-sm text-rose-900"
      >
        {t.vault.loadError}
      </div>
    );
  }

  if (documents.length === 0) {
    return (
      <div className="glass-panel flex h-full min-h-[240px] flex-col items-center justify-center rounded-[28px] p-7 text-center">
        <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-br from-[#e7e6fa] to-[#fae8eb] text-[#5e6292]">
          <FileText className="h-5 w-5" />
        </div>
        <h3 className="mt-3 text-sm font-semibold text-[#16171d]">{t.vault.emptyTitle}</h3>
        <p className="mt-1 max-w-xs text-xs leading-relaxed text-[#585b6c]">
          {t.vault.emptyBody}
        </p>
      </div>
    );
  }

  return (
    <div className="glass-panel flex h-full min-w-0 flex-col overflow-hidden rounded-[24px] sm:rounded-[28px]">
      <div className="flex items-center justify-between gap-2 border-b border-white/60 bg-white/40 px-4 py-3 sm:px-5 sm:py-3.5">
        <h2 className="truncate text-sm font-semibold tracking-tight text-[#16171d]">
          {formatMessage(t.vault.headerTitle, { count: documents.length })}
        </h2>
        <span className="shrink-0 rounded-full bg-white/75 px-2.5 py-0.5 text-[11px] font-medium text-[#545768]">
          {t.vault.privateVault}
        </span>
      </div>

      <ul className="max-h-[260px] flex-1 divide-y divide-white/55 overflow-y-auto p-2">
        {documents.map((doc) => {
          const isSelected = doc.id === selectedId;
          const isPdf = doc.mime_type === "application/pdf";
          return (
            <li
              key={doc.id}
              className={`flex min-w-0 items-center justify-between gap-1.5 rounded-2xl px-2.5 py-2.5 transition-all sm:gap-2 sm:px-3 ${
                isSelected
                  ? "bg-gradient-to-r from-[#ecebff]/90 via-white/95 to-[#fceef1]/90 shadow-2xs ring-1 ring-[#8d88cb]/35"
                  : "hover:bg-white/65"
              }`}
            >
              <button
                type="button"
                onClick={() => onSelect(doc.id)}
                className="flex min-w-0 flex-1 items-center gap-2.5 text-left sm:gap-3"
              >
                <div
                  className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-white/70 shadow-2xs ${
                    isPdf
                      ? "bg-[#ebe8fc] text-[#4d5396]"
                      : "bg-[#fcece7] text-[#a5544a]"
                  }`}
                >
                  {isPdf ? (
                    <FileText className="h-4 w-4" />
                  ) : (
                    <ImageIcon className="h-4 w-4" />
                  )}
                </div>
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-semibold text-[#16171d]">
                    {doc.original_filename}
                  </p>
                  <div className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-[#595c6c]">
                    <span>
                      {formatDocType(doc.document_type, t.status.docTypes)} · {doc.page_count}{" "}
                      {doc.page_count === 1 ? t.vault.pageSingular : t.vault.pagePlural}
                    </span>
                    <span className="sm:hidden">
                      <StatusBadge status={doc.processing_status} />
                    </span>
                  </div>
                </div>
                <span className="hidden shrink-0 sm:inline-flex">
                  <StatusBadge status={doc.processing_status} />
                </span>
              </button>

              <button
                type="button"
                aria-label={formatMessage(t.vault.deleteAria, { name: doc.original_filename })}
                onClick={() => onDelete(doc.id)}
                className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-xl text-[#6b6e7f] transition hover:bg-rose-100/75 hover:text-rose-700"
              >
                <Trash2 className="h-4 w-4" />
              </button>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
