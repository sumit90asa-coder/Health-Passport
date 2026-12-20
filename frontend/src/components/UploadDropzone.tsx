import { useRef, useState } from "react";
import { UploadCloud, AlertCircle, Loader2 } from "lucide-react";
import { uploadFileSchema, type OcrEngine } from "../lib/api";

interface UploadDropzoneProps {
  onUpload: (file: File, ocrEngine: OcrEngine) => void;
  isUploading: boolean;
  progress: number;
  serverError: string | null;
}

export function UploadDropzone({
  onUpload,
  isUploading,
  progress,
  serverError,
}: UploadDropzoneProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [validationError, setValidationError] = useState<string | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  const [ocrEngine, setOcrEngine] = useState<OcrEngine>("paddleocr");

  const handleFile = (file: File | undefined) => {
    setValidationError(null);
    if (!file) return;
    const parsed = uploadFileSchema.safeParse(file);
    if (!parsed.success) {
      setValidationError(parsed.error.issues[0]?.message ?? "Invalid file.");
      return;
    }
    onUpload(parsed.data, ocrEngine);
  };

  const error = validationError ?? serverError;

  return (
    <section
      aria-label="Upload medical document"
      className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs"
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
        className={`flex flex-col items-center justify-center rounded-lg border-2 border-dashed px-4 py-8 text-center transition-colors ${
          isDragging
            ? "border-health-600 bg-health-50"
            : "border-slate-300 bg-slate-50/60 hover:border-health-600/60"
        }`}
      >
        <div className="mb-3 rounded-full bg-health-50 p-3 text-health-700">
          {isUploading ? (
            <Loader2 className="h-6 w-6 animate-spin" />
          ) : (
            <UploadCloud className="h-6 w-6" />
          )}
        </div>

        <h2 className="text-base font-semibold text-slate-900">
          Upload a medical document
        </h2>
        <p className="mt-1 max-w-md text-sm text-slate-600">
          Prescriptions, laboratory reports, or discharge summaries. PDF, JPG, or PNG up to 15 MB.
        </p>

        <div className="mt-4 flex items-center gap-2">
          <label htmlFor="ocr-engine-select" className="text-xs font-medium text-slate-700">
            OCR model
          </label>
          <select
            id="ocr-engine-select"
            value={ocrEngine}
            disabled={isUploading}
            onChange={(e) => setOcrEngine(e.target.value as OcrEngine)}
            className="min-h-[36px] rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-health-600 disabled:cursor-not-allowed disabled:opacity-60"
          >
            <option value="paddleocr">PaddleOCR (Fast, CPU)</option>
            <option value="deepseek">DeepSeek-OCR (GPU, Tables &amp; Handwriting)</option>
            <option value="hybrid">Hybrid (PaddleOCR + DeepSeek-OCR)</option>
          </select>
        </div>

        <input
          ref={inputRef}
          type="file"
          accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png"
          className="sr-only"
          aria-label="Choose medical document file"
          disabled={isUploading}
          onChange={(e) => {
            handleFile(e.target.files?.[0]);
            e.target.value = "";
          }}
        />

        <button
          type="button"
          disabled={isUploading}
          onClick={() => inputRef.current?.click()}
          className="mt-4 inline-flex min-h-[44px] items-center justify-center rounded-lg bg-health-600 px-5 py-2.5 text-sm font-medium text-white transition hover:bg-health-700 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-health-600 disabled:cursor-not-allowed disabled:opacity-60"
        >
          {isUploading ? "Uploading & processing..." : "Choose file"}
        </button>

        {isUploading && (
          <div className="mt-4 w-full max-w-xs" role="progressbar" aria-valuenow={progress} aria-valuemin={0} aria-valuemax={100}>
            <div className="h-2 w-full overflow-hidden rounded-full bg-slate-200">
              <div
                className="h-full bg-health-600 transition-all duration-150"
                style={{ width: `${progress}%` }}
              />
            </div>
            <p className="mt-1.5 text-xs text-slate-600">
              {progress < 100 ? `Uploading ${progress}%` : "Running extraction and verification..."}
            </p>
          </div>
        )}
      </div>

      {error && (
        <div
          role="alert"
          className="mt-3 flex items-start gap-2 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2.5 text-sm text-rose-800"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}
    </section>
  );
}
