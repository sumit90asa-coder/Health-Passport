import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowUpRight,
  Calendar,
  CheckCircle2,
  Copy,
  FileText,
} from "lucide-react";
import { formatDocType } from "../components/StatusBadge";
import { AuraSelect, type AuraSelectOption } from "../components/AuraSelect";
import { getAuthCacheKey } from "../lib/api";
import { timelineApi } from "../lib/timelineApi";
import { useI18n } from "../i18n/LanguageContext";
import { formatMessage, type Messages } from "../i18n/translations";
import type { TimelineEvent, TimelineFilters } from "../types/timeline";

function formatShortDate(iso: string | null, locale: string, unknownLabel: string): string {
  if (!iso) return unknownLabel;
  const d = new Date(iso.includes("T") ? iso : `${iso}T00:00:00`);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString(locale, { year: "numeric", month: "short", day: "numeric" });
}

function formatDateType(dateType: string): string {
  return dateType
    .split("_")
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}

function TimelineCard({
  event,
  onSaveDate,
  isSaving,
  t,
  locale,
}: {
  event: TimelineEvent;
  onSaveDate: (id: string, correctedDate: string) => void;
  isSaving: boolean;
  t: Messages;
  locale: string;
}) {
  const [editing, setEditing] = useState(false);
  const [draftDate, setDraftDate] = useState(event.corrected_date ?? event.clinical_event_date ?? "");
  const pageNum = event.source_page_number ?? 1;
  const sourceLink = `/?doc=${encodeURIComponent(event.document_id)}&page=${pageNum}`;

  return (
    <article className="glass-panel rounded-[24px] p-5 transition hover:shadow-[0_22px_50px_-22px_rgba(42,34,78,0.2)]">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-[15px] font-semibold tracking-tight text-[#16171d]">
              {event.event_title}
            </h3>
            <span className="rounded-full border border-white/80 bg-white/80 px-2.5 py-0.5 text-[11px] font-medium text-[#474a59]">
              {formatDocType(event.document_type, t.status.docTypes)}
            </span>
            {event.is_duplicate_candidate && (
              <span className="inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-full border border-amber-200/90 bg-amber-50/90 px-2.5 py-0.5 text-[11px] font-medium text-amber-900">
                <Copy className="h-3 w-3" />
                {t.timeline.possibleDuplicate}
              </span>
            )}
          </div>
          <p className="mt-1.5 break-words [overflow-wrap:anywhere] text-sm leading-relaxed text-[#383a47]">{event.event_description}</p>
        </div>

        <span
          className={`inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${
            event.date_review_status === "verified" || event.date_review_status === "corrected"
              ? "border-emerald-200/80 bg-emerald-50/90 text-emerald-800"
              : "border-amber-200/90 bg-amber-50/90 text-amber-900"
          }`}
        >
          {event.date_review_status === "needs_review" ? (
            <AlertTriangle className="h-3 w-3" />
          ) : (
            <CheckCircle2 className="h-3 w-3" />
          )}
          {event.date_review_status === "corrected"
            ? t.timeline.badgeCorrected
            : event.date_review_status === "verified"
              ? t.timeline.badgeVerified
              : t.timeline.badgeNeedsReview}
        </span>
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1.5 text-xs text-[#545768]">
        <span className="rounded-full bg-white/70 px-2.5 py-0.5">
          {t.timeline.typeChip}{" "}
          <strong className="font-semibold text-[#16171d]">{formatDateType(event.date_type)}</strong>
        </span>
        {event.original_date_text && (
          <span className="rounded-full bg-white/70 px-2.5 py-0.5">
            {formatMessage(t.timeline.originalDateText, { text: event.original_date_text })}
          </span>
        )}
        {event.corrected_date && (
          <span className="rounded-full bg-emerald-50/80 px-2.5 py-0.5 text-emerald-900">
            {formatMessage(t.timeline.correctedTo, {
              date: formatShortDate(event.corrected_date, locale, t.timeline.unknownDate),
            })}
          </span>
        )}
        <span className="rounded-full bg-white/70 px-2.5 py-0.5">
          {formatMessage(t.timeline.uploaded, {
            date: formatShortDate(event.upload_date, locale, t.timeline.unknownDate),
          })}
        </span>
      </div>

      <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-white/60 pt-3">
        <Link
          to={sourceLink}
          className="inline-flex items-center gap-1.5 rounded-xl bg-white/85 px-3 py-1.5 text-xs font-semibold text-[#16171d] shadow-2xs transition hover:bg-white"
        >
          <FileText className="h-3.5 w-3.5 text-[#5b63a6]" />
          {formatMessage(t.timeline.openPageLink, {
            name: event.original_filename,
            page: pageNum,
          })}
          <ArrowUpRight className="h-3 w-3 text-[#656878]" />
        </Link>

        <button
          type="button"
          onClick={() => setEditing((v) => !v)}
          className="rounded-xl px-2.5 py-1.5 text-xs font-medium text-[#4d5060] transition hover:bg-white/80 hover:text-[#16171d]"
        >
          {editing ? t.timeline.cancelReview : t.timeline.reviewDateBtn}
        </button>
      </div>

      {editing && (
        <form
          className="mt-3 flex flex-wrap items-end gap-3 rounded-2xl border border-white/80 bg-white/75 p-3.5"
          onSubmit={(e) => {
            e.preventDefault();
            if (!draftDate) return;
            onSaveDate(event.id, draftDate);
            setEditing(false);
          }}
        >
          <label className="text-xs font-semibold text-[#2e303d]">
            {t.timeline.verifiedDateLabel}
            <input
              type="date"
              required
              value={draftDate}
              onChange={(e) => setDraftDate(e.target.value)}
              className="mt-1 block rounded-xl border border-slate-300/80 bg-white px-3 py-1.5 text-xs text-[#16171d] focus:border-[#7874b8] focus:outline-none"
            />
          </label>
          <button
            type="submit"
            disabled={isSaving || !draftDate}
            className="rounded-xl bg-[#16171d] px-4 py-2 text-xs font-semibold text-white transition hover:bg-[#272935] disabled:opacity-50"
          >
            {t.timeline.saveDateBtn}
          </button>
        </form>
      )}
    </article>
  );
}

export function TimelinePage() {
  const { t, locale } = useI18n();
  const queryClient = useQueryClient();
  const [filters, setFilters] = useState<TimelineFilters>({});
  const authKey = getAuthCacheKey();

  const docTypeOptions = useMemo<AuraSelectOption[]>(
    () => [
      { value: "", label: t.timeline.allDocTypes },
      { value: "prescription", label: t.status.docTypes.prescription },
      { value: "lab_report", label: t.status.docTypes.lab_report },
      { value: "discharge_summary", label: t.status.docTypes.discharge_summary },
    ],
    [t]
  );

  const reviewStatusOptions = useMemo<AuraSelectOption[]>(
    () => [
      { value: "", label: t.timeline.allStatuses },
      { value: "verified", label: t.timeline.dateVerified },
      { value: "needs_review", label: t.timeline.dateNeedsReview },
      { value: "corrected", label: t.timeline.dateCorrected },
    ],
    [t]
  );

  const timelineQuery = useQuery({
    queryKey: ["timeline", authKey, filters],
    queryFn: () => timelineApi.list(filters),
  });

  const reviewMutation = useMutation({
    mutationFn: ({ id, date }: { id: string; date: string }) =>
      timelineApi.reviewDate(id, date),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["timeline"] });
    },
  });

  const dated = timelineQuery.data?.dated_events ?? [];
  const needsReview = timelineQuery.data?.needs_review_events ?? [];

  // Group dated events by effective clinical date preserving server sort order.
  const groups: Array<{ dateKey: string; events: TimelineEvent[] }> = [];
  for (const ev of dated) {
    const key = ev.effective_date ?? "unknown";
    const last = groups[groups.length - 1];
    if (last && last.dateKey === key) {
      last.events.push(ev);
    } else {
      groups.push({ dateKey: key, events: [ev] });
    }
  }

  const hasActiveFilters = Boolean(
    filters.document_type || filters.review_status || filters.date_from || filters.date_to
  );

  return (
    <div className="space-y-6">
      {/* Compact atmospheric banner */}
      <section className="aura-hero-surface relative z-20 rounded-[24px] border border-white/55 px-4 py-5 shadow-[0_20px_56px_-26px_rgba(40,32,76,0.3)] sm:rounded-[30px] sm:px-8 sm:py-7">
        <div className="pointer-events-none absolute inset-0 overflow-hidden rounded-[24px] sm:rounded-[30px]">
          <div className="aura-grain absolute inset-0 opacity-40" />
          <div
            aria-hidden="true"
            className="animate-aura-glow absolute -right-12 -top-12 h-60 w-60 rounded-full bg-gradient-to-br from-[#fde08d]/70 via-[#fb923c]/50 to-[#9db4f2]/60 blur-3xl"
          />
        </div>

        <div className="relative z-10 flex flex-col justify-between gap-5 lg:flex-row lg:items-end">
          <div className="max-w-xl">
            <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-white/80">
              {t.timeline.eyebrow}
            </p>
            <h2 className="mt-1.5 text-3xl font-medium tracking-[-0.04em] text-white sm:text-4xl">
              {t.timeline.heading}
            </h2>
            <p className="mt-2 text-xs leading-relaxed text-white/90 sm:text-sm">
              {t.timeline.subtitle}
            </p>
          </div>

          <div className="grid grid-cols-1 gap-2 rounded-2xl border border-white/45 bg-white/25 p-2.5 backdrop-blur-xl sm:grid-cols-2">
            <AuraSelect
              ariaLabel={t.timeline.filterDocTypeAria}
              value={filters.document_type ?? ""}
              options={docTypeOptions}
              onChange={(val) =>
                setFilters((f) => ({ ...f, document_type: val || undefined }))
              }
              className="min-w-[170px]"
            />

            <AuraSelect
              ariaLabel={t.timeline.filterReviewStatusAria}
              value={filters.review_status ?? ""}
              options={reviewStatusOptions}
              onChange={(val) =>
                setFilters((f) => ({ ...f, review_status: val || undefined }))
              }
              menuAlign="right"
              className="min-w-[155px]"
            />

            <label className="flex items-center gap-1.5 rounded-xl border border-white/75 bg-white/90 px-2.5 py-1 text-xs text-[#545768]">
              <span className="text-[11px] font-medium">{t.timeline.from}</span>
              <input
                type="date"
                aria-label={t.timeline.filterFromAria}
                value={filters.date_from ?? ""}
                onChange={(e) =>
                  setFilters((f) => ({ ...f, date_from: e.target.value || undefined }))
                }
                className="bg-transparent py-0.5 text-xs font-medium text-[#16171d] focus:outline-none"
              />
            </label>

            <div className="flex items-center gap-2">
              <label className="flex w-full items-center gap-1.5 rounded-xl border border-white/75 bg-white/90 px-2.5 py-1 text-xs text-[#545768]">
                <span className="text-[11px] font-medium">{t.timeline.to}</span>
                <input
                  type="date"
                  aria-label={t.timeline.filterToAria}
                  value={filters.date_to ?? ""}
                  onChange={(e) =>
                    setFilters((f) => ({ ...f, date_to: e.target.value || undefined }))
                  }
                  className="w-full bg-transparent py-0.5 text-xs font-medium text-[#16171d] focus:outline-none"
                />
              </label>

              {hasActiveFilters && (
                <button
                  type="button"
                  onClick={() => setFilters({})}
                  className="shrink-0 rounded-xl bg-[#16171d] px-3 py-1.5 text-xs font-medium text-white transition hover:bg-[#272935]"
                >
                  {t.timeline.reset}
                </button>
              )}
            </div>
          </div>
        </div>
      </section>

      {timelineQuery.isLoading && (
        <div className="glass-panel rounded-[28px] p-6 text-sm text-[#4e5161]">
          <div className="flex items-center gap-3">
            <div className="h-2.5 w-2.5 animate-pulse rounded-full bg-[#8a86ca]" />
            {t.timeline.loading}
          </div>
        </div>
      )}

      {timelineQuery.isError && (
        <div
          role="alert"
          className="glass-panel rounded-[28px] border-rose-200/80 bg-rose-50/85 p-6 text-sm text-rose-900"
        >
          {t.timeline.error}
        </div>
      )}

      {!timelineQuery.isLoading &&
        !timelineQuery.isError &&
        dated.length === 0 &&
        needsReview.length === 0 && (
          <div className="glass-panel rounded-[28px] border-dashed border-white/80 p-10 text-center">
            <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-gradient-to-br from-[#e7e6fa] via-[#f6e8ee] to-[#fbeee0] text-[#555992]">
              <Calendar className="h-6 w-6" />
            </div>
            <h3 className="mt-3.5 text-base font-semibold text-[#16171d]">
              {t.timeline.emptyTitle}
            </h3>
            <p className="mt-1.5 text-xs text-[#585b6c]">
              {t.timeline.emptyPrefix}
              <Link to="/" className="font-semibold text-[#16171d] underline decoration-[#8a86ca]">
                {t.nav.documents}
              </Link>
              {t.timeline.emptySuffix}
            </p>
          </div>
        )}

      {needsReview.length > 0 && (
        <section
          aria-label={t.timeline.badgeNeedsReview}
          className="rounded-[28px] border border-amber-200/75 bg-amber-50/60 p-5 backdrop-blur-xl"
        >
          <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-amber-950">
            <AlertTriangle className="h-4 w-4 text-amber-600" />
            {formatMessage(t.timeline.needsReviewHeading, { count: needsReview.length })}
          </h3>
          <div className="space-y-3">
            {needsReview.map((ev) => (
              <TimelineCard
                key={ev.id}
                event={ev}
                t={t}
                locale={locale}
                isSaving={reviewMutation.isPending}
                onSaveDate={(id, date) => reviewMutation.mutate({ id, date })}
              />
            ))}
          </div>
        </section>
      )}

      {groups.length > 0 && (
        <section aria-label={t.timeline.chronologicalAria} className="space-y-6 pl-1">
          {groups.map((group) => (
            <div
              key={group.dateKey}
              className="relative border-l-2 border-[#b7b1df] pl-4 sm:pl-6"
            >
              <div className="absolute -left-[9px] top-1.5 h-4 w-4 rounded-full border-2 border-white bg-gradient-to-tr from-[#7e8ce0] via-[#d789a8] to-[#fde08d] shadow-xs" />
              <h3 className="mb-3 inline-flex items-center rounded-full border border-white/75 bg-white/80 px-3.5 py-1 text-xs font-semibold tracking-tight text-[#16171d] shadow-2xs backdrop-blur-md">
                {formatShortDate(group.dateKey, locale, t.timeline.unknownDate)}
              </h3>
              <div className="space-y-3">
                {group.events.map((ev) => (
                  <TimelineCard
                    key={ev.id}
                    event={ev}
                    t={t}
                    locale={locale}
                    isSaving={reviewMutation.isPending}
                    onSaveDate={(id, date) => reviewMutation.mutate({ id, date })}
                  />
                ))}
              </div>
            </div>
          ))}
        </section>
      )}
    </div>
  );
}
