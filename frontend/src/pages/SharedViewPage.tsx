import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { AlertCircle, ExternalLink, FileText, Lock, Share2 } from "lucide-react";
import { DocumentDetailView } from "../features/documents/DocumentDetail";
import { useSharedLink, useSharedWithMe } from "../hooks/useDocuments";
import { getCurrentUserEmail } from "../lib/api";
import { useI18n } from "../i18n/LanguageContext";
import { formatMessage } from "../i18n/translations";

export function SharedViewPage() {
  const { t, locale } = useI18n();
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
        <div className="glass-panel rounded-[28px] p-6 text-sm text-[#4e5161]">
          <div className="flex items-center gap-3">
            <div className="h-2.5 w-2.5 animate-pulse rounded-full bg-[#8a86ca]" />
            {t.sharedPage.verifying}
          </div>
        </div>
      );
    }

    if (linkQuery.isError || !linkQuery.data) {
      const message =
        linkQuery.error instanceof Error
          ? linkQuery.error.message
          : t.sharedPage.accessDeniedFallback;
      return (
        <div
          role="alert"
          className="glass-panel rounded-[28px] border-rose-200/90 bg-rose-50/90 p-6 text-sm text-rose-900"
        >
          <div className="flex items-center gap-2 font-semibold">
            <Lock className="h-4 w-4 text-rose-600" />
            <span>{t.sharedPage.accessBlocked}</span>
          </div>
          <p className="mt-1.5">{message}</p>
          <p className="mt-2 text-xs text-rose-800">
            {t.sharedPage.actingAs}{" "}
            <span className="font-semibold">{getCurrentUserEmail()}</span>.
          </p>
        </div>
      );
    }

    const activeDoc =
      linkQuery.data.documents.find((d) => d.id === selectedDocId) ??
      linkQuery.data.documents[0];

    return (
      <div className="space-y-5">
        <div className="aura-hero-surface relative overflow-hidden rounded-[28px] border border-white/55 px-6 py-5 shadow-[0_18px_48px_-24px_rgba(40,32,76,0.28)]">
          <div className="aura-grain pointer-events-none absolute inset-0 opacity-40" />
          <div className="relative z-10 flex flex-wrap items-center justify-between gap-3 text-xs text-white">
            <div>
              <p className="text-sm font-semibold">
                {formatMessage(t.sharedPage.sharedByHeader, {
                  owner: linkQuery.data.owner_name,
                })}
              </p>
              <p className="mt-0.5 text-white/90">
                {linkQuery.data.access_mode === "anyone"
                  ? formatMessage(t.sharedPage.partialNoticeAnyone, {
                      date: new Date(linkQuery.data.expires_at).toLocaleString(locale),
                    })
                  : formatMessage(t.sharedPage.partialNotice, {
                      email: linkQuery.data.recipient_email ?? "",
                      date: new Date(linkQuery.data.expires_at).toLocaleString(locale),
                    })}
              </p>
            </div>
            <Link
              to="/shared"
              className="rounded-xl border border-white/55 bg-white px-3.5 py-2 font-semibold text-[#16171d] shadow-xs transition hover:bg-white/90"
            >
              {t.sharedPage.allSharedBtn}
            </Link>
          </div>
        </div>

        {linkQuery.data.documents.length > 1 && (
          <div className="flex flex-wrap gap-2">
            {linkQuery.data.documents.map((doc) => (
              <button
                key={doc.id}
                type="button"
                onClick={() => setSelectedDocId(doc.id)}
                className={`inline-flex items-center gap-1.5 rounded-xl border px-3.5 py-2 text-xs font-semibold transition ${
                  activeDoc?.id === doc.id
                    ? "border-[#16171d] bg-[#16171d] text-white shadow-xs"
                    : "border-white/80 bg-white/75 text-[#2c2e3b] hover:bg-white"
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
    <div className="space-y-6">
      <section className="aura-hero-surface relative overflow-hidden rounded-[24px] border border-white/55 px-4 py-5 shadow-[0_20px_56px_-26px_rgba(40,32,76,0.3)] sm:rounded-[30px] sm:px-8 sm:py-7">
        <div className="aura-grain pointer-events-none absolute inset-0 opacity-40" />
        <div
          aria-hidden="true"
          className="animate-aura-glow pointer-events-none absolute -right-10 -top-12 h-60 w-60 rounded-full bg-gradient-to-br from-[#fde08d]/70 via-[#fb7185]/45 to-[#9db4f2]/65 blur-3xl"
        />
        <div className="relative z-10 max-w-2xl">
          <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-white/80">
            {t.sharedPage.eyebrow}
          </p>
          <h2 className="mt-1.5 text-3xl font-medium tracking-[-0.04em] text-white sm:text-4xl">
            {t.sharedPage.heading}
          </h2>
          <p className="mt-2 text-xs leading-relaxed text-white/90 sm:text-sm">
            {t.sharedPage.listSubtitlePrefix}
            <span className="font-semibold text-white">{getCurrentUserEmail()}</span>
            {t.sharedPage.listSubtitleSuffix}
          </p>
        </div>
      </section>

      {sharedListQuery.isLoading && (
        <div className="glass-panel rounded-[28px] p-6 text-sm text-[#4e5161]">
          <div className="flex items-center gap-3">
            <div className="h-2.5 w-2.5 animate-pulse rounded-full bg-[#8a86ca]" />
            {t.sharedPage.loadingList}
          </div>
        </div>
      )}

      {sharedListQuery.isError && (
        <div
          role="alert"
          className="glass-panel flex items-center gap-2 rounded-[28px] border-rose-200/80 bg-rose-50/85 p-5 text-sm text-rose-900"
        >
          <AlertCircle className="h-4 w-4 text-rose-600" />
          <span>{t.sharedPage.loadError}</span>
        </div>
      )}

      {!sharedListQuery.isLoading && (sharedListQuery.data?.length ?? 0) === 0 && (
        <div className="glass-panel rounded-[28px] border-dashed border-white/80 p-10 text-center">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-br from-[#e7e6fa] to-[#fae8eb] text-[#555992]">
            <Share2 className="h-5 w-5" />
          </div>
          <p className="mt-3 text-sm font-medium text-[#383a47]">
            {formatMessage(t.sharedPage.emptyList, { email: getCurrentUserEmail() })}
          </p>
        </div>
      )}

      <ul className="space-y-3">
        {(sharedListQuery.data ?? []).map((item) => (
          <li
            key={item.grant_id}
            className="glass-panel flex min-w-0 flex-wrap items-center justify-between gap-3 rounded-[24px] p-4 sm:p-5"
          >
            <div className="min-w-0 flex-1">
              <p className="break-words [overflow-wrap:anywhere] text-sm font-semibold text-[#16171d]">
                {formatMessage(t.sharedPage.sharedByItem, {
                  name: item.owner_name,
                  email: item.owner_email,
                })}
              </p>
              <p className="mt-0.5 break-words [overflow-wrap:anywhere] text-xs text-[#545768]">
                {item.document_names.join(", ")} ·{" "}
                {formatMessage(t.sharedPage.expiresLine, {
                  date: new Date(item.expires_at).toLocaleString(locale),
                })}
              </p>
            </div>
            <Link
              to={`/shared/${item.token}`}
              className="inline-flex min-h-[40px] w-full items-center justify-center gap-1.5 rounded-xl bg-[#16171d] px-4 py-2 text-xs font-semibold text-white transition hover:bg-[#272935] sm:w-auto"
            >
              {t.sharedPage.openSharedRecords}
              <ExternalLink className="h-3.5 w-3.5" />
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}
