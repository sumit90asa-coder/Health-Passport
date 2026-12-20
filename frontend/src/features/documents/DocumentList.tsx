import { FileText, Image as ImageIcon, Trash2 } from "lucide-react";
import type { DocumentSummary } from "../../types/document";
import { StatusBadge, formatDocType } from "../../components/StatusBadge";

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
  if (isLoading) {
    return (
      <div className="rounded-xl border border-slate-200 bg-white p-5 text-sm text-slate-600">
        Loading documents...
      </div>
    );
  }

  if (isError) {
    return (
      <div
        role="alert"
        className="rounded-xl border border-rose-200 bg-rose-50 p-5 text-sm text-rose-800"
      >
        Could not load documents from the backend API.
      </div>
    );
  }

  if (documents.length === 0) {
    return (
      <div className="rounded-xl border border-slate-200 bg-white p-6 text-center">
        <FileText className="mx-auto h-8 w-8 text-slate-300" />
        <h3 className="mt-2 text-sm font-medium text-slate-900">No documents yet</h3>
        <p className="mt-1 text-xs text-slate-500">
          Upload a prescription, lab report, or discharge summary to extract structured evidence.
        </p>
      </div>
    );
  }

  return (
    <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xs">
      <div className="border-b border-slate-200 px-4 py-3">
        <h2 className="text-sm font-semibold text-slate-900">
          Uploaded documents ({documents.length})
        </h2>
      </div>
      <ul className="divide-y divide-slate-100">
        {documents.map((doc) => {
          const isSelected = doc.id === selectedId;
          const isPdf = doc.mime_type === "application/pdf";
          return (
            <li
              key={doc.id}
              className={`flex items-start justify-between gap-2 px-4 py-3 transition ${
                isSelected ? "bg-health-50/70" : "hover:bg-slate-50"
              }`}
            >
              <button
                type="button"
                onClick={() => onSelect(doc.id)}
                className="flex min-w-0 flex-1 items-start gap-3 text-left"
              >
                <div className="mt-0.5 shrink-0 text-slate-400">
                  {isPdf ? (
                    <FileText className="h-5 w-5" />
                  ) : (
                    <ImageIcon className="h-5 w-5" />
                  )}
                </div>
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium text-slate-900">
                    {doc.original_filename}
                  </p>
                  <p className="mt-0.5 text-xs text-slate-500">
                    {formatDocType(doc.document_type)} · {doc.page_count}{" "}
                    {doc.page_count === 1 ? "page" : "pages"}
                  </p>
                  <div className="mt-1.5">
                    <StatusBadge status={doc.processing_status} />
                  </div>
                </div>
              </button>

              <button
                type="button"
                aria-label={`Delete ${doc.original_filename}`}
                onClick={() => onDelete(doc.id)}
                className="rounded-md p-1.5 text-slate-400 transition hover:bg-rose-50 hover:text-rose-600"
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
