import { useEffect, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle } from "lucide-react";
import type { DocumentDetail, ExtractedFact } from "../../types/document";
import { StatusBadge, formatDocType } from "../../components/StatusBadge";
import { api } from "../../lib/api";
import { FactsPanel } from "./FactsPanel";
import { PreviewPane } from "./PreviewPane";

export function DocumentDetailView({
  document,
  initialPage = 1,
  shareToken,
}: {
  document: DocumentDetail;
  initialPage?: number;
  shareToken?: string;
}) {
  const queryClient = useQueryClient();
  const [activePage, setActivePage] = useState(initialPage);
  const [activeFactId, setActiveFactId] = useState<string | null>(null);
  const [highlightQuote, setHighlightQuote] = useState<string | null>(null);
  const [highlightBox, setHighlightBox] = useState<number[] | null>(null);

  const correctionMutation = useMutation({
    mutationFn: ({ factId, value }: { factId: string; value: string }) =>
      api.correctFact(document.id, factId, value),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["documents", document.id] });
    },
  });

  useEffect(() => {
    setActivePage(Math.max(initialPage, 1));
    setActiveFactId(null);
    setHighlightQuote(null);
    setHighlightBox(null);
  }, [document.id, initialPage]);

  const handleSelectFact = (fact: ExtractedFact) => {
    setActiveFactId(fact.id);
    setActivePage(Math.max(fact.page_number, 1));
    setHighlightQuote(fact.supporting_quote || null);
    setHighlightBox(fact.bounding_box ?? null);
  };

  return (
    <div className="space-y-4">
      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-slate-900">
              {document.original_filename}
            </h2>
            <p className="mt-0.5 text-sm text-slate-600">
              Type: <span className="font-medium">{formatDocType(document.document_type)}</span>
              {document.classification_confidence !== null && (
                <span> ({Math.round(document.classification_confidence * 100)}% confidence)</span>
              )}
              {" · "}
              {document.page_count} {document.page_count === 1 ? "page" : "pages"}
            </p>
          </div>
          <StatusBadge status={document.processing_status} />
        </div>

        {document.processing_error && (
          <div
            role="status"
            className="mt-3 flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900"
          >
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{document.processing_error}</span>
          </div>
        )}
      </div>

      <div className="grid gap-4 xl:grid-cols-2">
        <PreviewPane
          document={document}
          activePage={activePage}
          highlightQuote={highlightQuote}
          highlightBox={highlightBox}
          shareToken={shareToken}
          onPageChange={(page) => {
            setActivePage(page);
            setHighlightQuote(null);
            setHighlightBox(null);
          }}
        />
        <FactsPanel
          documentId={document.id}
          shareToken={shareToken}
          facts={document.facts}
          activeFactId={activeFactId}
          onSelectFact={handleSelectFact}
          isSavingCorrection={correctionMutation.isPending}
          onCorrectFact={(factId, value) => correctionMutation.mutate({ factId, value })}
        />
      </div>
    </div>
  );
}
