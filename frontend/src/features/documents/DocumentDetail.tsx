import { useEffect, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Layers } from "lucide-react";
import type { DocumentDetail, ExtractedFact } from "../../types/document";
import { StatusBadge, formatDocType } from "../../components/StatusBadge";
import { api } from "../../lib/api";
import { useI18n } from "../../i18n/LanguageContext";
import { formatMessage } from "../../i18n/translations";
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
  const { t } = useI18n();
  const queryClient = useQueryClient();
  const [activePage, setActivePage] = useState(initialPage);
  const [activeFactId, setActiveFactId] = useState<string | null>(null);
  const [highlightQuote, setHighlightQuote] = useState<string | null>(null);
  const [highlightBox, setHighlightBox] = useState<number[] | null>(null);

  const correctionMutation = useMutation({
    mutationFn: ({ factId, value }: { factId: string; value: string }) =>
      api.correctFact(document.id, factId, value),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["documents"] });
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
      <div className="glass-panel rounded-[24px] p-4 sm:rounded-[28px] sm:p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0 flex-1">
            <h2 className="break-words text-base font-semibold tracking-tight text-[#16171d] sm:text-lg">
              {document.original_filename}
            </h2>
            <div className="mt-1.5 flex flex-wrap items-center gap-2 text-xs text-[#545768]">
              <span>
                {t.workspace.typeLabel}{" "}
                <span className="font-semibold text-[#16171d]">
                  {formatDocType(document.document_type, t.status.docTypes)}
                </span>
              </span>
              {document.classification_confidence !== null && (
                <span className="rounded-full bg-white/80 px-2 py-0.5 font-medium text-[#44475a]">
                  {formatMessage(t.workspace.confidencePct, {
                    pct: Math.round(document.classification_confidence * 100),
                  })}
                </span>
              )}
              <span className="inline-flex items-center gap-1 rounded-full bg-white/80 px-2 py-0.5 font-medium text-[#44475a]">
                <Layers className="h-3 w-3 text-[#65689a]" />
                {document.page_count}{" "}
                {document.page_count === 1 ? t.vault.pageSingular : t.vault.pagePlural}
              </span>
            </div>
          </div>
          <StatusBadge status={document.processing_status} />
        </div>

        {document.processing_error && (
          <div
            role="status"
            className="mt-3.5 flex items-start gap-2 rounded-2xl border border-amber-200/90 bg-amber-50/90 px-3.5 py-2.5 text-xs text-amber-900"
          >
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
            <span>{document.processing_error}</span>
          </div>
        )}
      </div>

      <div className="grid items-start gap-5 xl:grid-cols-12">
        <div className="min-w-0 xl:col-span-6">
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
        </div>
        <div className="min-w-0 xl:col-span-6">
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
    </div>
  );
}
