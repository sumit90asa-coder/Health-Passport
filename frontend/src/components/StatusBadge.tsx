import { AlertTriangle, CheckCircle2, Clock, Loader2, XCircle } from "lucide-react";
import type { DocumentType, ProcessingStatus } from "../types/document";

const STATUS_STYLES: Record<ProcessingStatus, { label: string; className: string }> = {
  uploaded: { label: "Uploaded", className: "bg-slate-100 text-slate-700 border-slate-200" },
  validating: { label: "Validating", className: "bg-sky-50 text-sky-700 border-sky-200" },
  extracting: { label: "Extracting", className: "bg-sky-50 text-sky-700 border-sky-200" },
  classifying: { label: "Classifying", className: "bg-sky-50 text-sky-700 border-sky-200" },
  reviewing: { label: "Needs review", className: "bg-amber-50 text-amber-800 border-amber-200" },
  completed: { label: "Completed", className: "bg-health-50 text-health-700 border-health-100" },
  failed: { label: "Failed", className: "bg-rose-50 text-rose-700 border-rose-200" },
};

const DOC_TYPE_LABELS: Record<DocumentType, string> = {
  prescription: "Prescription",
  lab_report: "Lab Report",
  discharge_summary: "Discharge Summary",
  unknown: "Unclassified",
};

export function formatDocType(docType: DocumentType): string {
  return DOC_TYPE_LABELS[docType] ?? "Unclassified";
}

export function StatusBadge({ status }: { status: ProcessingStatus }) {
  const config = STATUS_STYLES[status] ?? STATUS_STYLES.uploaded;
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium ${config.className}`}
    >
      {status === "completed" && <CheckCircle2 className="h-3.5 w-3.5" />}
      {status === "reviewing" && <AlertTriangle className="h-3.5 w-3.5" />}
      {status === "failed" && <XCircle className="h-3.5 w-3.5" />}
      {status === "uploaded" && <Clock className="h-3.5 w-3.5" />}
      {["validating", "extracting", "classifying"].includes(status) && (
        <Loader2 className="h-3.5 w-3.5 animate-spin" />
      )}
      {config.label}
    </span>
  );
}
