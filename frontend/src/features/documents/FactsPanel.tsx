import { useState, type ReactNode } from "react";
import {
  Activity,
  AlertTriangle,
  CalendarDays,
  CheckCircle2,
  ChevronDown,
  FileSearch,
  HelpCircle,
  Loader2,
  PencilLine,
  Pill,
  Sparkles,
  Stethoscope,
  UserRound,
} from "lucide-react";
import { api, getCropUrl, type ExplainTermResult } from "../../lib/api";
import { cleanMinorOcrTypos } from "../../lib/textFormat";
import { MedicationScheduleBadges } from "../../components/MedicationScheduleBadges";
import { useI18n } from "../../i18n/LanguageContext";
import { formatMessage, type Messages } from "../../i18n/translations";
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

type FactCategoryId =
  | "patient"
  | "dates"
  | "vitals"
  | "medications"
  | "clinical"
  | "missing";

interface FactGroupConfig {
  id: FactCategoryId;
  title: string;
  icon: ReactNode;
  twoColumns: boolean;
}

const GROUP_CONFIGS: FactGroupConfig[] = [
  {
    id: "patient",
    title: "Patient & Prescriber",
    icon: <UserRound className="h-3.5 w-3.5" />,
    twoColumns: true,
  },
  {
    id: "dates",
    title: "Clinical Dates",
    icon: <CalendarDays className="h-3.5 w-3.5" />,
    twoColumns: true,
  },
  {
    id: "vitals",
    title: "Vitals & Lab Measurements",
    icon: <Activity className="h-3.5 w-3.5" />,
    twoColumns: true,
  },
  {
    id: "medications",
    title: "Medications & Dosage",
    icon: <Pill className="h-3.5 w-3.5" />,
    twoColumns: false,
  },
  {
    id: "clinical",
    title: "Diagnosis, Tests & Advice",
    icon: <Stethoscope className="h-3.5 w-3.5" />,
    twoColumns: false,
  },
  {
    id: "missing",
    title: "Not Documented in Scan",
    icon: <AlertTriangle className="h-3.5 w-3.5" />,
    twoColumns: false,
  },
];

function classifyFact(fact: ExtractedFact): FactCategoryId {
  if (fact.verification_status === "missing_value" && !fact.corrected_value) {
    return "missing";
  }
  const f = fact.field_name.toLowerCase();
  if (
    /patient|prescriber|doctor|clinic|hospital|facility|reg_no/.test(f)
  ) {
    return "patient";
  }
  if (/date/.test(f)) {
    return "dates";
  }
  if (/vital|lab_result|reference_range|measurement|test_result/.test(f)) {
    return "vitals";
  }
  if (/medication|dosage|medicine|drug|strength|regimen/.test(f)) {
    return "medications";
  }
  return "clinical";
}

function formatFieldLabel(field: string, t: Messages): string {
  const mapped = t.facts.fieldLabels[field];
  if (mapped) return mapped;
  return field
    .split("_")
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}

function formatStatusLabel(
  fact: ExtractedFact,
  t: Messages
): { label: string; ok: boolean } {
  if (fact.corrected_value) return { label: t.facts.badges.corrected, ok: true };
  if (fact.verification_status === "missing_value")
    return { label: t.facts.badges.notFound, ok: false };
  if (fact.review_status === "verified" && fact.verification_status === "verified") {
    return { label: t.facts.badges.verified, ok: true };
  }
  return { label: t.facts.badges.needsReview, ok: false };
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
  const { language, t } = useI18n();
  const [editingId, setEditingId] = useState<string | null>(null);
  const [draftValue, setDraftValue] = useState("");
  const [customTerm, setCustomTerm] = useState("");
  const [customResult, setCustomResult] = useState<ExplainTermResult | null>(null);
  const [customError, setCustomError] = useState<string | null>(null);
  const [loadingKey, setLoadingKey] = useState<string | null>(null);
  const [factExplanations, setFactExplanations] = useState<Record<string, ExplainTermResult>>({});
  const [statusFilter, setStatusFilter] = useState<"all" | "verified" | "review">("all");
  const [collapsedGroups, setCollapsedGroups] = useState<Record<string, boolean>>({});

  const handleExplain = async (key: string, term: string, context = "") => {
    if (!documentId || !term.trim()) return;
    setLoadingKey(key);
    if (key === "custom") setCustomError(null);
    try {
      const result = await api.explainTerm(
        documentId,
        term.trim(),
        context,
        shareToken,
        language
      );
      if (key === "custom") {
        setCustomResult(result);
      } else {
        setFactExplanations((prev) => ({ ...prev, [key]: result }));
      }
    } catch (err) {
      if (key === "custom") {
        setCustomError(err instanceof Error ? err.message : t.facts.explainError);
      }
    } finally {
      setLoadingKey(null);
    }
  };

  if (facts.length === 0 && !documentId) {
    return (
      <div className="glass-panel rounded-[28px] p-6 text-sm text-[#4e5161]">
        {t.facts.emptyNoDoc}
      </div>
    );
  }

  const reviewCount = facts.filter((f) => !formatStatusLabel(f, t).ok).length;
  const verifiedCount = facts.length - reviewCount;
  const visibleFacts =
    statusFilter === "all"
      ? facts
      : facts.filter((f) =>
          statusFilter === "verified" ? formatStatusLabel(f, t).ok : !formatStatusLabel(f, t).ok
        );

  const grouped = GROUP_CONFIGS.map((cfg) => ({
    ...cfg,
    title: t.facts.groups[cfg.id],
    items: visibleFacts.filter((fact) => classifyFact(fact) === cfg.id),
  })).filter((g) => g.items.length > 0);

  const toggleGroup = (id: FactCategoryId) => {
    setCollapsedGroups((prev) => ({ ...prev, [id]: !prev[id] }));
  };

  return (
    <div className="glass-panel min-w-0 overflow-hidden rounded-[24px] sm:rounded-[28px]">
      <div className="border-b border-white/60 bg-white/40 px-4 py-3.5 sm:px-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-semibold tracking-tight text-[#16171d]">
              {formatMessage(t.facts.heading, { count: facts.length })}
            </h3>
            <p className="mt-0.5 text-xs text-[#57596a]">
              {t.facts.subtitle}
            </p>
          </div>

          {facts.length > 4 && (
            <div className="inline-flex rounded-full border border-white/80 bg-white/70 p-0.5 text-[11px] shadow-2xs">
              <button
                type="button"
                onClick={() => setStatusFilter("all")}
                className={`rounded-full px-2.5 py-0.5 font-medium transition ${
                  statusFilter === "all"
                    ? "bg-[#16171d] text-white"
                    : "text-[#4e5161] hover:text-[#16171d]"
                }`}
              >
                {formatMessage(t.facts.filterAll, { count: facts.length })}
              </button>
              <button
                type="button"
                onClick={() => setStatusFilter("verified")}
                className={`rounded-full px-2.5 py-0.5 font-medium transition ${
                  statusFilter === "verified"
                    ? "bg-[#16171d] text-white"
                    : "text-[#4e5161] hover:text-[#16171d]"
                }`}
              >
                {formatMessage(t.facts.filterVerified, { count: verifiedCount })}
              </button>
              {reviewCount > 0 && (
                <button
                  type="button"
                  onClick={() => setStatusFilter("review")}
                  className={`rounded-full px-2.5 py-0.5 font-medium transition ${
                    statusFilter === "review"
                      ? "bg-[#16171d] text-white"
                      : "text-amber-800 hover:text-amber-950"
                  }`}
                >
                  {formatMessage(t.facts.filterReview, { count: reviewCount })}
                </button>
              )}
            </div>
          )}
        </div>

        {documentId && (
          <div className="mt-3 rounded-2xl border border-white/80 bg-white/75 p-2.5 shadow-2xs">
            <form
              className="flex flex-col gap-2 sm:flex-row sm:items-center"
              onSubmit={(e) => {
                e.preventDefault();
                handleExplain("custom", customTerm);
              }}
            >
              <input
                type="text"
                value={customTerm}
                onChange={(e) => setCustomTerm(e.target.value)}
                placeholder={t.facts.explainPlaceholder}
                aria-label={t.facts.explainAria}
                className="min-w-0 w-full flex-1 rounded-xl border border-slate-200/80 bg-white px-3 py-2 text-xs text-[#16171d] placeholder:text-[#75788a] focus:border-[#7874b8] focus:outline-none sm:py-1.5"
              />
              <button
                type="submit"
                disabled={loadingKey === "custom" || !customTerm.trim()}
                className="inline-flex min-h-[38px] w-full shrink-0 items-center justify-center gap-1.5 rounded-xl bg-[#16171d] px-3.5 py-1.5 text-xs font-semibold text-white transition hover:bg-[#272935] disabled:opacity-50 sm:min-h-[32px] sm:w-auto"
              >
                {loadingKey === "custom" ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <Sparkles className="h-3.5 w-3.5" />
                )}
                {t.facts.explainBtn}
              </button>
            </form>

            {customError && (
              <p role="alert" className="mt-2 text-xs text-rose-700">
                {customError}
              </p>
            )}

            {customResult && (
              <div className="mt-2.5 rounded-xl border border-indigo-100 bg-gradient-to-r from-[#f0f2ff]/90 to-[#fdf3f6]/90 px-3.5 py-2.5 text-xs text-[#1e202b]">
                <p className="font-semibold text-[#16171d]">
                  {formatMessage(t.facts.explainCardTitle, { term: customResult.term })}
                </p>
                <p className="mt-1 leading-relaxed">{customResult.explanation}</p>
                <p className="mt-1.5 text-[11px] text-[#5b5e70]">
                  {t.facts.explainCustomDisclaimer}
                </p>
              </div>
            )}
          </div>
        )}
      </div>

      {facts.length === 0 ? (
        <div className="p-6 text-sm text-[#4e5161]">
          {t.facts.emptyWithDoc}
        </div>
      ) : (
        <div className="space-y-4 p-4">
          {grouped.map((group) => {
            const isCollapsed = Boolean(collapsedGroups[group.id]);
            const isMissingGroup = group.id === "missing";
            return (
              <section
                key={group.id}
                aria-label={group.title}
                className={`rounded-2xl border p-3.5 ${
                  isMissingGroup
                    ? "border-amber-200/70 bg-amber-50/45"
                    : "border-white/80 bg-white/60"
                }`}
              >
                <button
                  type="button"
                  onClick={() => toggleGroup(group.id)}
                  className="flex w-full items-center justify-between gap-2 text-left"
                >
                  <div className="flex items-center gap-2">
                    <span
                      className={`flex h-6 w-6 items-center justify-center rounded-lg ${
                        isMissingGroup
                          ? "bg-amber-100 text-amber-800"
                          : "bg-[#ecebff] text-[#4d5396]"
                      }`}
                    >
                      {group.icon}
                    </span>
                    <h4 className="text-[11px] font-semibold uppercase tracking-wider text-[#4d5060]">
                      {group.title} ({group.items.length})
                    </h4>
                  </div>
                  <ChevronDown
                    className={`h-3.5 w-3.5 text-[#5e6070] transition-transform ${
                      isCollapsed ? "-rotate-90" : ""
                    }`}
                  />
                </button>

                {!isCollapsed && (
                  <ul
                    className={`mt-3 grid gap-2.5 ${
                      group.twoColumns && group.items.length > 1 ? "sm:grid-cols-2" : "grid-cols-1"
                    }`}
                  >
                    {group.items.map((fact) => {
                      const isSelected = fact.id === activeFactId;
                      const badge = formatStatusLabel(fact, t);
                      const rawDisplay = fact.corrected_value ?? fact.extracted_value;
                      const displayValue =
                        rawDisplay && !fact.corrected_value
                          ? cleanMinorOcrTypos(rawDisplay)
                          : rawDisplay;
                      const isEditing = editingId === fact.id;
                      const showQuote =
                        Boolean(fact.supporting_quote) &&
                        cleanMinorOcrTypos(fact.supporting_quote).toLowerCase() !==
                          (displayValue ?? "").trim().toLowerCase();
                      const fieldLabel = formatFieldLabel(fact.field_name, t);

                      return (
                        <li
                          key={fact.id}
                          className={`min-w-0 rounded-xl border p-3 transition-all ${
                            isSelected
                              ? "border-[#8d88cb]/65 bg-gradient-to-br from-[#ecebff]/90 via-white to-[#fceef1]/90 shadow-xs"
                              : "border-white/85 bg-white/85 hover:bg-white"
                          }`}
                        >
                          <button
                            type="button"
                            onClick={() => onSelectFact(fact)}
                            className="w-full min-w-0 text-left"
                          >
                            <div className="flex items-center justify-between gap-2">
                              <span className="truncate text-[10px] font-semibold uppercase tracking-wider text-[#5b5e70]">
                                {fieldLabel}
                              </span>
                              <span
                                className={`inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-full border px-2 py-0.5 text-[10px] font-medium ${
                                  badge.ok
                                    ? "border-emerald-200/80 bg-emerald-50/90 text-emerald-800"
                                    : "border-amber-200/90 bg-amber-50/90 text-amber-900"
                                }`}
                              >
                                {badge.ok ? (
                                  <CheckCircle2 className="h-2.5 w-2.5" />
                                ) : (
                                  <AlertTriangle className="h-2.5 w-2.5" />
                                )}
                                {badge.label}
                              </span>
                            </div>

                            <p className="mt-1 break-words [overflow-wrap:anywhere] text-[13.5px] font-semibold leading-snug text-[#16171d]">
                              {displayValue ?? (
                                <span className="font-normal italic text-[#656878]">
                                  {t.facts.unknownValue}
                                </span>
                              )}
                            </p>

                            {fact.corrected_value && fact.extracted_value !== fact.corrected_value && (
                              <p className="mt-0.5 break-words [overflow-wrap:anywhere] text-[11px] text-[#5e6070]">
                                {formatMessage(t.facts.originalLabel, {
                                  val: fact.extracted_value ?? t.facts.notFoundText,
                                })}
                              </p>
                            )}

                            {showQuote && (
                              <blockquote className="mt-1.5 break-words [overflow-wrap:anywhere] border-l-2 border-[#9398d4]/60 pl-2 text-[11px] leading-relaxed text-[#575a6b]">
                                “{cleanMinorOcrTypos(fact.supporting_quote)}”
                              </blockquote>
                            )}

                            {group.id === "medications" && (
                              <MedicationScheduleBadges
                                text={`${displayValue ?? ""} ${fact.supporting_quote ?? ""}`}
                              />
                            )}

                            {isSelected && fact.bounding_box && fact.bounding_box.length === 4 && (
                              <div className="mt-2 overflow-hidden rounded-xl border border-slate-200/80 bg-white p-1.5">
                                <p className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-[#5b5e70]">
                                  {formatMessage(t.facts.cropHeader, {
                                    page: fact.page_number,
                                  })}
                                </p>
                                <img
                                  src={getCropUrl(
                                    fact.document_id,
                                    fact.page_number,
                                    fact.bounding_box
                                  )}
                                  alt={formatMessage(t.facts.cropAlt, { field: fieldLabel })}
                                  className="max-h-20 w-auto rounded-lg border border-amber-200 object-contain"
                                />
                              </div>
                            )}

                            {fact.candidate_readings && fact.candidate_readings.length > 0 && (
                              <div className="mt-2 rounded-xl border border-slate-200/70 bg-slate-50/80 p-2 text-[11px]">
                                <p className="mb-1 font-semibold text-[#484b5c]">
                                  {formatMessage(t.facts.candidateReadings, {
                                    count: fact.candidate_readings.length,
                                  })}
                                </p>
                                <ul className="space-y-0.5">
                                  {fact.candidate_readings.map((c, idx) => (
                                    <li key={`${c.provider}-${idx}`} className="text-[#2e303d]">
                                      <span className="font-semibold">{c.provider}</span>
                                      {c.elapsed_ms ? ` (${c.elapsed_ms}ms)` : ""}:{" "}
                                      {c.error ? (
                                        <span className="italic text-amber-700">{c.error}</span>
                                      ) : (
                                        <span>“{c.text || t.facts.unreadable}”</span>
                                      )}
                                    </li>
                                  ))}
                                </ul>
                              </div>
                            )}
                          </button>

                          <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-[11px] text-[#5c5f70]">
                            <div className="flex flex-wrap items-center gap-1.5">
                              <button
                                type="button"
                                onClick={() => onSelectFact(fact)}
                                className="inline-flex items-center gap-1 rounded-full bg-slate-100/90 px-2 py-0.5 font-semibold text-[#16171d] transition hover:bg-slate-200/70"
                              >
                                <FileSearch className="h-3 w-3 text-[#5b63a6]" />
                                {formatMessage(t.facts.pageChip, { page: fact.page_number })}
                              </button>
                              {fact.confidence > 0 && (
                                <span>· {Math.round(fact.confidence * 100)}%</span>
                              )}
                            </div>

                            {(onCorrectFact || (documentId && rawDisplay)) && (
                              <div className="flex items-center gap-1">
                                {documentId && rawDisplay && (
                                  <button
                                    type="button"
                                    disabled={loadingKey === fact.id}
                                    onClick={() =>
                                      handleExplain(fact.id, rawDisplay, fact.original_wording)
                                    }
                                    className="inline-flex items-center gap-1 rounded-lg px-1.5 py-0.5 font-medium text-[#4d5396] transition hover:bg-[#ecebff]/70 hover:text-[#16171d] disabled:opacity-50"
                                  >
                                    {loadingKey === fact.id ? (
                                      <Loader2 className="h-3 w-3 animate-spin" />
                                    ) : (
                                      <HelpCircle className="h-3 w-3" />
                                    )}
                                    {t.facts.explainBtn}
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
                                        setDraftValue(rawDisplay ?? "");
                                      }
                                    }}
                                    className="inline-flex items-center gap-1 rounded-lg px-1.5 py-0.5 font-medium text-[#4d5060] transition hover:bg-slate-100 hover:text-[#16171d]"
                                  >
                                    <PencilLine className="h-3 w-3" />
                                    {isEditing
                                      ? t.facts.cancelBtn
                                      : isMissingGroup
                                        ? t.facts.addValueBtn
                                        : t.facts.correctBtn}
                                  </button>
                                )}
                              </div>
                            )}
                          </div>

                          {factExplanations[fact.id] && (
                            <div className="mt-2 rounded-xl border border-indigo-100 bg-gradient-to-r from-[#f0f2ff]/90 to-[#fdf3f6]/90 px-3 py-2 text-xs text-[#1e202b]">
                              <p className="font-semibold text-[#16171d]">
                                {t.facts.explainGenericTitle}
                              </p>
                              <p className="mt-0.5 leading-relaxed">
                                {factExplanations[fact.id].explanation}
                              </p>
                              <p className="mt-1 text-[11px] text-[#5b5e70]">
                                {t.facts.explainFactDisclaimer}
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
                                aria-label={formatMessage(t.facts.correctedAria, {
                                  field: fieldLabel,
                                })}
                                value={draftValue}
                                onChange={(e) => setDraftValue(e.target.value)}
                                className="min-w-[140px] flex-1 rounded-xl border border-slate-300/80 bg-white px-2.5 py-1 text-xs text-[#16171d] focus:border-[#7874b8] focus:outline-none"
                              />
                              <button
                                type="submit"
                                disabled={isSavingCorrection || !draftValue.trim()}
                                className="rounded-xl bg-[#16171d] px-3 py-1 text-xs font-semibold text-white transition hover:bg-[#272935] disabled:opacity-50"
                              >
                                {t.facts.saveBtn}
                              </button>
                            </form>
                          )}

                          {fact.correction_history && fact.correction_history.length > 0 && (
                            <p className="mt-1 text-[10px] text-[#5c5e6f]">
                              {formatMessage(t.facts.editedLine, {
                                count: fact.correction_history.length,
                                unit:
                                  fact.correction_history.length === 1
                                    ? t.facts.timeSingular
                                    : t.facts.timePlural,
                                by: fact.corrected_by ?? t.facts.reviewerFallback,
                              })}
                            </p>
                          )}
                        </li>
                      );
                    })}
                  </ul>
                )}
              </section>
            );
          })}
        </div>
      )}
    </div>
  );
}
