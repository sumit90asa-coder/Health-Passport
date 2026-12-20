import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertCircle, FileText, Loader2, MessageSquare, Send, Trash2 } from "lucide-react";
import { retrievalApi, type CitationItem } from "../lib/retrievalApi";

const SUGGESTED_QUESTIONS = [
  "What was my latest haemoglobin result?",
  "What was the recorded glucose value?",
  "Which medicines are mentioned in my prescription?",
  "What follow-up instructions were documented?",
];

function CitationList({ citations }: { citations: CitationItem[] }) {
  if (!citations.length) return null;
  return (
    <div className="mt-2.5 space-y-1.5 border-t border-slate-100 pt-2.5">
      <p className="text-[11px] font-medium uppercase tracking-wide text-slate-500">
        Sources ({citations.length})
      </p>
      {citations.map((c, idx) => (
        <div
          key={`${c.chunk_id}-${idx}`}
          className="rounded-md border border-slate-200 bg-slate-50 p-2 text-xs"
        >
          <Link
            to={`/?doc=${encodeURIComponent(c.document_id)}&page=${c.page_number}`}
            className="inline-flex items-center gap-1 font-medium text-health-700 hover:underline"
          >
            <FileText className="h-3.5 w-3.5" />
            {c.document_name} · Page {c.page_number}
          </Link>
          <p className="mt-1 text-slate-600">“{c.supporting_text}”</p>
        </div>
      ))}
    </div>
  );
}

export function AskPage() {
  const queryClient = useQueryClient();
  const [question, setQuestion] = useState("");
  const [activeConvId, setActiveConvId] = useState<string | undefined>(undefined);

  const convsQuery = useQuery({
    queryKey: ["retrieval-conversations"],
    queryFn: retrievalApi.listConversations,
  });

  const detailQuery = useQuery({
    queryKey: ["retrieval-conversation", activeConvId],
    queryFn: () => retrievalApi.getConversation(activeConvId!),
    enabled: Boolean(activeConvId),
  });

  const askMutation = useMutation({
    mutationFn: (q: string) => retrievalApi.ask(q, activeConvId),
    onSuccess: (res) => {
      setActiveConvId(res.conversation_id);
      setQuestion("");
      queryClient.invalidateQueries({ queryKey: ["retrieval-conversations"] });
      queryClient.invalidateQueries({
        queryKey: ["retrieval-conversation", res.conversation_id],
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
    <div className="grid gap-6 lg:grid-cols-12">
      <aside className="lg:col-span-4">
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xs">
          <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3">
            <h2 className="text-sm font-semibold text-slate-900">Conversations</h2>
            <button
              type="button"
              onClick={() => setActiveConvId(undefined)}
              className="text-xs font-medium text-health-700 hover:underline"
            >
              New chat
            </button>
          </div>

          {convsQuery.isLoading && (
            <p className="p-4 text-xs text-slate-500">Loading conversations...</p>
          )}

          {!convsQuery.isLoading && (convsQuery.data ?? []).length === 0 && (
            <div className="p-6 text-center">
              <MessageSquare className="mx-auto h-7 w-7 text-slate-300" />
              <p className="mt-2 text-xs text-slate-500">
                No conversations yet. Ask a question about your authorized records.
              </p>
            </div>
          )}

          <ul className="divide-y divide-slate-100">
            {(convsQuery.data ?? []).map((conv) => (
              <li
                key={conv.id}
                className={`flex items-center justify-between gap-2 px-4 py-2.5 ${
                  conv.id === activeConvId ? "bg-health-50/70" : "hover:bg-slate-50"
                }`}
              >
                <button
                  type="button"
                  onClick={() => setActiveConvId(conv.id)}
                  className="min-w-0 flex-1 truncate text-left text-xs font-medium text-slate-800"
                >
                  {conv.title}
                </button>
                <button
                  type="button"
                  aria-label={`Delete conversation ${conv.title}`}
                  onClick={() => deleteMutation.mutate(conv.id)}
                  className="rounded p-1 text-slate-400 hover:bg-rose-50 hover:text-rose-600"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </li>
            ))}
          </ul>
        </div>
      </aside>

      <section className="space-y-4 lg:col-span-8" aria-label="Intelligent retrieval">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <h2 className="text-base font-semibold text-slate-900">Ask your records</h2>
          <p className="mt-1 text-xs text-slate-600">
            Answers come strictly from records you are currently authorized to access, with page-level citations.
          </p>

          <form
            className="mt-4 flex gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              submitQuestion(question);
            }}
          >
            <input
              type="text"
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="e.g. What was my latest haemoglobin result?"
              aria-label="Ask a question about your medical records"
              className="flex-1 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-health-600 focus:outline-none"
            />
            <button
              type="submit"
              disabled={askMutation.isPending || !question.trim()}
              className="inline-flex items-center gap-1.5 rounded-lg bg-health-600 px-4 py-2 text-sm font-medium text-white hover:bg-health-700 disabled:opacity-50"
            >
              {askMutation.isPending ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Send className="h-4 w-4" />
              )}
              Ask
            </button>
          </form>

          <div className="mt-3 flex flex-wrap gap-1.5">
            {SUGGESTED_QUESTIONS.map((q) => (
              <button
                key={q}
                type="button"
                onClick={() => submitQuestion(q)}
                className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1 text-[11px] text-slate-600 hover:border-health-600/40 hover:text-health-700"
              >
                {q}
              </button>
            ))}
          </div>

          {askMutation.isError && (
            <div
              role="alert"
              className="mt-3 flex items-center gap-2 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800"
            >
              <AlertCircle className="h-4 w-4 shrink-0" />
              <span>
                {askMutation.error instanceof Error
                  ? askMutation.error.message
                  : "Failed to retrieve an answer."}
              </span>
            </div>
          )}
        </div>

        <div className="space-y-3">
          {messages.map((m) => (
            <article
              key={m.id}
              className={`rounded-xl border p-4 shadow-xs ${
                m.role === "user"
                  ? "border-health-100 bg-health-50/50"
                  : m.insufficient_evidence
                    ? "border-amber-200 bg-amber-50/60"
                    : "border-slate-200 bg-white"
              }`}
            >
              <p className="text-[11px] font-medium uppercase tracking-wide text-slate-500">
                {m.role === "user" ? "Question" : "Grounded answer"}
              </p>
              <p className="mt-1 whitespace-pre-line text-sm text-slate-900">{m.content}</p>
              {m.role === "assistant" && <CitationList citations={m.citations} />}
            </article>
          ))}
        </div>
      </section>
    </div>
  );
}
