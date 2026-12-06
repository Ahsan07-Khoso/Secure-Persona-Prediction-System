import type { AxiosResponse } from "axios";
import type { ListParams, Paginated } from "../types/api";
import type { Colleague, FileShare, ProtectedFile, Sensitivity, ShareRequest } from "../types/models";
import { apiClient, blobErrorToApiError, cleanParams, saveBlobResponse, unwrap } from "./client";

export const fileApi = {
  list: (params: ListParams) =>
    unwrap<Paginated<ProtectedFile>>(apiClient.get("/files/", { params: cleanParams(params) })),

  upload(file: File, sensitivity: Sensitivity, description: string, onProgress?: (percent: number) => void, department = "") {
    const form = new FormData();
    form.append("file", file);
    form.append("sensitivity", sensitivity);
    form.append("description", description);
    form.append("department", department);
    return unwrap<ProtectedFile>(
      apiClient.post("/files/", form, {
        headers: { "Content-Type": "multipart/form-data" },
        timeout: 120000,
        onUploadProgress: (event: { loaded: number; total?: number }) => {
          if (onProgress && event.total) onProgress(Math.round((event.loaded / event.total) * 100));
        },
      }),
    );
  },

  update: (id: number, payload: Partial<{ sensitivity: Sensitivity; description: string; department: string }>) =>
    unwrap<ProtectedFile>(apiClient.patch(`/files/${id}/`, payload)),

  remove: (id: number) => unwrap<null>(apiClient.delete(`/files/${id}/`)),

  async download(file: ProtectedFile) {
    try {
      const response: AxiosResponse<Blob> = await apiClient.get(`/files/${file.id}/download/`, {
        responseType: "blob",
        timeout: 120000,
      });
      saveBlobResponse(response, file.original_filename);
    } catch (error) {
      throw await blobErrorToApiError(error);
    }
  },

  /** Send a file to colleagues. The server refuses the whole request if any recipient fails the policy. */
  share: (id: number, payload: ShareRequest) => unwrap<FileShare[]>(apiClient.post(`/files/${id}/share/`, payload)),
  /** ?box=received (default), sent, or all (administrators: the whole organisation). */
  shares: (params: ListParams) =>
    unwrap<Paginated<FileShare>>(apiClient.get("/files/shares/", { params: cleanParams(params) })),
  revokeShare: (id: number) => unwrap<FileShare>(apiClient.post(`/files/shares/${id}/revoke/`)),
  colleagues: (search = "") =>
    unwrap<Colleague[]>(apiClient.get("/files/colleagues/", { params: search ? { search } : {} })),

  async downloadShared(share: FileShare) {
    try {
      const response: AxiosResponse<Blob> = await apiClient.get(`/files/shares/${share.id}/download/`, {
        responseType: "blob",
        timeout: 120000,
      });
      saveBlobResponse(response, share.file.original_filename);
    } catch (error) {
      throw await blobErrorToApiError(error);
    }
  },
};
