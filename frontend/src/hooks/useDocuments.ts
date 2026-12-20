import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, getCurrentUserEmail, type OcrEngine } from "../lib/api";

export function useHealth() {
  return useQuery({
    queryKey: ["health"],
    queryFn: api.health,
    staleTime: 30_000,
    retry: 1,
  });
}

export function useDocuments() {
  const userEmail = getCurrentUserEmail();
  return useQuery({
    queryKey: ["documents", userEmail],
    queryFn: api.listDocuments,
  });
}

export function useDocument(documentId: string | undefined) {
  const userEmail = getCurrentUserEmail();
  return useQuery({
    queryKey: ["documents", userEmail, documentId],
    queryFn: () => api.getDocument(documentId!),
    enabled: Boolean(documentId),
    refetchInterval: (query) => {
      const status = query.state.data?.processing_status;
      if (status && ["uploaded", "validating", "extracting", "classifying"].includes(status)) {
        return 1500;
      }
      return false;
    },
  });
}

export function useUploadDocument(onProgress?: (percent: number) => void) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ file, ocrEngine }: { file: File; ocrEngine: OcrEngine }) =>
      api.uploadDocument(file, ocrEngine, onProgress),
    onSuccess: (doc) => {
      queryClient.invalidateQueries({ queryKey: ["documents"] });
      queryClient.setQueryData(["documents", getCurrentUserEmail(), doc.id], doc);
    },
  });
}

export function useDeleteDocument() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (documentId: string) => api.deleteDocument(documentId),
    onSuccess: (_data, documentId) => {
      queryClient.invalidateQueries({ queryKey: ["documents"] });
      queryClient.removeQueries({ queryKey: ["documents", getCurrentUserEmail(), documentId] });
      queryClient.invalidateQueries({ queryKey: ["shares"] });
    },
  });
}

export function useShareGrants() {
  const userEmail = getCurrentUserEmail();
  return useQuery({
    queryKey: ["shares", "mine", userEmail],
    queryFn: api.listShareGrants,
  });
}

export function useCreateShareGrant() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: api.createShareGrant,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["shares"] });
    },
  });
}

export function useRevokeShareGrant() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (grantId: string) => api.revokeShareGrant(grantId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["shares"] });
    },
  });
}

export function useSharedWithMe() {
  const userEmail = getCurrentUserEmail();
  return useQuery({
    queryKey: ["shares", "with-me", userEmail],
    queryFn: api.listSharedWithMe,
  });
}

export function useSharedLink(token: string | undefined) {
  const userEmail = getCurrentUserEmail();
  return useQuery({
    queryKey: ["shares", "link", userEmail, token],
    queryFn: () => api.getSharedLink(token!),
    enabled: Boolean(token),
    retry: false,
  });
}
