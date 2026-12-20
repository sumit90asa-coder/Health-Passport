import { AlertTriangle, CheckCircle2, Clock, Loader2, XCircle } from "lucide-react";
import type { DocumentType, ProcessingStatus } from "../types/document";
import { getStoredLanguage, useI18n } from "../i18n/LanguageContext";
import { MESSAGES } from "../i18n/translations";

const STATUS_BADGE_CLASSES: Record<ProcessingStatus, string> = {
  uploaded: "border-slate-200/80 bg-white/80 text-[#474a59]",
  validating: "border-indigo-200/80 bg-indigo-50/85 text-indigo-800",
  extracting: "border-indigo-200/80 bg-indigo-50/85 text-indigo-800",
  classifying: "border-indigo-200/80 bg-indigo-50/85 text-indigo-800",
  reviewing: "border-amber-200/90 bg-amber-50/90 text-amber-900",
  completed: "border-emerald-200/80 bg-emerald-50/85 text-emerald-800",
  failed: "border-rose-200/90 bg-rose-50/90 text-rose-800",
};

export function formatDocType(
  docType: DocumentType,
  docTypes?: Record<DocumentType, string>
): string {
  const map = docTypes ?? MESSAGES[getStoredLanguage()].status.docTypes;
  return map[docType] ?? map.unknown;
}

export function StatusBadge({ status }: { status: ProcessingStatus }) {
  const { t } = useI18n();
  const className = STATUS_BADGE_CLASSES[status] ?? STATUS_BADGE_CLASSES.uploaded;
  const label = t.status[status] ?? t.status.uploaded;
  return (
    <span
      className={`inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full border px-2.5 py-0.5 text-[11px] font-medium backdrop-blur-sm ${className}`}
    >
      {status === "completed" && <CheckCircle2 className="h-3 w-3" />}
      {status === "reviewing" && <AlertTriangle className="h-3 w-3" />}
      {status === "failed" && <XCircle className="h-3 w-3" />}
      {status === "uploaded" && <Clock className="h-3 w-3" />}
      {["validating", "extracting", "classifying"].includes(status) && (
        <Loader2 className="h-3 w-3 animate-spin" />
      )}
      {label}
    </span>
  );
}
