import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  ArrowRight,
  ArrowUpRight,
  FileText,
  Loader2,
  MessageSquare,
  Mic,
  MicOff,
  Plus,
  Sparkles,
  Square,
  Trash2,
  Volume2,
} from "lucide-react";
import { getAuthCacheKey } from "../lib/api";
import {
  AssistantError,
  assistantApi,
  getLanguageMeta,
  retrievalApi,
  type AssistantResponse,
  type CitationItem,
} from "../lib/retrievalApi";
import { useI18n } from "../i18n/LanguageContext";
import { formatMessage } from "../i18n/translations";

const MAX_RECORD_SECONDS = 30;

const STT_ERROR_HINTS: Record<string, string> = {
  stt_not_configured: "Voice input is not set up right now. Please type your question in the text box above.",
  stt_unavailable: "Voice service is temporarily unavailable. Please try again or type your question in the text box above.",
  stt_auth_failed: "Voice service is unavailable due to a server issue. Please type your question instead.",
  audio_too_long: "Recording is limited to 30 seconds. Please record a shorter question.",
  invalid_audio: "Could not read the recording. Please try again.",
  no_speech_detected: "Could not hear anything clearly. Please try again or pick a specific language.",
};

function chooseRecorderMimeType(): string {
  if (typeof MediaRecorder === "undefined" || typeof MediaRecorder.isTypeSupported !== "function") {
    return "";
  }
  if (MediaRecorder.isTypeSupported("audio/webm;codecs=opus")) return "audio/webm;codecs=opus";
  if (MediaRecorder.isTypeSupported("audio/mp4")) return "audio/mp4";
  return "";
}

function stripForSpeech(text: string): string {
  return text.replace(/\[[^\]]{1,120}\]/g, "").replace(/[*_`#]+/g, "").replace(/\s+/g, " ").trim();
}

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

interface AssistantTurn extends AssistantResponse {
  id: string;
  viaVoice: boolean;
}

export function AskPage() {
  const { language, t } = useI18n();
  const queryClient = useQueryClient();
  const [question, setQuestion] = useState("");
  const voiceLang = language || "auto";
  const [activeConvId, setActiveConvId] = useState<string | undefined>(undefined);
  const [historyBaseCount, setHistoryBaseCount] = useState<number | null>(null);
  const [turns, setTurns] = useState<AssistantTurn[]>([]);
  const [autoPlayVoice, setAutoPlayVoice] = useState(true);
  const [isRecording, setIsRecording] = useState(false);
  const [secondsLeft, setSecondsLeft] = useState(MAX_RECORD_SECONDS);
  const [voiceError, setVoiceError] = useState<string | null>(null);
  const [playingId, setPlayingId] = useState<string | null>(null);

  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const timerRef = useRef<number | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const inputRef = useRef<HTMLInputElement | null>(null);

  const authKey = getAuthCacheKey();

  const stopPlayback = () => {
    if (audioRef.current) {
      audioRef.current.pause();
    }
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
    setPlayingId(null);
  };

  // Prime the audio element synchronously during a user click/tap so mobile browsers allow async autoplay.
  const unlockAudio = () => {
    if (!autoPlayVoice || typeof Audio === "undefined") return;
    const audio = audioRef.current ?? new Audio();
    audioRef.current = audio;
    audio.src =
      "data:audio/wav;base64,UklGRigAAABXQVZFZm10IBIAAAABAAEARKwAAIhYAQACABAAAABkYXRhAgAAAAEA";
    void audio.play().catch(() => {});
  };

  const playReply = (turn: AssistantTurn) => {
    if (playingId === turn.id) {
      stopPlayback();
      return;
    }
    stopPlayback();

    if (turn.audio_url_or_base64) {
      const src = turn.audio_url_or_base64.startsWith("data:") || turn.audio_url_or_base64.startsWith("http")
        ? turn.audio_url_or_base64
        : `data:audio/mpeg;base64,${turn.audio_url_or_base64}`;
      const audio = audioRef.current ?? new Audio();
      audioRef.current = audio;
      audio.src = src;
      setPlayingId(turn.id);
      audio.onended = () => setPlayingId(null);
      audio.onerror = () => setPlayingId(null);
      void audio.play().catch(() => setPlayingId(null));
      return;
    }

    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      const utter = new SpeechSynthesisUtterance(stripForSpeech(turn.answer));
      utter.lang = getLanguageMeta(turn.language).bcp47;
      setPlayingId(turn.id);
      utter.onend = () => setPlayingId(null);
      utter.onerror = () => setPlayingId(null);
      window.speechSynthesis.speak(utter);
    }
  };

  const clearRecordingTimer = () => {
    if (timerRef.current !== null) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }
  };

  const stopStream = () => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    }
  };

  useEffect(() => {
    return () => {
      clearRecordingTimer();
      stopStream();
      stopPlayback();
    };
  }, []);

  const convsQuery = useQuery({
    queryKey: ["retrieval-conversations", authKey],
    queryFn: retrievalApi.listConversations,
  });

  const detailQuery = useQuery({
    queryKey: ["retrieval-conversation", authKey, activeConvId],
    queryFn: () => retrievalApi.getConversation(activeConvId!),
    enabled: Boolean(activeConvId),
  });

  const handleAssistantSuccess = (res: AssistantResponse, viaVoice: boolean) => {
    const turn: AssistantTurn = {
      ...res,
      id: `${Date.now()}-${Math.random()}`,
      viaVoice,
    };
    setHistoryBaseCount((prev) =>
      prev === null ? (detailQuery.data?.messages.length ?? 0) : prev
    );
    setTurns((prev) => [...prev, turn]);
    if (res.conversation_id) {
      setActiveConvId(res.conversation_id);
      void queryClient.invalidateQueries({ queryKey: ["retrieval-conversations"] });
    }
    if (!viaVoice) setQuestion("");
    setVoiceError(null);
    if (autoPlayVoice) playReply(turn);
  };

  const assistantQueryMutation = useMutation({
    mutationFn: (q: string) =>
      assistantApi.query(q, voiceLang, undefined, undefined, activeConvId),
    onSuccess: (res) => handleAssistantSuccess(res, false),
    onError: (err) => {
      if (err instanceof AssistantError) {
        setVoiceError(STT_ERROR_HINTS[err.code] ?? err.message);
      } else {
        setVoiceError(err instanceof Error ? err.message : t.ask.errorFallback);
      }
    },
  });

  const voiceMutation = useMutation({
    mutationFn: (blob: Blob) =>
      assistantApi.voice(blob, voiceLang, undefined, undefined, activeConvId),
    onSuccess: (res) => handleAssistantSuccess(res, true),
    onError: (err) => {
      if (err instanceof AssistantError) {
        setVoiceError(STT_ERROR_HINTS[err.code] ?? err.message);
        if (err.code === "stt_not_configured" || err.code === "stt_unavailable") {
          inputRef.current?.focus();
        }
      } else {
        setVoiceError(err instanceof Error ? err.message : t.ask.errorFallback);
      }
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => retrievalApi.deleteConversation(id),
    onSuccess: (_data, deletedId) => {
      if (activeConvId === deletedId) {
        setActiveConvId(undefined);
        setHistoryBaseCount(null);
        setTurns([]);
      }
      queryClient.invalidateQueries({ queryKey: ["retrieval-conversations"] });
    },
  });

  const stopRecording = () => {
    clearRecordingTimer();
    unlockAudio();
    const rec = recorderRef.current;
    if (rec && rec.state !== "inactive") {
      rec.stop();
    }
    setIsRecording(false);
    setSecondsLeft(MAX_RECORD_SECONDS);
  };

  const startRecording = async () => {
    setVoiceError(null);
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      setVoiceError("Microphone recording is not supported in this browser. Please type your question instead.");
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;
      chunksRef.current = [];
      const mimeType = chooseRecorderMimeType();
      const recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
      recorderRef.current = recorder;

      recorder.ondataavailable = (ev) => {
        if (ev.data && ev.data.size > 0) chunksRef.current.push(ev.data);
      };

      recorder.onstop = () => {
        stopStream();
        const blob = new Blob(chunksRef.current, { type: mimeType || recorder.mimeType || "audio/webm" });
        chunksRef.current = [];
        if (blob.size === 0) {
          setVoiceError("Recording was empty. Please hold the microphone and try again.");
          return;
        }
        voiceMutation.mutate(blob);
      };

      recorder.start();
      setIsRecording(true);
      setSecondsLeft(MAX_RECORD_SECONDS);
      timerRef.current = window.setInterval(() => {
        setSecondsLeft((prev) => {
          if (prev <= 1) {
            stopRecording();
            return 0;
          }
          return prev - 1;
        });
      }, 1000);
    } catch {
      stopStream();
      setVoiceError("Microphone access was denied. Please allow microphone permission or type your question.");
    }
  };

  const allMessages = detailQuery.data?.messages ?? [];
  const messages =
    historyBaseCount === null ? allMessages : allMessages.slice(0, historyBaseCount);
  const isBusy = assistantQueryMutation.isPending || voiceMutation.isPending;

  const submitQuestion = (text: string) => {
    const cleaned = text.trim();
    if (!cleaned || isBusy) return;
    setVoiceError(null);
    unlockAudio();
    assistantQueryMutation.mutate(cleaned);
  };

  return (
    <div className="space-y-6">
      {/* Compact atmospheric prompt banner */}
      <section className="aura-hero-surface relative overflow-hidden rounded-[24px] border border-white/55 px-4 py-5 shadow-[0_20px_56px_-26px_rgba(40,32,76,0.3)] sm:rounded-[30px] sm:px-8 sm:py-7">
        <div className="aura-grain pointer-events-none absolute inset-0 opacity-40" />
        <div
          aria-hidden="true"
          className="animate-aura-glow pointer-events-none absolute -right-10 -top-12 h-64 w-64 rounded-full bg-gradient-to-br from-[#fde08d]/75 via-[#fb7185]/45 to-[#9db4f2]/65 blur-3xl"
        />

        <div className="relative z-10">
          <div className="flex flex-wrap items-center justify-between gap-2.5 sm:gap-3">
            <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-white/80">
              {t.ask.eyebrow}
            </p>
            <div className="flex flex-wrap items-center gap-2">
              <label className="inline-flex min-h-[34px] cursor-pointer items-center gap-1.5 rounded-full border border-white/40 bg-white/15 px-3 py-1 text-[11px] font-medium text-white backdrop-blur-md">
                <input
                  type="checkbox"
                  checked={autoPlayVoice}
                  onChange={(e) => setAutoPlayVoice(e.target.checked)}
                  className="h-3.5 w-3.5 accent-[#16171d]"
                />
                <span>Auto-play voice</span>
              </label>
            </div>
          </div>

          <h2 className="mt-1.5 text-[2rem] font-medium tracking-[-0.04em] text-white sm:text-4xl">
            {t.ask.heading}
          </h2>
          <p className="mt-2 text-xs leading-relaxed text-white/90 sm:text-sm">
            {t.ask.subtitle}
          </p>

          <form
            className="mt-4 flex flex-col gap-2 sm:mt-5 sm:flex-row"
            onSubmit={(e) => {
              e.preventDefault();
              submitQuestion(question);
            }}
          >
            <input
              ref={inputRef}
              type="text"
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder={t.ask.placeholder}
              aria-label={t.ask.inputAria}
              className="min-w-0 w-full flex-1 rounded-2xl border border-white/75 bg-white/92 px-4 py-3 text-sm text-[#16171d] placeholder:text-[#6e7182] shadow-sm backdrop-blur-md focus:outline-none focus:ring-2 focus:ring-white/80"
            />
            <div className="grid grid-cols-2 gap-2 sm:contents">
              <button
                type="button"
                onClick={() => (isRecording ? stopRecording() : void startRecording())}
                disabled={isBusy}
                aria-label={isRecording ? "Stop recording" : "Speak question"}
                className={`inline-flex h-[46px] items-center justify-center gap-2 rounded-2xl px-4 text-sm font-semibold shadow-[0_12px_28px_-10px_rgba(22,23,29,0.35)] transition disabled:opacity-75 ${
                  isRecording
                    ? "bg-rose-600 text-white hover:bg-rose-700"
                    : "border border-white/70 bg-white/90 text-[#16171d] hover:bg-white"
                }`}
              >
                {isRecording ? (
                  <>
                    <MicOff className="h-4 w-4" />
                    <span>Stop ({secondsLeft}s)</span>
                  </>
                ) : (
                  <>
                    <Mic className="h-4 w-4" />
                    <span>Speak</span>
                  </>
                )}
              </button>
              <button
                type="submit"
                disabled={isBusy || !question.trim()}
                className="group inline-flex h-[46px] items-center justify-center gap-2.5 rounded-2xl bg-white py-1.5 pl-4 pr-1.5 text-sm font-semibold text-[#16171d] shadow-[0_12px_28px_-10px_rgba(22,23,29,0.35)] transition hover:bg-white/95 disabled:opacity-80"
              >
                <span>{t.ask.askBtn}</span>
                <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-[#16171d] text-white">
                  {isBusy ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <ArrowRight className="h-4 w-4 transition group-hover:translate-x-0.5" />
                  )}
                </span>
              </button>
            </div>
          </form>

          <p className="mt-2 text-[11px] text-white/80">
            Voice is processed by Sarvam AI.
          </p>

          <div className="mt-3 flex flex-wrap gap-2">
            {t.ask.suggestedQuestions.map((q) => (
              <button
                key={q}
                type="button"
                onClick={() => submitQuestion(q)}
                className="max-w-full rounded-2xl border border-white/45 bg-white/20 px-3 py-1.5 text-left text-[11px] font-medium leading-snug text-white backdrop-blur-md transition hover:bg-white/32 sm:rounded-full sm:py-1"
              >
                {q}
              </button>
            ))}
          </div>

          {voiceError && (
            <div
              role="alert"
              className="mt-3.5 flex items-center gap-2 rounded-2xl border border-rose-200/90 bg-rose-50/95 px-4 py-2.5 text-xs text-rose-900"
            >
              <AlertCircle className="h-4 w-4 shrink-0 text-rose-600" />
              <span>{voiceError}</span>
            </div>
          )}
        </div>
      </section>

      <div className="grid gap-5 lg:grid-cols-12 lg:gap-6">
        <aside className="order-2 min-w-0 lg:order-1 lg:col-span-4">
          <div className="glass-panel overflow-hidden rounded-[24px] sm:rounded-[28px]">
            <div className="flex items-center justify-between border-b border-white/60 bg-white/40 px-5 py-3.5">
              <h3 className="text-sm font-semibold tracking-tight text-[#16171d]">
                {t.ask.conversationsHeading}
              </h3>
              <button
                type="button"
                onClick={() => {
                  setActiveConvId(undefined);
                  setHistoryBaseCount(null);
                  setTurns([]);
                }}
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
                    onClick={() => {
                      setHistoryBaseCount(null);
                      setTurns([]);
                      setActiveConvId(conv.id);
                    }}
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

        <section className="order-1 min-w-0 space-y-3.5 lg:order-2 lg:col-span-8" aria-label={t.ask.retrievalAria}>
          {turns.length === 0 && messages.length === 0 && (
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

          {turns.map((turn) => (
            <div key={turn.id} className="space-y-2.5">
              <article className="rounded-[26px] border border-white/75 bg-gradient-to-r from-[#eaecff]/85 to-[#f5ecfa]/85 p-4 shadow-xs backdrop-blur-xl">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="rounded-full bg-white/85 px-2.5 py-0.5 text-[11px] font-semibold uppercase tracking-wider text-[#4b4e5e]">
                    {turn.viaVoice ? "Voice transcript" : t.ask.userRoleLabel}
                  </span>
                  {turn.detected_language && (
                    <span className="rounded-full bg-indigo-100 px-2.5 py-0.5 text-[11px] font-medium text-indigo-900">
                      Detected: {getLanguageMeta(turn.detected_language).label}
                    </span>
                  )}
                </div>
                <p className="mt-2 whitespace-pre-line text-sm leading-relaxed text-[#16171d]">
                  {turn.transcript}
                </p>
              </article>

              <article
                className={`rounded-[26px] border p-5 backdrop-blur-xl transition ${
                  turn.insufficient_evidence
                    ? "border-amber-200/85 bg-amber-50/80 shadow-xs"
                    : "glass-panel"
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="rounded-full bg-white/85 px-2.5 py-0.5 text-[11px] font-semibold uppercase tracking-wider text-[#4b4e5e]">
                      {turn.route === "explain"
                        ? "Term Explanation (Groq)"
                        : "Record History (RAG)"}
                    </span>
                    <span className="rounded-full bg-white/70 px-2.5 py-0.5 text-[11px] font-medium text-[#4b4e5e]">
                      {getLanguageMeta(turn.language).label}
                    </span>
                    {turn.insufficient_evidence && (
                      <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-[11px] font-medium text-amber-900">
                        {t.ask.insufficientEvidence}
                      </span>
                    )}
                  </div>
                  <button
                    type="button"
                    onClick={() => playReply(turn)}
                    className="inline-flex items-center gap-1.5 rounded-full border border-white/80 bg-white/85 px-3 py-1 text-[11px] font-semibold text-[#16171d] shadow-2xs transition hover:bg-white"
                  >
                    {playingId === turn.id ? (
                      <>
                        <Square className="h-3 w-3 fill-current" />
                        <span>Stop Voice</span>
                      </>
                    ) : (
                      <>
                        <Volume2 className="h-3.5 w-3.5" />
                        <span>Play Voice Reply</span>
                      </>
                    )}
                  </button>
                </div>
                <p className="mt-2.5 whitespace-pre-line text-sm leading-relaxed text-[#16171d]">
                  {turn.answer}
                </p>
                <CitationList citations={turn.citations} />
              </article>
            </div>
          ))}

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
