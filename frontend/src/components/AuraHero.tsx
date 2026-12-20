import {
  ArrowRight,
  Calendar,
  CheckCircle2,
  FileText,
  ShieldCheck,
  Sparkles,
  Sunrise,
} from "lucide-react";
import { Link } from "react-router-dom";
import { useI18n } from "../i18n/LanguageContext";
import { BrandMark } from "./BrandMark";

interface AuraHeroProps {
  documentCount: number;
  patientCode?: string;
  patientName?: string;
  onStartUpload: () => void;
}

export function AuraHero({
  documentCount,
  patientCode,
  patientName,
  onStartUpload,
}: AuraHeroProps) {
  const { t } = useI18n();
  return (
    <section
      aria-label={t.hero.overviewAria}
      className="aura-hero-surface relative overflow-hidden rounded-[24px] sm:rounded-[32px] border border-white/55 px-5 py-6 shadow-[0_24px_70px_-28px_rgba(40,32,76,0.35)] sm:px-10 sm:py-9 lg:min-h-[365px]"
    >
      {/* Subtle atmospheric film grain */}
      <div className="aura-grain pointer-events-none absolute inset-0 opacity-45" />

      {/* Smooth ambient atmospheric light washes (clean gradients, no awkward silhouette) */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -top-24 -left-20 h-96 w-96 rounded-full bg-[#8e88c4]/40 blur-3xl"
      />
      <div
        aria-hidden="true"
        className="animate-aura-glow pointer-events-none absolute -right-12 top-1/2 h-80 w-80 -translate-y-1/2 rounded-full bg-gradient-to-tr from-[#9db4f2]/55 via-[#fde08d]/45 to-[#fb7185]/50 blur-3xl"
      />

      {/* Original crisp glass Health Passport visual showcase on the right */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute right-6 top-1/2 hidden -translate-y-1/2 lg:flex lg:items-center lg:justify-center"
      >
        <div className="relative h-[300px] w-[390px]">
          {/* Concentric delicate aura rings */}
          <div className="absolute left-1/2 top-1/2 h-64 w-64 -translate-x-1/2 -translate-y-1/2 rounded-full border border-white/30" />
          <div className="absolute left-1/2 top-1/2 h-80 w-80 -translate-x-1/2 -translate-y-1/2 rounded-full border border-white/20" />

          {/* Tilted secondary timeline card behind */}
          <div className="absolute right-0 -top-1 w-56 rotate-[4deg] rounded-2xl border border-white/50 bg-white/30 p-3 backdrop-blur-xl shadow-lg">
            <div className="flex items-center gap-2 text-white">
              <Calendar className="h-3.5 w-3.5 text-[#fde08d]" />
              <span className="text-[10px] font-semibold uppercase tracking-wider">
                {t.hero.dosageSchedule}
              </span>
            </div>
            <div className="mt-2 flex flex-wrap gap-1">
              <span className="inline-flex items-center gap-1 rounded-full bg-white/85 px-2 py-0.5 text-[10px] font-semibold text-[#16171d]">
                <Sunrise className="h-2.5 w-2.5 text-amber-600" />
                {t.schedule.times.Morning}
              </span>
              <span className="rounded-full bg-white/80 px-2 py-0.5 text-[10px] font-medium text-[#16171d]">
                {t.schedule.times.Afternoon}
              </span>
              <span className="rounded-full bg-white/80 px-2 py-0.5 text-[10px] font-medium text-[#16171d]">
                {t.schedule.times.Night}
              </span>
            </div>
          </div>

          {/* Primary frosted Health Passport card */}
          <div className="animate-aura-breathe absolute left-0 top-16 w-[290px] rounded-[26px] border border-white/70 bg-white/40 p-5 text-white backdrop-blur-2xl shadow-[0_24px_60px_-15px_rgba(39,30,78,0.3)]">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <span className="flex h-7 w-7 items-center justify-center rounded-xl bg-white/90 text-[#16171d] shadow-xs">
                  <BrandMark className="h-4 w-4" />
                </span>
                <span className="text-xs font-semibold tracking-tight text-white">
                  {t.hero.digitalPassport}
                </span>
              </div>
              <span className="rounded-full border border-white/50 bg-white/25 px-2.5 py-0.5 font-mono text-[10px] font-semibold tracking-wider text-white">
                {patientCode ?? "HP-ACTIVE"}
              </span>
            </div>

            <div className="mt-4">
              <p className="text-[10px] uppercase tracking-widest text-white/75">
                {t.hero.recordHolder}
              </p>
              <p className="mt-0.5 truncate text-sm font-semibold text-white">
                {patientName ?? t.hero.privateVaultFallback}
              </p>
            </div>

            {/* Clean minimalist pulse waveform graphic */}
            <svg viewBox="0 0 240 42" className="mt-3 h-9 w-full" fill="none">
              <path
                d="M2 24 H54 L68 10 L80 34 L94 14 L106 28 L120 24 H238"
                stroke="url(#pulse-line)"
                strokeWidth="2.4"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
              <defs>
                <linearGradient id="pulse-line" x1="0" y1="0" x2="240" y2="0">
                  <stop offset="0%" stopColor="rgba(255,255,255,0.3)" />
                  <stop offset="45%" stopColor="#fef08a" />
                  <stop offset="75%" stopColor="#ffffff" />
                  <stop offset="100%" stopColor="rgba(255,255,255,0.35)" />
                </linearGradient>
              </defs>
            </svg>

            <div className="mt-2 flex items-center justify-between border-t border-white/30 pt-2.5 text-[10px] text-white/90">
              <span className="inline-flex items-center gap-1">
                <ShieldCheck className="h-3 w-3 text-[#fde08d]" />
                {t.hero.pageLevelCitations}
              </span>
              <span className="font-semibold">
                {documentCount} {documentCount === 1 ? t.hero.docSingular : t.hero.docPlural}
              </span>
            </div>
          </div>

          {/* Floating bottom-right verification chip */}
          <div className="absolute -bottom-2 right-0 rounded-2xl border border-white/60 bg-white/90 px-3 py-2 text-[#16171d] shadow-lg backdrop-blur-md">
            <div className="flex items-center gap-2">
              <CheckCircle2 className="h-4 w-4 text-emerald-600" />
              <div>
                <p className="text-[11px] font-semibold leading-none">
                  {t.hero.evidenceVerified}
                </p>
                <p className="mt-0.5 text-[10px] text-[#57596a]">
                  {t.hero.sourceLinkedExtraction}
                </p>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Foreground Hero Content Grid */}
      <div className="relative z-10 flex flex-col justify-between gap-6 sm:min-h-[280px] sm:gap-8 lg:min-h-[300px] lg:max-w-[60%]">
        <div className="max-w-xl">
          <h2 className="text-[2.2rem] font-medium leading-[0.98] tracking-[-0.04em] text-white drop-shadow-[0_4px_26px_rgba(39,30,78,0.18)] sm:text-[3.75rem] lg:text-[4.25rem]">
            {t.hero.titleLine1}
            <br />
            {t.hero.titleLine2}
          </h2>
        </div>

        <div className="flex flex-col justify-between gap-5 sm:gap-6">
          <div className="max-w-xl space-y-4 sm:space-y-5">
            <p className="max-w-md text-[13.5px] leading-relaxed text-white/95 drop-shadow-[0_1px_12px_rgba(35,28,70,0.2)] sm:text-sm">
              {t.hero.description}
            </p>

            <div className="grid grid-cols-2 gap-2.5 sm:flex sm:flex-wrap sm:items-center">
              <button
                type="button"
                onClick={onStartUpload}
                className="group col-span-2 inline-flex min-h-[44px] items-center justify-between gap-3 rounded-xl bg-white py-1.5 pl-4 pr-1.5 text-xs font-semibold text-[#16171d] shadow-[0_14px_30px_-10px_rgba(22,23,29,0.3)] transition hover:-translate-y-0.5 hover:bg-white/95 sm:w-auto sm:justify-start sm:text-sm"
              >
                <span>{t.hero.uploadCta}</span>
                <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#16171d] text-white transition group-hover:translate-x-0.5">
                  <ArrowRight className="h-4 w-4" />
                </span>
              </button>

              <Link
                to="/timeline"
                className="inline-flex min-h-[44px] items-center justify-center rounded-xl border border-white/45 bg-white/18 px-3 text-center text-xs font-medium text-white backdrop-blur-md transition hover:bg-white/28 sm:px-4 sm:text-sm"
              >
                {t.hero.timelineCta}
              </Link>

              <Link
                to="/ask"
                className="inline-flex min-h-[44px] items-center justify-center rounded-xl border border-white/45 bg-white/18 px-3 text-center text-xs font-medium text-white backdrop-blur-md transition hover:bg-white/28 sm:px-4 sm:text-sm"
              >
                {t.hero.askCta}
              </Link>
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-white/40 bg-white/18 px-3.5 py-2.5 backdrop-blur-md lg:hidden">
            <div className="flex items-center gap-2.5">
              <div className="flex -space-x-2">
                <span className="flex h-7 w-7 items-center justify-center rounded-full border border-white/70 bg-white/85 text-[#4e5694] shadow-xs">
                  <FileText className="h-3.5 w-3.5" />
                </span>
                <span className="flex h-7 w-7 items-center justify-center rounded-full border border-white/70 bg-[#fde8df] text-[#b45349] shadow-xs">
                  <CheckCircle2 className="h-3.5 w-3.5" />
                </span>
                <span className="flex h-7 w-7 items-center justify-center rounded-full border border-white/70 bg-[#e6ebff] text-[#434e8c] shadow-xs">
                  <Sparkles className="h-3.5 w-3.5" />
                </span>
              </div>
              <p className="text-xs font-semibold text-white">
                {documentCount > 0
                  ? `${documentCount} ${documentCount === 1 ? t.hero.recordSingular : t.hero.recordPlural} ${t.hero.organizedSuffix}`
                  : t.hero.pageLevelCitations}
              </p>
            </div>
            {patientCode && (
              <span className="rounded-full border border-white/50 bg-white/25 px-2.5 py-0.5 font-mono text-[10px] font-semibold text-white">
                {patientCode}
              </span>
            )}
          </div>
        </div>
      </div>
    </section>
  );
}
