import { useState } from "react";
import { Check, Copy, Link2, ShieldOff, Share2 } from "lucide-react";
import type { DocumentSummary } from "../../types/document";
import {
  useCreateShareGrant,
  useRevokeShareGrant,
  useShareGrants,
} from "../../hooks/useDocuments";

export function SharePanel({ documents }: { documents: DocumentSummary[] }) {
  const [open, setOpen] = useState(false);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [recipientEmail, setRecipientEmail] = useState("dr.rao@clinic.example");
  const [expiresInHours, setExpiresInHours] = useState(24);
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const grantsQuery = useShareGrants();
  const createGrant = useCreateShareGrant();
  const revokeGrant = useRevokeShareGrant();

  const toggleDoc = (id: string) => {
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    );
  };

  const handleCopy = async (grantId: string, token: string) => {
    const url = `${window.location.origin}/shared/${token}`;
    try {
      await navigator.clipboard.writeText(url);
      setCopiedId(grantId);
      setTimeout(() => setCopiedId(null), 2000);
    } catch {
      window.prompt("Copy this share link:", url);
    }
  };

  const handleCreate = () => {
    if (!selectedIds.length || !recipientEmail.trim()) return;
    createGrant.mutate(
      {
        recipient_email: recipientEmail.trim(),
        document_ids: selectedIds,
        expires_in_hours: expiresInHours,
      },
      {
        onSuccess: () => setSelectedIds([]),
      }
    );
  };

  const activeGrants = (grantsQuery.data ?? []).filter((g) => g.is_active);
  const expiryLabel =
    expiresInHours === 1
      ? "1 hour"
      : expiresInHours === 24
        ? "24 hours"
        : "7 days";

  return (
    <section
      aria-label="Share records"
      className="rounded-xl border border-slate-200 bg-white shadow-xs"
    >
      <div className="flex flex-wrap items-center justify-between gap-3 px-5 py-3.5">
        <div className="flex items-center gap-2.5">
          <Share2 className="h-4 w-4 text-health-700" />
          <div>
            <h2 className="text-sm font-semibold text-slate-900">
              Selective access &amp; sharing links
            </h2>
            <p className="text-xs text-slate-500">
              {activeGrants.length} active share link{activeGrants.length === 1 ? "" : "s"} ·
              Time-limited &amp; revocable anytime
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => setOpen((v) => !v)}
          className="inline-flex min-h-[36px] items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-800 hover:bg-slate-50"
        >
          <Link2 className="h-3.5 w-3.5" />
          {open ? "Hide sharing" : "Share records"}
        </button>
      </div>

      {open && (
        <div className="space-y-4 border-t border-slate-200 p-5">
          {documents.length === 0 ? (
            <p className="text-xs text-slate-500">
              Upload at least one document before creating a share link.
            </p>
          ) : (
            <div className="grid gap-4 lg:grid-cols-2">
              <div>
                <p className="mb-2 text-xs font-medium text-slate-700">
                  1. Choose records to share
                </p>
                <div className="max-h-44 space-y-1.5 overflow-y-auto rounded-lg border border-slate-200 p-2.5">
                  {documents.map((doc) => (
                    <label
                      key={doc.id}
                      className="flex cursor-pointer items-center gap-2 rounded px-2 py-1 text-xs text-slate-800 hover:bg-slate-50"
                    >
                      <input
                        type="checkbox"
                        checked={selectedIds.includes(doc.id)}
                        onChange={() => toggleDoc(doc.id)}
                        className="h-4 w-4 rounded border-slate-300 text-health-600"
                      />
                      <span className="truncate font-medium">{doc.original_filename}</span>
                      <span className="ml-auto text-slate-400">{doc.document_type}</span>
                    </label>
                  ))}
                </div>
              </div>

              <div className="space-y-3">
                <div>
                  <label
                    htmlFor="share-recipient-email"
                    className="mb-1 block text-xs font-medium text-slate-700"
                  >
                    2. Authorized recipient email
                  </label>
                  <input
                    id="share-recipient-email"
                    type="email"
                    value={recipientEmail}
                    onChange={(e) => setRecipientEmail(e.target.value)}
                    placeholder="dr.rao@clinic.example"
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs text-slate-900 focus:border-health-600 focus:outline-none"
                  />
                </div>

                <div>
                  <label
                    htmlFor="share-expiry"
                    className="mb-1 block text-xs font-medium text-slate-700"
                  >
                    3. Link expiry
                  </label>
                  <select
                    id="share-expiry"
                    value={expiresInHours}
                    onChange={(e) => setExpiresInHours(Number(e.target.value))}
                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs text-slate-900"
                  >
                    <option value={1}>1 hour</option>
                    <option value={24}>24 hours</option>
                    <option value={168}>7 days</option>
                  </select>
                </div>

                <div className="rounded-lg bg-slate-50 px-3 py-2 text-xs text-slate-700">
                  {selectedIds.length > 0 && recipientEmail.trim()
                    ? `${recipientEmail.trim()} will be able to view ${selectedIds.length} selected record(s) for ${expiryLabel}.`
                    : "Select at least one record and enter a recipient email."}
                </div>

                {createGrant.isError && (
                  <p role="alert" className="text-xs text-rose-700">
                    {createGrant.error instanceof Error
                      ? createGrant.error.message
                      : "Could not create share link."}
                  </p>
                )}

                <button
                  type="button"
                  disabled={
                    createGrant.isPending ||
                    selectedIds.length === 0 ||
                    !recipientEmail.trim()
                  }
                  onClick={handleCreate}
                  className="inline-flex min-h-[38px] items-center gap-1.5 rounded-lg bg-health-600 px-4 py-2 text-xs font-medium text-white hover:bg-health-700 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  <Link2 className="h-3.5 w-3.5" />
                  {createGrant.isPending ? "Creating link..." : "Create share link"}
                </button>
              </div>
            </div>
          )}

          {(grantsQuery.data?.length ?? 0) > 0 && (
            <div className="border-t border-slate-200 pt-4">
              <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
                Your sharing links
              </h3>
              <ul className="space-y-2">
                {grantsQuery.data!.map((grant) => (
                  <li
                    key={grant.id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 px-3 py-2.5 text-xs"
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="font-medium text-slate-900">
                          {grant.recipient_email}
                        </span>
                        <span
                          className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                            grant.is_active
                              ? "bg-health-50 text-health-700"
                              : grant.revoked_at
                                ? "bg-rose-50 text-rose-700"
                                : "bg-amber-50 text-amber-800"
                          }`}
                        >
                          {grant.is_active
                            ? "Active"
                            : grant.revoked_at
                              ? "Revoked"
                              : "Expired"}
                        </span>
                      </div>
                      <p className="mt-0.5 truncate text-slate-500">
                        {grant.document_names.join(", ")} · Expires{" "}
                        {new Date(grant.expires_at).toLocaleString()}
                      </p>
                    </div>

                    {grant.is_active && (
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() => handleCopy(grant.id, grant.token)}
                          className="inline-flex items-center gap-1 rounded-md border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                        >
                          {copiedId === grant.id ? (
                            <>
                              <Check className="h-3.5 w-3.5 text-health-600" />
                              Copied
                            </>
                          ) : (
                            <>
                              <Copy className="h-3.5 w-3.5" />
                              Copy link
                            </>
                          )}
                        </button>
                        <button
                          type="button"
                          disabled={revokeGrant.isPending}
                          onClick={() => revokeGrant.mutate(grant.id)}
                          className="inline-flex items-center gap-1 rounded-md border border-rose-200 bg-rose-50 px-2.5 py-1.5 text-xs font-medium text-rose-700 hover:bg-rose-100"
                        >
                          <ShieldOff className="h-3.5 w-3.5" />
                          Revoke
                        </button>
                      </div>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
