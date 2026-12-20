import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { AlertCircle, ExternalLink, FileText, Lock } from "lucide-react";
import { DocumentDetailView } from "../features/documents/DocumentDetail";
import { useSharedLink, useSharedWithMe } from "../hooks/useDocuments";
import { getCurrentUserEmail } from "../lib/api";

export function SharedViewPage() {
  const { token } = useParams<{ token?: string }>();
  const sharedListQuery = useSharedWithMe();
  const linkQuery = useSharedLink(token);
  const [selectedDocId, setSelectedDocId] = useState<string | undefined>(undefined);

  useEffect(() => {
    const firstId = linkQuery.data?.documents[0]?.id;
    setSelectedDocId(firstId);
  }, [linkQuery.data?.grant_id]);

  if (token) {
    if (linkQuery.isLoading) {
      return (
        <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-600">
          Verifying share link access...
        </div>
      );
    }

    if (linkQuery.isError || !linkQuery.data) {
      const message =
        linkQuery.error instanceof Error
          ? linkQuery.error.message
          : "Access denied or link expired.";
      return (
        <div
          role="alert"
          className="rounded-xl border border-rose-200 bg-rose-50 p-6 text-sm text-rose-800"
        >
          <div className="flex items-center gap-2 font-semibold">
            <Lock className="h-4 w-4" />
            <span>Access blocked</span>
          </div>
          <p className="mt-1">{message}</p>
          <p className="mt-2 text-xs text-rose-700">
            Currently acting as <span className="font-medium">{getCurrentUserEmail()}</span>.
          </p>
        </div>
      );
    }

    const activeDoc =
      linkQuery.data.documents.find((d) => d.id === selectedDocId) ??
      linkQuery.data.documents[0];

    return (
      <div className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-health-100 bg-health-50 px-5 py-3.5 text-xs text-health-900">
          <div>
            <p className="font-semibold">
              Records shared with you by {linkQuery.data.owner_name}
            </p>
            <p className="mt-0.5 text-health-800">
              Partial history · Authorized for {linkQuery.data.recipient_email} until{" "}
              {new Date(linkQuery.data.expires_at).toLocaleString()}
            </p>
          </div>
          <Link
            to="/shared"
            className="rounded-md border border-health-200 bg-white px-3 py-1.5 font-medium text-health-800 hover:bg-health-100/50"
          >
            All shared records
          </Link>
        </div>

        {linkQuery.data.documents.length > 1 && (
          <div className="flex flex-wrap gap-2">
            {linkQuery.data.documents.map((doc) => (
              <button
                key={doc.id}
                type="button"
                onClick={() => setSelectedDocId(doc.id)}
                className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium ${
                  activeDoc?.id === doc.id
                    ? "border-health-600 bg-health-600 text-white"
                    : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                }`}
              >
                <FileText className="h-3.5 w-3.5" />
                {doc.original_filename}
              </button>
            ))}
          </div>
        )}

        {activeDoc && <DocumentDetailView document={activeDoc} shareToken={token} />}
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
        <h2 className="text-base font-semibold text-slate-900">Records shared with you</h2>
        <p className="mt-1 text-xs text-slate-500">
          Showing active, non-expired records shared with{" "}
          <span className="font-medium text-slate-800">{getCurrentUserEmail()}</span>. This may
          be a partial history.
        </p>
      </div>

      {sharedListQuery.isLoading && (
        <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-600">
          Loading shared records...
        </div>
      )}

      {sharedListQuery.isError && (
        <div
          role="alert"
          className="flex items-center gap-2 rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800"
        >
          <AlertCircle className="h-4 w-4" />
          <span>Could not load shared records.</span>
        </div>
      )}

      {!sharedListQuery.isLoading && (sharedListQuery.data?.length ?? 0) === 0 && (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center text-sm text-slate-500">
          No active records are shared with {getCurrentUserEmail()}.
        </div>
      )}

      <ul className="space-y-3">
        {(sharedListQuery.data ?? []).map((item) => (
          <li
            key={item.grant_id}
            className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-xs"
          >
            <div>
              <p className="text-sm font-semibold text-slate-900">
                Shared by {item.owner_name} ({item.owner_email})
              </p>
              <p className="mt-0.5 text-xs text-slate-600">
                {item.document_names.join(", ")} · Expires{" "}
                {new Date(item.expires_at).toLocaleString()}
              </p>
            </div>
            <Link
              to={`/shared/${item.token}`}
              className="inline-flex items-center gap-1.5 rounded-lg bg-health-600 px-3.5 py-2 text-xs font-medium text-white hover:bg-health-700"
            >
              Open shared records
              <ExternalLink className="h-3.5 w-3.5" />
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}
