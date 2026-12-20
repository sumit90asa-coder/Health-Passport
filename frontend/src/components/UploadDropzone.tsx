import { forwardRef, useImperativeHandle, useMemo, useRef, useState } from "react";
import { AlertCircle, ArrowUpRight, Cpu, Loader2, Shield, UploadCloud } from "lucide-react";
import { ALLOWED_EXTENSIONS, MAX_FILE_SIZE_BYTES, type OcrEngine } from "../lib/api";
import { useI18n } from "../i18n/LanguageContext";
import { formatMessage } from "../i18n/translations";
import { AuraSelect, type AuraSelectOption } from "./AuraSelect";

interface UploadDropzoneProps {
  onUpload: (file: File, ocrEngine: OcrEngine) => void;
  isUploading: boolean;
  progress: number;
  serverError: string | null;
}

export interface UploadDropzoneHandle {
  openFilePicker: () => void;
}

export const UploadDropzone = forwardRef<UploadDropzoneHandle, UploadDropzoneProps>(
  function UploadDropzone({ onUpload, isUploading, progress, serverError }, ref) {
    const { t } = useI18n();
    const inputRef = useRef<HTMLInputElement>(null);
    const [validationError, setValidationError] = useState<string | null>(null);
    const [isDragging, setIsDragging] = useState(false);
    const [ocrEngine, setOcrEngine] = useState<OcrEngine>("paddleocr");

    const ocrOptions = useMemo<AuraSelectOption<OcrEngine>[]>(
      () => [
        {
          value: "paddleocr",
          label: t.upload.ocrOptions.paddleocr.label,
          description: t.upload.ocrOptions.paddleocr.description,
        },
        {
          value: "deepseek",
          label: t.upload.ocrOptions.deepseek.label,
          description: t.upload.ocrOptions.deepseek.description,
        },
        {
          value: "hybrid",
          label: t.upload.ocrOptions.hybrid.label,
          description: t.upload.ocrOptions.hybrid.description,
        },
      ],
      [t]
    );

    useImperativeHandle(ref, () => ({
      openFilePicker: () => inputRef.current?.click(),
    }));

    const handleFile = (file: File | undefined) => {
      setValidationError(null);
      if (!file) return;
      if (!(file instanceof File)) {
        setValidationError(t.upload.validation.noFile);
        return;
      }
      const lower = file.name.toLowerCase();
      if (!ALLOWED_EXTENSIONS.some((ext) => lower.endsWith(ext))) {
        setValidationError(t.upload.validation.badExtension);
        return;
      }
      if (file.size <= 0) {
        setValidationError(t.upload.validation.empty);
        return;
      }
      if (file.size > MAX_FILE_SIZE_BYTES) {
        setValidationError(t.upload.validation.tooLarge);
        return;
      }
      onUpload(file, ocrEngine);
    };

    const error = validationError ?? serverError;

    return (
      <section
        id="upload-dropzone"
        aria-label={t.upload.sectionAria}
        className="glass-panel relative z-30 flex h-full flex-col justify-center rounded-[24px] p-3.5 sm:rounded-[28px] sm:p-5"
      >
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setIsDragging(true);
          }}
          onDragLeave={() => setIsDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setIsDragging(false);
            handleFile(e.dataTransfer.files?.[0]);
          }}
          className={`relative flex flex-1 flex-col items-center justify-center rounded-[18px] border-2 border-dashed px-4 py-5 text-center transition-all sm:rounded-[22px] sm:px-5 sm:py-6 ${
            isDragging
              ? "scale-[1.005] border-[#7874b8] bg-gradient-to-br from-[#eef0ff]/85 via-white/85 to-[#fdf0f3]/85 shadow-inner"
              : "border-[#b6b1dc]/70 bg-white/55 hover:border-[#8e88cc]/80 hover:bg-white/70"
          }`}
        >
          {/* Soft ambient aura halo behind icon */}
          <div className="relative mb-3.5 flex h-14 w-14 items-center justify-center">
            <div
              aria-hidden="true"
              className="absolute inset-0 rounded-full bg-gradient-to-tr from-[#9db4f2]/55 via-[#e3b4bf]/55 to-[#fde08d]/60 blur-md"
            />
            <div className="relative flex h-12 w-12 items-center justify-center rounded-2xl border border-white/80 bg-white/90 text-[#16171d] shadow-sm">
              {isUploading ? (
                <Loader2 className="h-5 w-5 animate-spin text-[#5b63a6]" />
              ) : (
                <UploadCloud className="h-5 w-5 text-[#16171d]" />
              )}
            </div>
          </div>

          <h2 className="text-base font-semibold tracking-tight text-[#16171d] sm:text-lg">
            {t.upload.title}
          </h2>
          <p className="mt-1 max-w-md text-xs leading-relaxed text-[#525566] sm:text-sm">
            {t.upload.subtitle}
          </p>

          <div className="mt-4 flex w-full max-w-sm flex-col gap-1.5 rounded-2xl border border-white/80 bg-white/75 p-2.5 shadow-2xs sm:inline-flex sm:w-auto sm:max-w-none sm:flex-row sm:items-center sm:px-3 sm:py-1.5">
            <label htmlFor="ocr-engine-select" className="text-left text-xs font-semibold text-[#474a59] sm:whitespace-nowrap sm:text-center">
              {t.upload.ocrLabel}
            </label>
            <AuraSelect<OcrEngine>
              id="ocr-engine-select"
              ariaLabel={t.upload.ocrLabel}
              value={ocrEngine}
              disabled={isUploading}
              options={ocrOptions}
              onChange={setOcrEngine}
              icon={<Cpu className="h-3.5 w-3.5" />}
              nativeSelectForTest
              className="w-full sm:min-w-[235px]"
            />
          </div>

          <input
            ref={inputRef}
            type="file"
            accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png"
            className="sr-only"
            aria-label={t.upload.chooseFileAria}
            disabled={isUploading}
            onChange={(e) => {
              handleFile(e.target.files?.[0]);
              e.target.value = "";
            }}
          />

          <div className="mt-4 flex w-full flex-col items-stretch justify-center gap-2.5 sm:mt-5 sm:w-auto sm:flex-row sm:flex-wrap sm:items-center sm:gap-3">
            <button
              type="button"
              disabled={isUploading}
              onClick={() => inputRef.current?.click()}
              className="inline-flex min-h-[44px] w-full items-center justify-center gap-2 rounded-xl bg-[#16171d] px-5 py-2.5 text-sm font-semibold text-white shadow-[0_12px_24px_-10px_rgba(22,23,29,0.45)] transition hover:-translate-y-0.5 hover:bg-[#272935] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#16171d] disabled:cursor-not-allowed disabled:opacity-60 sm:w-auto"
            >
              <span>{isUploading ? t.upload.uploadingBtn : t.upload.chooseFileBtn}</span>
              {!isUploading && <ArrowUpRight className="h-4 w-4 text-white/80" />}
            </button>

            <span className="inline-flex items-center justify-center gap-1.5 rounded-xl border border-white/75 bg-white/70 px-3 py-2 text-xs text-[#4f5262]">
              <Shield className="h-3.5 w-3.5 shrink-0 text-[#5b63a6]" />
              {t.upload.privacyNote}
            </span>
          </div>

          {isUploading && (
            <div
              className="mt-5 w-full max-w-xs"
              role="progressbar"
              aria-valuenow={progress}
              aria-valuemin={0}
              aria-valuemax={100}
            >
              <div className="h-2 w-full overflow-hidden rounded-full bg-white/80 p-0.5 shadow-inner">
                <div
                  className="h-full rounded-full bg-gradient-to-r from-[#7e8ce0] via-[#d789a8] to-[#f4a27e] transition-all duration-150"
                  style={{ width: `${progress}%` }}
                />
              </div>
              <p className="mt-1.5 text-xs font-medium text-[#4a4d5d]">
                {progress < 100
                  ? formatMessage(t.upload.uploadingPct, { pct: progress })
                  : t.upload.extractingWait}
              </p>
            </div>
          )}
        </div>

        {error && (
          <div
            role="alert"
            className="mt-3 flex items-start gap-2 rounded-2xl border border-rose-200/90 bg-rose-50/90 px-4 py-3 text-sm text-rose-900"
          >
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600" />
            <span>{error}</span>
          </div>
        )}
      </section>
    );
  }
);
