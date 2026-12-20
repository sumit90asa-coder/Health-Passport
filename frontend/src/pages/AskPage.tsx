import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  ArrowRight,
  ArrowUpRight,
  FileText,
  Loader2,
  MessageSquare,
  Plus,
  Sparkles,
  Trash2,
} from "lucide-react";
import { getAuthCacheKey } from "../lib/api";
import { retrievalApi, type CitationItem } from "../lib/retrievalApi";
import { useI18n } from "../i18n/LanguageContext";
import { formatMessage } from "../i18n/translations";

function CitationList({ citations }: { citations: CitationItem[] }) {
  const { t } = useI18n();
  if (!citations.length) return null;
  return (
    <div className="mt-3.5 space-y-2 border-t border-white/70 pt-3">
      <p className="text-[11px] font-semibold uppercase tracking-wider text-[#5b5e70]">
        {formatMessage(t.ask.sourcesHeading, { count: citations.length })}
      </p>
      <div className="grid gap-2 sm:grid-cols-2">
        {citations.map((c, idx) => (
          <div
            key={`${c.chunk_id}-${idx}`}
            className="rounded-2xl border border-white/80 bg-white/75 p-3 text-xs shadow-2xs"
          >
            <Link
              to={`/?doc=${encodeURIComponent(c.document_id)}&page=${c.page_number}`}
              className="inline-flex items-center gap-1.5 font-semibold text-[#16171d] hover:underline"
            >
              <FileText className="h-3.5 w-3.5 text-[#5b63a6]" />
              <span className="truncate">
                {formatMessage(t.ask.sourcePageLabel, {
                  name: c.document_name,
                  page: c.page_number,
                })}
              </span>
              <ArrowUpRight className="h-3 w-3 shrink-0 text-[#656878]" />
            </Link>
            <p className="mt-1.5 leading-relaxed text-[#4b4e5e]">“{c.supporting_text}”</p>
          </div>
        ))}
      </div>
    </div>
  );
}

export function AskPage() {
  const { language, t } = useI18n();
  const queryClient = useQueryClient();
  const [question, setQuestion] = useState("");
  const [activeConvId, setActiveConvId] = useState<string | undefined>(undefined);
  const authKey = getAuthCacheKey();

  const convsQuery = useQuery({
    queryKey: ["retrieval-conversations", authKey],
    queryFn: retrievalApi.listConversations,
  });

  const detailQuery = useQuery({
    queryKey: ["retrieval-conversation", authKey, activeConvId],
    queryFn: () => retrievalApi.getConversation(activeConvId!),
    enabled: Boolean(activeConvId),
  });

  const askMutation = useMutation({
    mutationFn: (q: string) => retrievalApi.ask(q, activeConvId, language),
    onSuccess: (res) => {
      setActiveConvId(res.conversation_id);
      setQuestion("");
      queryClient.invalidateQueries({ queryKey: ["retrieval-conversations"] });
      queryClient.invalidateQueries({
        queryKey: ["retrieval-conversation", authKey, res.conversation_id],
      });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => retrievalApi.deleteConversation(id),
    onSuccess: (_data, deletedId) => {
      if (activeConvId === deletedId) setActiveConvId(undefined);
      queryClient.invalidateQueries({ queryKey: ["retrieval-conversations"] });
    },
  });

  const messages = detailQuery.data?.messages ?? [];

  const submitQuestion = (text: string) => {
    const cleaned = text.trim();
    if (!cleaned || askMutation.isPending) return;
    askMutation.mutate(cleaned);
  };

  return (
    <div className="space-y-6">
      {/* Compact atmospheric prompt banner */}
      <section className="aura-hero-surface relative overflow-hidden rounded-[30px] border border-white/55 px-6 py-7 shadow-[0_20px_56px_-26px_rgba(40,32,76,0.3)] sm:px-8">
        <div className="aura-grain pointer-events-none absolute inset-0 opacity-40" />
        <div
          aria-hidden="true"
          className="animate-aura-glow pointer-events-none absolute -right-10 -top-12 h-64 w-64 rounded-full bg-gradient-to-br from-[#fde08d]/75 via-[#fb7185]/45 to-[#9db4f2]/65 blur-3xl"
        />

        <div className="relative z-10 max-w-3xl">
          <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-white/80">
            {t.ask.eyebrow}
          </p>
          <h2 className="mt-1.5 text-3xl font-medium tracking-[-0.04em] text-white sm:text-4xl">
            {t.ask.heading}
          </h2>
          <p className="mt-2 text-xs leading-relaxed text-white/90 sm:text-sm">
            {t.ask.subtitle}
          </p>

          <form
            className="mt-5 flex flex-col gap-2 sm:flex-row"
            onSubmit={(e) => {
              e.preventDefault();
              submitQuestion(question);
            }}
          >
            <input
              type="text"
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder={t.ask.placeholder}
              aria-label={t.ask.inputAria}
              className="flex-1 rounded-2xl border border-white/75 bg-white/92 px-4 py-3 text-sm text-[#16171d] placeholder:text-[#6e7182] shadow-sm backdrop-blur-md focus:outline-none focus:ring-2 focus:ring-white/80"
            />
            <button
              type="submit"
              disabled={askMutation.isPending || !question.trim()}
              className="group inline-flex h-[46px] items-center justify-center gap-2.5 rounded-2xl bg-white py-1.5 pl-4 pr-1.5 text-sm font-semibold text-[#16171d] shadow-[0_12px_28px_-10px_rgba(22,23,29,0.35)] transition hover:bg-white/95 disabled:opacity-80"
            >
              <span>{t.ask.askBtn}</span>
              <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-[#16171d] text-white">
                {askMutation.isPending ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <ArrowRight className="h-4 w-4 transition group-hover:translate-x-0.5" />
                )}
              </span>
            </button>
          </form>

          <div className="mt-3.5 flex flex-wrap gap-2">
            {t.ask.suggestedQuestions.map((q) => (
              <button
                key={q}
                type="button"
                onClick={() => submitQuestion(q)}
                className="rounded-full border border-white/45 bg-white/20 px-3 py-1 text-[11px] font-medium text-white backdrop-blur-md transition hover:bg-white/32"
              >
                {q}
              </button>
            ))}
          </div>

          {askMutation.isError && (
            <div
              role="alert"
              className="mt-3.5 flex items-center gap-2 rounded-2xl border border-rose-200/90 bg-rose-50/95 px-4 py-2.5 text-xs text-rose-900"
            >
              <AlertCircle className="h-4 w-4 shrink-0 text-rose-600" />
              <span>
                {askMutation.error instanceof Error
                  ? askMutation.error.message
                  : t.ask.errorFallback}
              </span>
            </div>
          )}
        </div>
      </section>

      <div className="grid gap-6 lg:grid-cols-12">
        <aside className="lg:col-span-4">
          <div className="glass-panel overflow-hidden rounded-[28px]">
            <div className="flex items-center justify-between border-b border-white/60 bg-white/40 px-5 py-3.5">
              <h3 className="text-sm font-semibold tracking-tight text-[#16171d]">
                {t.ask.conversationsHeading}
              </h3>
              <button
                type="button"
                onClick={() => setActiveConvId(undefined)}
                className="inline-flex items-center gap-1 rounded-full bg-[#16171d] px-3 py-1 text-[11px] font-semibold text-white transition hover:bg-[#272935]"
              >
                <Plus className="h-3 w-3" />
                {t.ask.newChat}
              </button>
            </div>

            {convsQuery.isLoading && (
              <p className="p-5 text-xs text-[#545768]">{t.ask.loadingConvs}</p>
            )}

            {!convsQuery.isLoading && (convsQuery.data ?? []).length === 0 && (
              <div className="p-7 text-center">
                <div className="mx-auto flex h-11 w-11 items-center justify-center rounded-2xl bg-gradient-to-br from-[#e7e6fa] to-[#fae8eb] text-[#5e6292]">
                  <MessageSquare className="h-5 w-5" />
                </div>
                <p className="mt-2.5 text-xs leading-relaxed text-[#585b6c]">
                  {t.ask.emptyConvs}
                </p>
              </div>
            )}

            <ul className="divide-y divide-white/55">
              {(convsQuery.data ?? []).map((conv) => (
                <li
                  key={conv.id}
                  className={`flex items-center justify-between gap-2 px-4 py-3 transition ${
                    conv.id === activeConvId
                      ? "bg-gradient-to-r from-[#ecebff]/85 via-white/85 to-[#fceef1]/85"
                      : "hover:bg-white/55"
                  }`}
                >
                  <button
                    type="button"
                    onClick={() => setActiveConvId(conv.id)}
                    className="min-w-0 flex-1 truncate text-left text-xs font-semibold text-[#16171d]"
                  >
                    {conv.title}
                  </button>
                  <button
                    type="button"
                    aria-label={formatMessage(t.ask.deleteConvAria, { title: conv.title })}
                    onClick={() => deleteMutation.mutate(conv.id)}
                    className="rounded-xl p-1.5 text-[#6b6e7f] transition hover:bg-rose-100/75 hover:text-rose-700"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </li>
              ))}
            </ul>
          </div>
        </aside>

        <section className="space-y-3.5 lg:col-span-8" aria-label={t.ask.retrievalAria}>
          {messages.length === 0 && (
            <div className="glass-panel flex min-h-[240px] flex-col items-center justify-center rounded-[28px] border-dashed border-white/80 p-8 text-center">
              <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-br from-[#e7e6fa] via-[#f6e8ee] to-[#fbeee0] text-[#555992]">
                <Sparkles className="h-5 w-5" />
              </div>
              <h3 className="mt-3.5 text-base font-semibold tracking-tight text-[#16171d]">
                {t.ask.emptyThreadTitle}
              </h3>
              <p className="mt-1.5 max-w-md text-xs leading-relaxed text-[#57596a]">
                {t.ask.emptyThreadBody}
              </p>
            </div>
          )}

          {messages.map((m) => (
            <article
              key={m.id}
              className={`rounded-[26px] border p-5 backdrop-blur-xl transition ${
                m.role === "user"
                  ? "border-white/75 bg-gradient-to-r from-[#eaecff]/85 to-[#f5ecfa]/85 shadow-xs"
                  : m.insufficient_evidence
                    ? "border-amber-200/85 bg-amber-50/80 shadow-xs"
                    : "glass-panel"
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="rounded-full bg-white/85 px-2.5 py-0.5 text-[11px] font-semibold uppercase tracking-wider text-[#4b4e5e]">
                  {m.role === "user" ? t.ask.userRoleLabel : t.ask.assistantRoleLabel}
                </span>
                {m.role === "assistant" && m.insufficient_evidence && (
                  <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-[11px] font-medium text-amber-900">
                    {t.ask.insufficientEvidence}
                  </span>
                )}
              </div>
              <p className="mt-2.5 whitespace-pre-line text-sm leading-relaxed text-[#16171d]">
                {m.content}
              </p>
              {m.role === "assistant" && <CitationList citations={m.citations} />}
            </article>
          ))}
        </section>
      </div>
    </div>
  );
}
