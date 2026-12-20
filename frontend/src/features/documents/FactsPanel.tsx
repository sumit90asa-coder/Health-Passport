import { useState } from "react";
import { AlertTriangle, CheckCircle2, FileSearch, HelpCircle, Loader2, PencilLine, Sparkles } from "lucide-react";
import { api, getCropUrl, type ExplainTermResult } from "../../lib/api";
import type { ExtractedFact } from "../../types/document";

interface FactsPanelProps {
  documentId?: string;
  shareToken?: string;
  facts: ExtractedFact[];
  activeFactId: string | null;
  onSelectFact: (fact: ExtractedFact) => void;
  onCorrectFact?: (factId: string, correctedValue: string) => void;
  isSavingCorrection?: boolean;
}

function formatFieldLabel(field: string): string {
  return field
    .split("_")
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}

function formatStatusLabel(fact: ExtractedFact): { label: string; ok: boolean } {
  if (fact.corrected_value) return { label: "Corrected & verified", ok: true };
  if (fact.verification_status === "missing_value") return { label: "Not found", ok: false };
  if (fact.review_status === "verified" && fact.verification_status === "verified") {
    return { label: "Verified", ok: true };
  }
  return { label: "Needs review", ok: false };
}

export function FactsPanel({
  documentId,
  shareToken,
  facts,
  activeFactId,
  onSelectFact,
  onCorrectFact,
  isSavingCorrection = false,
}: FactsPanelProps) {
  const [editingId, setEditingId] = useState<string | null>(null);
  const [draftValue, setDraftValue] = useState("");
  const [customTerm, setCustomTerm] = useState("");
  const [customResult, setCustomResult] = useState<ExplainTermResult | null>(null);
  const [customError, setCustomError] = useState<string | null>(null);
  const [loadingKey, setLoadingKey] = useState<string | null>(null);
  const [factExplanations, setFactExplanations] = useState<Record<string, ExplainTermResult>>({});

  const handleExplain = async (key: string, term: string, context = "") => {
    if (!documentId || !term.trim()) return;
    setLoadingKey(key);
    if (key === "custom") setCustomError(null);
    try {
      const result = await api.explainTerm(documentId, term.trim(), context, shareToken);
      if (key === "custom") {
        setCustomResult(result);
      } else {
        setFactExplanations((prev) => ({ ...prev, [key]: result }));
      }
    } catch (err) {
      if (key === "custom") {
        setCustomError(err instanceof Error ? err.message : "Could not explain term.");
      }
    } finally {
      setLoadingKey(null);
    }
  };

  if (facts.length === 0 && !documentId) {
    return (
      <div className="rounded-xl border border-slate-200 bg-white p-5 text-sm text-slate-600">
        No structured facts extracted yet. Review the source page directly.
      </div>
    );
  }

  return (
    <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xs">
      <div className="border-b border-slate-200 px-4 py-3">
        <h3 className="text-sm font-semibold text-slate-900">
          Extracted facts &amp; evidence ({facts.length})
        </h3>
        <p className="mt-0.5 text-xs text-slate-500">
          Select any fact to jump to its cited source page and highlight the supporting passage.
        </p>

        {documentId && (
          <div className="mt-3 rounded-lg border border-slate-200 bg-slate-50 p-2.5">
            <form
              className="flex flex-wrap items-center gap-2"
              onSubmit={(e) => {
                e.preventDefault();
                handleExplain("custom", customTerm);
              }}
            >
              <input
                type="text"
                value={customTerm}
                onChange={(e) => setCustomTerm(e.target.value)}
                placeholder="Ask about a term in English, Hindi, or Hinglish (e.g. 0-0-1 kya hota hai)..."
                aria-label="Medical term to explain"
                className="min-w-[180px] flex-1 rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900"
              />
              <button
                type="submit"
                disabled={loadingKey === "custom" || !customTerm.trim()}
                className="inline-flex items-center gap-1 rounded-md bg-health-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-health-700 disabled:opacity-50"
              >
                {loadingKey === "custom" ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <Sparkles className="h-3.5 w-3.5" />
                )}
                Explain
              </button>
            </form>

            {customError && (
              <p role="alert" className="mt-2 text-xs text-rose-700">
                {customError}
              </p>
            )}

            {customResult && (
              <div className="mt-2 rounded-md border border-health-100 bg-white px-3 py-2 text-xs text-slate-800">
                <p className="font-semibold text-health-800">
                  {customResult.term} — Plain-language explanation
                </p>
                <p className="mt-0.5 leading-relaxed">{customResult.explanation}</p>
                <p className="mt-1 text-[11px] text-slate-500">
                  Term explanation only — not a diagnosis or treatment advice.
                </p>
              </div>
            )}
          </div>
        )}
      </div>

      {facts.length === 0 ? (
        <div className="p-5 text-sm text-slate-600">
          No structured facts extracted yet. Review the source page directly or ask about a term above.
        </div>
      ) : (
      <ul className="divide-y divide-slate-100">
        {facts.map((fact) => {
          const isSelected = fact.id === activeFactId;
          const badge = formatStatusLabel(fact);
          const displayValue = fact.corrected_value ?? fact.extracted_value;
          const isEditing = editingId === fact.id;

          return (
            <li key={fact.id} className={isSelected ? "bg-health-50/70" : "hover:bg-slate-50"}>
              <button
                type="button"
                onClick={() => onSelectFact(fact)}
                className="w-full px-4 pt-3 pb-2 text-left transition"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-xs font-medium uppercase tracking-wide text-slate-500">
                    {formatFieldLabel(fact.field_name)}
                  </span>
                  <span
                    className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-medium ${
                      badge.ok
                        ? "border-health-100 bg-health-50 text-health-700"
                        : "border-amber-200 bg-amber-50 text-amber-800"
                    }`}
                  >
                    {badge.ok ? (
                      <CheckCircle2 className="h-3 w-3" />
                    ) : (
                      <AlertTriangle className="h-3 w-3" />
                    )}
                    {badge.label}
                  </span>
                </div>

                <p className="mt-1 text-sm font-semibold text-slate-900">
                  {displayValue ?? (
                    <span className="font-normal italic text-slate-500">Unknown / not present</span>
                  )}
                </p>

                {fact.corrected_value && fact.extracted_value !== fact.corrected_value && (
                  <p className="mt-0.5 text-[11px] text-slate-500">
                    Original extraction: {fact.extracted_value ?? "not found"}
                  </p>
                )}

                {fact.supporting_quote && (
                  <blockquote className="mt-1.5 border-l-2 border-health-600/40 pl-2.5 text-xs text-slate-600">
                    “{fact.supporting_quote}”
                  </blockquote>
                )}

                {isSelected && fact.bounding_box && fact.bounding_box.length === 4 && (
                  <div className="mt-2 overflow-hidden rounded-md border border-slate-200 bg-white p-1.5">
                    <p className="mb-1 text-[10px] font-medium uppercase tracking-wide text-slate-500">
                      Original evidence crop (page {fact.page_number})
                    </p>
                    <img
                      src={getCropUrl(fact.document_id, fact.page_number, fact.bounding_box)}
                      alt={`Source crop for ${formatFieldLabel(fact.field_name)}`}
                      className="max-h-20 w-auto rounded-xs border border-amber-200 object-contain"
                    />
                  </div>
                )}

                {fact.candidate_readings && fact.candidate_readings.length > 0 && (
                  <div className="mt-2 rounded-md border border-slate-200 bg-slate-50 p-2 text-[11px]">
                    <p className="mb-1 font-medium text-slate-600">
                      Candidate readings ({fact.candidate_readings.length})
                    </p>
                    <ul className="space-y-0.5">
                      {fact.candidate_readings.map((c, idx) => (
                        <li key={`${c.provider}-${idx}`} className="text-slate-700">
                          <span className="font-medium">{c.provider}</span>
                          {c.elapsed_ms ? ` (${c.elapsed_ms}ms)` : ""}:{" "}
                          {c.error ? (
                            <span className="italic text-amber-700">{c.error}</span>
                          ) : (
                            <span>“{c.text || "UNREADABLE"}”</span>
                          )}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                <div className="mt-2 flex flex-wrap items-center gap-3 text-xs text-slate-500">
                  <span className="inline-flex items-center gap-1 font-medium text-health-700">
                    <FileSearch className="h-3.5 w-3.5" />
                    Page {fact.page_number}
                  </span>
                  <span>Verification: {fact.verification_status}</span>
                  <span>Engine: {fact.extraction_engine ?? "embedded_pdf"}</span>
                  {fact.confidence > 0 && (
                    <span>Confidence: {Math.round(fact.confidence * 100)}%</span>
                  )}
                </div>
              </button>

              {(onCorrectFact || (documentId && displayValue)) && (
                <div className="px-4 pb-3">
                  <div className="flex flex-wrap items-center gap-3">
                    {documentId && displayValue && (
                      <button
                        type="button"
                        disabled={loadingKey === fact.id}
                        onClick={() =>
                          handleExplain(fact.id, displayValue, fact.original_wording)
                        }
                        className="inline-flex items-center gap-1 text-[11px] font-medium text-health-700 hover:text-health-800 disabled:opacity-50"
                      >
                        {loadingKey === fact.id ? (
                          <Loader2 className="h-3 w-3 animate-spin" />
                        ) : (
                          <HelpCircle className="h-3 w-3" />
                        )}
                        Explain
                      </button>
                    )}

                    {onCorrectFact && (
                      <button
                        type="button"
                        onClick={() => {
                          if (isEditing) {
                            setEditingId(null);
                          } else {
                            setEditingId(fact.id);
                            setDraftValue(displayValue ?? "");
                          }
                        }}
                        className="inline-flex items-center gap-1 text-[11px] font-medium text-slate-600 hover:text-health-700"
                      >
                        <PencilLine className="h-3 w-3" />
                        {isEditing ? "Cancel correction" : "Correct value"}
                      </button>
                    )}
                  </div>

                  {factExplanations[fact.id] && (
                    <div className="mt-2 rounded-md border border-health-100 bg-health-50/50 px-3 py-2 text-xs text-slate-800">
                      <p className="font-medium text-health-800">Plain-language explanation</p>
                      <p className="mt-0.5 leading-relaxed">
                        {factExplanations[fact.id].explanation}
                      </p>
                      <p className="mt-1 text-[11px] text-slate-500">
                        Explanation only (preserves original wording) — not medical advice.
                      </p>
                    </div>
                  )}

                  {isEditing && onCorrectFact && (
                    <form
                      className="mt-2 flex flex-wrap items-center gap-2"
                      onSubmit={(e) => {
                        e.preventDefault();
                        if (!draftValue.trim()) return;
                        onCorrectFact(fact.id, draftValue.trim());
                        setEditingId(null);
                      }}
                    >
                      <input
                        type="text"
                        required
                        aria-label={`Corrected value for ${formatFieldLabel(fact.field_name)}`}
                        value={draftValue}
                        onChange={(e) => setDraftValue(e.target.value)}
                        className="min-w-[180px] flex-1 rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs text-slate-900"
                      />
                      <button
                        type="submit"
                        disabled={isSavingCorrection || !draftValue.trim()}
                        className="rounded-md bg-health-600 px-3 py-1 text-xs font-medium text-white hover:bg-health-700 disabled:opacity-50"
                      >
                        Save
                      </button>
                    </form>
                  )}

                  {fact.correction_history && fact.correction_history.length > 0 && (
                    <p className="mt-1 text-[11px] text-slate-500">
                      Edited {fact.correction_history.length}{" "}
                      {fact.correction_history.length === 1 ? "time" : "times"} (last by{" "}
                      {fact.corrected_by ?? "reviewer"}).
                    </p>
                  )}
                </div>
              )}
            </li>
          );
        })}
      </ul>
      )}
    </div>
  );
}
