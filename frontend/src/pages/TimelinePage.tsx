import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Calendar, CheckCircle2, Copy, FileText } from "lucide-react";
import { formatDocType } from "../components/StatusBadge";
import { getCurrentUserEmail } from "../lib/api";
import { timelineApi } from "../lib/timelineApi";
import type { TimelineEvent, TimelineFilters } from "../types/timeline";

function formatShortDate(iso: string | null): string {
  if (!iso) return "Unknown date";
  const d = new Date(iso.includes("T") ? iso : `${iso}T00:00:00`);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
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
}: {
  event: TimelineEvent;
  onSaveDate: (id: string, correctedDate: string) => void;
  isSaving: boolean;
}) {
  const [editing, setEditing] = useState(false);
  const [draftDate, setDraftDate] = useState(event.corrected_date ?? event.clinical_event_date ?? "");
  const pageNum = event.source_page_number ?? 1;
  const sourceLink = `/?doc=${encodeURIComponent(event.document_id)}&page=${pageNum}`;

  return (
    <article className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-sm font-semibold text-slate-900">{event.event_title}</h3>
            <span className="rounded-full border border-slate-200 bg-slate-50 px-2 py-0.5 text-[11px] font-medium text-slate-600">
              {formatDocType(event.document_type)}
            </span>
            {event.is_duplicate_candidate && (
              <span className="inline-flex items-center gap-1 rounded-full border border-amber-200 bg-amber-50 px-2 py-0.5 text-[11px] font-medium text-amber-800">
                <Copy className="h-3 w-3" />
                Possible duplicate
              </span>
            )}
          </div>
          <p className="mt-1 text-sm text-slate-700">{event.event_description}</p>
        </div>

        <span
          className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${
            event.date_review_status === "verified" || event.date_review_status === "corrected"
              ? "border-health-100 bg-health-50 text-health-700"
              : "border-amber-200 bg-amber-50 text-amber-800"
          }`}
        >
          {event.date_review_status === "needs_review" ? (
            <AlertTriangle className="h-3 w-3" />
          ) : (
            <CheckCircle2 className="h-3 w-3" />
          )}
          {event.date_review_status === "corrected"
            ? "Date corrected"
            : event.date_review_status === "verified"
              ? "Date verified"
              : "Date needs review"}
        </span>
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-500">
        <span>
          Type: <strong className="font-medium text-slate-700">{formatDateType(event.date_type)}</strong>
        </span>
        {event.original_date_text && (
          <span>Original text: “{event.original_date_text}”</span>
        )}
        {event.corrected_date && (
          <span>Corrected to: {formatShortDate(event.corrected_date)}</span>
        )}
        <span>Uploaded: {formatShortDate(event.upload_date)}</span>
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-3 border-t border-slate-100 pt-3">
        <Link
          to={sourceLink}
          className="inline-flex items-center gap-1.5 text-xs font-medium text-health-700 hover:underline"
        >
          <FileText className="h-3.5 w-3.5" />
          Open {event.original_filename} (page {pageNum})
        </Link>

        <button
          type="button"
          onClick={() => setEditing((v) => !v)}
          className="text-xs font-medium text-slate-600 hover:text-slate-900"
        >
          {editing ? "Cancel review" : "Review / correct date"}
        </button>
      </div>

      {editing && (
        <form
          className="mt-3 flex flex-wrap items-end gap-2 rounded-lg border border-slate-200 bg-slate-50 p-3"
          onSubmit={(e) => {
            e.preventDefault();
            if (!draftDate) return;
            onSaveDate(event.id, draftDate);
            setEditing(false);
          }}
        >
          <label className="text-xs font-medium text-slate-700">
            Verified clinical date
            <input
              type="date"
              required
              value={draftDate}
              onChange={(e) => setDraftDate(e.target.value)}
              className="mt-1 block rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900"
            />
          </label>
          <button
            type="submit"
            disabled={isSaving || !draftDate}
            className="rounded-md bg-health-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-health-700 disabled:opacity-50"
          >
            Save corrected date
          </button>
        </form>
      )}
    </article>
  );
}

export function TimelinePage() {
  const queryClient = useQueryClient();
  const [filters, setFilters] = useState<TimelineFilters>({});
  const userEmail = getCurrentUserEmail();

  const timelineQuery = useQuery({
    queryKey: ["timeline", userEmail, filters],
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

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h2 className="text-lg font-semibold text-slate-900">Medical Timeline</h2>
          <p className="mt-0.5 text-sm text-slate-600">
            Ordered by documented clinical event date — upload dates are shown separately.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Filter by document type"
            value={filters.document_type ?? ""}
            onChange={(e) =>
              setFilters((f) => ({ ...f, document_type: e.target.value || undefined }))
            }
            className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-700"
          >
            <option value="">All document types</option>
            <option value="prescription">Prescription</option>
            <option value="lab_report">Lab Report</option>
            <option value="discharge_summary">Discharge Summary</option>
          </select>

          <select
            aria-label="Filter by review status"
            value={filters.review_status ?? ""}
            onChange={(e) =>
              setFilters((f) => ({ ...f, review_status: e.target.value || undefined }))
            }
            className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-700"
          >
            <option value="">All statuses</option>
            <option value="verified">Date verified</option>
            <option value="needs_review">Needs review</option>
            <option value="corrected">Date corrected</option>
          </select>
        </div>
      </div>

      {timelineQuery.isLoading && (
        <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-600">
          Loading medical timeline...
        </div>
      )}

      {timelineQuery.isError && (
        <div
          role="alert"
          className="rounded-xl border border-rose-200 bg-rose-50 p-6 text-sm text-rose-800"
        >
          Could not load timeline events from the backend API.
        </div>
      )}

      {!timelineQuery.isLoading &&
        !timelineQuery.isError &&
        dated.length === 0 &&
        needsReview.length === 0 && (
          <div className="rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center">
            <Calendar className="mx-auto h-9 w-9 text-slate-300" />
            <h3 className="mt-3 text-sm font-medium text-slate-900">No timeline events yet</h3>
            <p className="mt-1 text-xs text-slate-500">
              Upload a prescription, lab report, or discharge summary on the{" "}
              <Link to="/" className="font-medium text-health-700 hover:underline">
                Documents
              </Link>{" "}
              page to build your timeline.
            </p>
          </div>
        )}

      {needsReview.length > 0 && (
        <section aria-label="Date needs review" className="space-y-3">
          <h3 className="flex items-center gap-2 text-sm font-semibold text-amber-900">
            <AlertTriangle className="h-4 w-4 text-amber-600" />
            Date needs review ({needsReview.length})
          </h3>
          <div className="space-y-3">
            {needsReview.map((ev) => (
              <TimelineCard
                key={ev.id}
                event={ev}
                isSaving={reviewMutation.isPending}
                onSaveDate={(id, date) => reviewMutation.mutate({ id, date })}
              />
            ))}
          </div>
        </section>
      )}

      {groups.length > 0 && (
        <section aria-label="Chronological events" className="space-y-5">
          {groups.map((group) => (
            <div key={group.dateKey} className="relative border-l-2 border-health-100 pl-5">
              <div className="absolute -left-[7px] top-1 h-3 w-3 rounded-full border-2 border-white bg-health-600" />
              <h3 className="mb-2 text-sm font-semibold text-slate-900">
                {formatShortDate(group.dateKey)}
              </h3>
              <div className="space-y-3">
                {group.events.map((ev) => (
                  <TimelineCard
                    key={ev.id}
                    event={ev}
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
