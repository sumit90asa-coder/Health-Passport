import { AlertTriangle, CheckCircle2, FileSearch } from "lucide-react";
import type { ExtractedFact } from "../../types/document";

interface FactsPanelProps {
  facts: ExtractedFact[];
  activeFactId: string | null;
  onSelectFact: (fact: ExtractedFact) => void;
}

function formatFieldLabel(field: string): string {
  return field
    .split("_")
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}

export function FactsPanel({ facts, activeFactId, onSelectFact }: FactsPanelProps) {
  if (facts.length === 0) {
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
      </div>

      <ul className="divide-y divide-slate-100">
        {facts.map((fact) => {
          const isSelected = fact.id === activeFactId;
          const isVerified = fact.verification_status === "verified" && fact.review_status === "verified";
          return (
            <li key={fact.id}>
              <button
                type="button"
                onClick={() => onSelectFact(fact)}
                className={`w-full px-4 py-3 text-left transition ${
                  isSelected ? "bg-health-50/70" : "hover:bg-slate-50"
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-xs font-medium uppercase tracking-wide text-slate-500">
                    {formatFieldLabel(fact.field_name)}
                  </span>
                  <span
                    className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-medium ${
                      isVerified
                        ? "border-health-100 bg-health-50 text-health-700"
                        : "border-amber-200 bg-amber-50 text-amber-800"
                    }`}
                  >
                    {isVerified ? (
                      <CheckCircle2 className="h-3 w-3" />
                    ) : (
                      <AlertTriangle className="h-3 w-3" />
                    )}
                    {isVerified ? "Verified" : "Needs review"}
                  </span>
                </div>

                <p className="mt-1 text-sm font-semibold text-slate-900">
                  {fact.extracted_value ?? (
                    <span className="font-normal italic text-slate-500">Unknown / not present</span>
                  )}
                </p>

                {fact.supporting_quote && (
                  <blockquote className="mt-1.5 border-l-2 border-health-600/40 pl-2.5 text-xs text-slate-600">
                    “{fact.supporting_quote}”
                  </blockquote>
                )}

                <div className="mt-2 flex flex-wrap items-center gap-3 text-xs text-slate-500">
                  <span className="inline-flex items-center gap-1 font-medium text-health-700">
                    <FileSearch className="h-3.5 w-3.5" />
                    Page {fact.page_number}
                  </span>
                  <span>Verification: {fact.verification_status}</span>
                  <span>Confidence: {Math.round(fact.confidence * 100)}%</span>
                </div>
              </button>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
