import { useMemo, useState } from "react";
import { Check, Clock, Copy, Globe, Link2, Lock, Share2, ShieldOff } from "lucide-react";
import type { ShareAccessMode } from "../../lib/api";
import type { DocumentSummary } from "../../types/document";
import { AuraSelect, type AuraSelectOption } from "../../components/AuraSelect";
import { useI18n } from "../../i18n/LanguageContext";
import { formatMessage } from "../../i18n/translations";
import {
  useCreateShareGrant,
  useRevokeShareGrant,
  useShareGrants,
} from "../../hooks/useDocuments";

export function SharePanel({ documents }: { documents: DocumentSummary[] }) {
  const { t, locale } = useI18n();
  const [open, setOpen] = useState(false);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [recipientEmail, setRecipientEmail] = useState("dr.rao@clinic.example");
  const [expiresInHours, setExpiresInHours] = useState(24);
  const [accessMode, setAccessMode] = useState<ShareAccessMode>("restricted");
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const accessModeOptions = useMemo<AuraSelectOption[]>(
    () => [
      { value: "restricted", label: t.share.restrictedOption },
      { value: "anyone", label: t.share.anyoneOption },
    ],
    [t]
  );

  const expiryOptions = useMemo<AuraSelectOption[]>(
    () => [
      { value: "1", label: t.share.expiryOptions["1"] },
      { value: "24", label: t.share.expiryOptions["24"] },
      { value: "168", label: t.share.expiryOptions["168"] },
    ],
    [t]
  );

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
      window.prompt(t.share.copyPrompt, url);
    }
  };

  const isAnyoneMode = accessMode === "anyone";
  const hasRequiredAudience = isAnyoneMode || recipientEmail.trim().length > 0;

  const handleCreate = () => {
    if (!selectedIds.length || !hasRequiredAudience) return;
    createGrant.mutate(
      {
        access_mode: accessMode,
        recipient_email: isAnyoneMode ? undefined : recipientEmail.trim(),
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
      ? t.share.expiryOptions["1"]
      : expiresInHours === 24
        ? t.share.expiryOptions["24"]
        : t.share.expiryOptions["168"];

  return (
    <section
      aria-label={t.share.ariaLabel}
      className="glass-panel relative z-20 min-w-0 rounded-[24px] sm:rounded-[28px]"
    >
      <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3.5 sm:px-5 sm:py-4">
        <div className="flex min-w-0 flex-1 items-center gap-3">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-[#ebe8fc] to-[#fceef1] text-[#4d5396]">
            <Share2 className="h-4 w-4" />
          </div>
          <div className="min-w-0">
            <h2 className="text-sm font-semibold tracking-tight text-[#16171d]">
              {t.share.title}
            </h2>
            <p className="text-xs text-[#57596a]">
              {formatMessage(t.share.activeSummary, {
                count: activeGrants.length,
                unit:
                  activeGrants.length === 1
                    ? t.share.linkSingular
                    : t.share.linkPlural,
              })}
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => setOpen((v) => !v)}
          className="inline-flex min-h-[38px] w-full items-center justify-center gap-1.5 rounded-xl border border-white/80 bg-white/85 px-3.5 py-1.5 text-xs font-semibold text-[#16171d] shadow-2xs transition hover:bg-white sm:w-auto"
        >
          <Link2 className="h-3.5 w-3.5 text-[#5b63a6]" />
          {open ? t.share.hideBtn : t.share.showBtn}
        </button>
      </div>

      {open && (
        <div className="space-y-4 border-t border-white/60 bg-white/40 p-4 sm:p-5">
          {documents.length === 0 ? (
            <p className="text-xs text-[#57596a]">
              {t.share.noDocs}
            </p>
          ) : (
            <div className="grid gap-4 lg:grid-cols-2">
              <div>
                <p className="mb-2 text-xs font-semibold text-[#383a47]">
                  {t.share.step1}
                </p>
                <div className="max-h-44 space-y-1.5 overflow-y-auto rounded-2xl border border-white/80 bg-white/80 p-3">
                  {documents.map((doc) => (
                    <label
                      key={doc.id}
                      className="flex cursor-pointer items-center gap-2.5 rounded-xl px-2.5 py-1.5 text-xs text-[#16171d] transition hover:bg-[#f2f0fc]"
                    >
                      <input
                        type="checkbox"
                        checked={selectedIds.includes(doc.id)}
                        onChange={() => toggleDoc(doc.id)}
                        className="h-4 w-4 rounded border-slate-300 accent-[#16171d]"
                      />
                      <span className="truncate font-semibold">{doc.original_filename}</span>
                      <span className="ml-auto rounded-full bg-slate-100 px-2 py-0.5 text-[11px] text-[#545768]">
                        {t.status.docTypes[doc.document_type] ?? doc.document_type}
                      </span>
                    </label>
                  ))}
                </div>
              </div>

              <div className="space-y-3">
                <div>
                  <label
                    htmlFor="share-access-mode"
                    className="mb-1 block text-xs font-semibold text-[#383a47]"
                  >
                    {t.share.accessModeLabel}
                  </label>
                  <AuraSelect
                    id="share-access-mode"
                    ariaLabel={t.share.accessModeAria}
                    value={accessMode}
                    options={accessModeOptions}
                    onChange={(val) => setAccessMode(val as ShareAccessMode)}
                    icon={
                      isAnyoneMode ? (
                        <Globe className="h-3.5 w-3.5" />
                      ) : (
                        <Lock className="h-3.5 w-3.5" />
                      )
                    }
                    className="w-full"
                  />
                </div>

                {isAnyoneMode ? (
                  <p className="rounded-xl border border-white/80 bg-white/75 px-3 py-2 text-xs text-[#474a59]">
                    {t.share.anyoneHint}
                  </p>
                ) : (
                  <div>
                    <label
                      htmlFor="share-recipient-email"
                      className="mb-1 block text-xs font-semibold text-[#383a47]"
                    >
                      {t.share.recipientEmailLabel}
                    </label>
                    <input
                      id="share-recipient-email"
                      type="email"
                      value={recipientEmail}
                      onChange={(e) => setRecipientEmail(e.target.value)}
                      placeholder="dr.rao@clinic.example"
                      className="w-full rounded-xl border border-white/80 bg-white/90 px-3 py-2 text-xs text-[#16171d] focus:border-[#7874b8] focus:outline-none"
                    />
                  </div>
                )}

                <div>
                  <label
                    htmlFor="share-expiry"
                    className="mb-1 block text-xs font-semibold text-[#383a47]"
                  >
                    {t.share.step3}
                  </label>
                  <AuraSelect
                    id="share-expiry"
                    ariaLabel={t.share.expiryLabel}
                    value={String(expiresInHours)}
                    options={expiryOptions}
                    onChange={(val) => setExpiresInHours(Number(val))}
                    icon={<Clock className="h-3.5 w-3.5" />}
                    className="w-full"
                  />
                </div>

                <div className="rounded-xl border border-white/80 bg-white/75 px-3 py-2 text-xs text-[#474a59]">
                  {selectedIds.length > 0 && hasRequiredAudience
                    ? isAnyoneMode
                      ? formatMessage(t.share.previewSummaryAnyone, {
                          count: selectedIds.length,
                          expiry: expiryLabel,
                        })
                      : formatMessage(t.share.previewSummary, {
                          email: recipientEmail.trim(),
                          count: selectedIds.length,
                          expiry: expiryLabel,
                        })
                    : isAnyoneMode
                      ? t.share.previewEmptyAnyone
                      : t.share.previewEmpty}
                </div>

                {createGrant.isError && (
                  <p role="alert" className="text-xs text-rose-700">
                    {createGrant.error instanceof Error
                      ? createGrant.error.message
                      : t.share.createFailed}
                  </p>
                )}

                <button
                  type="button"
                  disabled={
                    createGrant.isPending ||
                    selectedIds.length === 0 ||
                    !hasRequiredAudience
                  }
                  onClick={handleCreate}
                  className="inline-flex min-h-[38px] items-center gap-1.5 rounded-xl bg-[#16171d] px-4 py-2 text-xs font-semibold text-white transition hover:bg-[#272935] disabled:cursor-not-allowed disabled:opacity-50"
                >
                  <Link2 className="h-3.5 w-3.5" />
                  {createGrant.isPending ? t.share.creatingBtn : t.share.createBtn}
                </button>
              </div>
            </div>
          )}

          {(grantsQuery.data?.length ?? 0) > 0 && (
            <div className="border-t border-white/60 pt-4">
              <h3 className="mb-2.5 text-[11px] font-semibold uppercase tracking-wider text-[#5b5e70]">
                {t.share.linksHeading}
              </h3>
              <ul className="space-y-2">
                {grantsQuery.data!.map((grant) => (
                  <li
                    key={grant.id}
                    className="flex min-w-0 flex-wrap items-center justify-between gap-2 rounded-2xl border border-white/80 bg-white/80 px-4 py-3 text-xs shadow-2xs"
                  >
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        {grant.access_mode === "anyone" ? (
                          <Globe className="h-3.5 w-3.5 shrink-0 text-[#5b5e70]" />
                        ) : (
                          <Lock className="h-3.5 w-3.5 shrink-0 text-[#5b5e70]" />
                        )}
                        <span className="break-all font-semibold text-[#16171d]">
                          {grant.access_mode === "anyone"
                            ? t.share.anyoneLabel
                            : grant.recipient_email}
                        </span>
                        <span
                          className={`rounded-full px-2.5 py-0.5 text-[11px] font-medium ${
                            grant.is_active
                              ? "bg-emerald-50 text-emerald-800"
                              : grant.revoked_at
                                ? "bg-rose-50 text-rose-700"
                                : "bg-amber-50 text-amber-800"
                          }`}
                        >
                          {grant.is_active
                            ? t.share.statusActive
                            : grant.revoked_at
                              ? t.share.statusRevoked
                              : t.share.statusExpired}
                        </span>
                      </div>
                      <p className="mt-0.5 truncate text-[#57596a]">
                        {grant.document_names.join(", ")} ·{" "}
                        {formatMessage(t.share.expiresAt, {
                          date: new Date(grant.expires_at).toLocaleString(locale),
                        })}
                      </p>
                    </div>

                    {grant.is_active && (
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() => handleCopy(grant.id, grant.token)}
                          className="inline-flex items-center gap-1 rounded-xl border border-slate-200/80 bg-white px-3 py-1.5 text-xs font-medium text-[#16171d] transition hover:bg-slate-50"
                        >
                          {copiedId === grant.id ? (
                            <>
                              <Check className="h-3.5 w-3.5 text-emerald-600" />
                              {t.share.copied}
                            </>
                          ) : (
                            <>
                              <Copy className="h-3.5 w-3.5" />
                              {t.share.copyLink}
                            </>
                          )}
                        </button>
                        <button
                          type="button"
                          disabled={revokeGrant.isPending}
                          onClick={() => revokeGrant.mutate(grant.id)}
                          className="inline-flex items-center gap-1 rounded-xl border border-rose-200 bg-rose-50 px-3 py-1.5 text-xs font-medium text-rose-700 transition hover:bg-rose-100"
                        >
                          <ShieldOff className="h-3.5 w-3.5" />
                          {t.share.revoke}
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
