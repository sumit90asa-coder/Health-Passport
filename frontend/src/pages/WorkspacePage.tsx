import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { FileSearch } from "lucide-react";
import { UploadDropzone } from "../components/UploadDropzone";
import { SharePanel } from "../features/shares/SharePanel";
import type { OcrEngine } from "../lib/api";
import { DocumentList } from "../features/documents/DocumentList";
import { DocumentDetailView } from "../features/documents/DocumentDetail";
import {
  useDeleteDocument,
  useDocument,
  useDocuments,
  useUploadDocument,
} from "../hooks/useDocuments";

export function WorkspacePage() {
  const [searchParams] = useSearchParams();
  const docParam = searchParams.get("doc") ?? undefined;
  const pageParam = Number(searchParams.get("page") ?? "1");
  const initialPage = Number.isFinite(pageParam) && pageParam > 0 ? pageParam : 1;

  const [selectedId, setSelectedId] = useState<string | undefined>(docParam);
  const [uploadProgress, setUploadProgress] = useState(0);

  useEffect(() => {
    if (docParam) setSelectedId(docParam);
  }, [docParam]);

  const documentsQuery = useDocuments();
  const detailQuery = useDocument(selectedId);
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

  return (
    <div className="space-y-6">
      <UploadDropzone
        onUpload={handleUpload}
        isUploading={uploadMutation.isPending}
        progress={uploadProgress}
        serverError={uploadMutation.error instanceof Error ? uploadMutation.error.message : null}
      />

      <SharePanel documents={documentsQuery.data ?? []} />

      <div className="grid gap-6 lg:grid-cols-12">
        <aside className="lg:col-span-4">
          <DocumentList
            documents={documentsQuery.data ?? []}
            selectedId={selectedId}
            onSelect={setSelectedId}
            onDelete={handleDelete}
            isLoading={documentsQuery.isLoading}
            isError={documentsQuery.isError}
          />
        </aside>

        <section className="lg:col-span-8" aria-label="Document details">
          {!selectedId && (
            <div className="flex min-h-[260px] flex-col items-center justify-center rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center">
              <FileSearch className="h-9 w-9 text-slate-300" />
              <h2 className="mt-3 text-base font-medium text-slate-900">
                Select a document to inspect evidence
              </h2>
              <p className="mt-1 max-w-sm text-sm text-slate-500">
                Every extracted fact links back to its supporting quotation and exact source page.
              </p>
            </div>
          )}

          {selectedId && detailQuery.isLoading && (
            <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-600">
              Loading document details...
            </div>
          )}

          {selectedId && detailQuery.isError && (
            <div
              role="alert"
              className="rounded-xl border border-rose-200 bg-rose-50 p-6 text-sm text-rose-800"
            >
              Could not load the selected document.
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
    </div>
  );
}
