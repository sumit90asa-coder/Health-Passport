import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { FileSearch } from "lucide-react";
import { AuraHero } from "../components/AuraHero";
import { UploadDropzone, type UploadDropzoneHandle } from "../components/UploadDropzone";
import { SharePanel } from "../features/shares/SharePanel";
import { getAuthCacheKey, type OcrEngine } from "../lib/api";
import { DocumentList } from "../features/documents/DocumentList";
import { DocumentDetailView } from "../features/documents/DocumentDetail";
import { useI18n } from "../i18n/LanguageContext";
import {
  useCurrentProfile,
  useDeleteDocument,
  useDocument,
  useDocuments,
  useUploadDocument,
} from "../hooks/useDocuments";

export function WorkspacePage() {
  const { t } = useI18n();
  const [searchParams] = useSearchParams();
  const docParam = searchParams.get("doc") ?? undefined;
  const pageParam = Number(searchParams.get("page") ?? "1");
  const initialPage = Number.isFinite(pageParam) && pageParam > 0 ? pageParam : 1;

  const [selectedId, setSelectedId] = useState<string | undefined>(docParam);
  const [uploadProgress, setUploadProgress] = useState(0);
  const uploadRef = useRef<UploadDropzoneHandle>(null);
  const authKey = getAuthCacheKey();

  useEffect(() => {
    if (docParam) {
      setSelectedId(docParam);
      const target = document.getElementById("document-workspace");
      target?.scrollIntoView?.({ behavior: "smooth", block: "start" });
    } else {
      setSelectedId(undefined);
    }
  }, [docParam, authKey]);

  const documentsQuery = useDocuments();
  const documents = documentsQuery.data ?? [];
  const profileQuery = useCurrentProfile();
  const canFetchSelected =
    Boolean(selectedId) &&
    (selectedId === docParam || documents.some((d) => d.id === selectedId));
  const detailQuery = useDocument(canFetchSelected ? selectedId : undefined);
  const uploadMutation = useUploadDocument((pct) => setUploadProgress(pct));
  const deleteMutation = useDeleteDocument();

  const handleUpload = (file: File, ocrEngine: OcrEngine) => {
    setUploadProgress(0);
    uploadMutation.mutate(
      { file, ocrEngine },
      {
        onSuccess: (doc) => {
          setSelectedId(doc.id);
          setUploadProgress(100);
        },
        onError: () => {
          setUploadProgress(0);
        },
      }
    );
  };

  const handleDelete = (id: string) => {
    deleteMutation.mutate(id, {
      onSuccess: () => {
        if (selectedId === id) setSelectedId(undefined);
      },
    });
  };

  const handleStartUpload = () => {
    const el = document.getElementById("upload-dropzone");
    el?.scrollIntoView?.({ behavior: "smooth", block: "center" });
    uploadRef.current?.openFilePicker();
  };

  return (
    <div className="space-y-5">
      <AuraHero
        documentCount={documents.length}
        patientCode={profileQuery.data?.patient_code}
        patientName={profileQuery.data?.name}
        onStartUpload={handleStartUpload}
      />

      <div className="grid items-stretch gap-5 lg:grid-cols-12">
        <div className="min-w-0 lg:col-span-6">
          <UploadDropzone
            ref={uploadRef}
            onUpload={handleUpload}
            isUploading={uploadMutation.isPending}
            progress={uploadProgress}
            serverError={
              uploadMutation.error instanceof Error ? uploadMutation.error.message : null
            }
          />
        </div>

        <aside className="min-w-0 lg:col-span-6" aria-label="Uploaded documents vault">
          <DocumentList
            documents={documents}
            selectedId={selectedId}
            onSelect={setSelectedId}
            onDelete={handleDelete}
            isLoading={documentsQuery.isLoading}
            isError={documentsQuery.isError}
          />
        </aside>
      </div>

      <SharePanel documents={documents} />

      <section id="document-workspace" aria-label={t.workspace.detailsAria}>
        {!selectedId && (
          <div className="glass-panel flex min-h-[200px] flex-col items-center justify-center rounded-[28px] border-dashed border-white/75 p-8 text-center">
            <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-br from-[#e7e6fa] via-[#f6e8ee] to-[#fbeee0] text-[#555992] shadow-xs">
              <FileSearch className="h-5 w-5" />
            </div>
            <h2 className="mt-3.5 text-base font-semibold tracking-tight text-[#16171d]">
              {t.workspace.selectTitle}
            </h2>
            <p className="mt-1 max-w-md text-sm leading-relaxed text-[#57596a]">
              {t.workspace.selectSubtitle}
            </p>
          </div>
        )}

        {selectedId && detailQuery.isLoading && (
          <div className="glass-panel rounded-[28px] p-6 text-sm text-[#4e5161]">
            <div className="flex items-center gap-3">
              <div className="h-2.5 w-2.5 animate-pulse rounded-full bg-[#8a86ca]" />
              {t.workspace.loadingDetail}
            </div>
          </div>
        )}

        {selectedId && detailQuery.isError && (
          <div
            role="alert"
            className="glass-panel rounded-[28px] border-rose-200/80 bg-rose-50/85 p-6 text-sm text-rose-900"
          >
            {t.workspace.errorDetail}
          </div>
        )}

        {selectedId && detailQuery.data && (
          <DocumentDetailView
            document={detailQuery.data}
            initialPage={selectedId === docParam ? initialPage : 1}
          />
        )}
      </section>
    </div>
  );
}
