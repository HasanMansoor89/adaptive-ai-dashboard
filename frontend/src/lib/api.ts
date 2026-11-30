import type {
  AuthResponse,
  BatchUploadResponse,
  ChartType,
  DashboardQuery,
  DashboardView,
  DatasetDetail,
  DatasetSummary,
  DomainName,
  EmailDelivery,
  ExcelExportPreview,
  ExportRecord,
  FieldDataType,
  ForgotPasswordResponse,
  GmailIntegrationStatus,
  Project,
  ReportSection,
  ReportingContext,
  SourceFile,
  User,
} from "./types";

const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, "") ?? "http://localhost:8000/api/v1";

export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (!(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers,
    credentials: "include",
  });

  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    try {
      const parsed = (await response.json()) as { detail?: string | Array<{ msg?: string }> };
      if (typeof parsed.detail === "string") {
        detail = parsed.detail;
      } else if (Array.isArray(parsed.detail) && parsed.detail[0]?.msg) {
        detail = parsed.detail[0].msg;
      }
    } catch {
      // Keep fallback status message when response body is not JSON.
    }
    throw new ApiError(detail, response.status);
  }

  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

export function buildDownloadHref(downloadUrl: string | null): string | null {
  if (!downloadUrl) return null;
  if (downloadUrl.startsWith("http://") || downloadUrl.startsWith("https://")) {
    return downloadUrl;
  }
  const origin = API_BASE.replace(/\/api\/v1$/, "");
  return `${origin}${downloadUrl}`;
}

export function formatUtcToLocal(isoUtc: string): string {
  const date = new Date(isoUtc);
  if (Number.isNaN(date.getTime())) {
    return isoUtc;
  }
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}

export function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export const api = {
  register(body: { email: string; full_name: string; password: string }): Promise<AuthResponse> {
    return request<AuthResponse>("/auth/register", {
      method: "POST",
      body: JSON.stringify(body),
    });
  },
  login(body: { email: string; password: string }): Promise<AuthResponse> {
    return request<AuthResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify(body),
    });
  },
  logout(): Promise<void> {
    return request<void>("/auth/logout", { method: "POST" });
  },
  forgotPassword(email: string): Promise<ForgotPasswordResponse> {
    return request<ForgotPasswordResponse>("/auth/forgot-password", {
      method: "POST",
      body: JSON.stringify({ email }),
    });
  },
  resetPassword(token: string, newPassword: string): Promise<{ message: string }> {
    return request<{ message: string }>("/auth/reset-password", {
      method: "POST",
      body: JSON.stringify({ token, new_password: newPassword }),
    });
  },
  me(): Promise<User> {
    return request<User>("/auth/me");
  },
  listProjects(): Promise<Project[]> {
    return request<Project[]>("/projects");
  },
  createProject(body: {
    name: string;
    description?: string;
    reporting_context?: ReportingContext;
  }): Promise<Project> {
    return request<Project>("/projects", {
      method: "POST",
      body: JSON.stringify(body),
    });
  },
  getProject(projectId: string): Promise<Project> {
    return request<Project>(`/projects/${encodeURIComponent(projectId)}`);
  },
  deleteProject(projectId: string): Promise<void> {
    return request<void>(`/projects/${encodeURIComponent(projectId)}`, {
      method: "DELETE",
    });
  },
  listProjectFiles(projectId: string): Promise<SourceFile[]> {
    return request<SourceFile[]>(`/projects/${encodeURIComponent(projectId)}/files`);
  },
  reprocessFile(fileId: string): Promise<SourceFile> {
    return request<SourceFile>(`/files/${encodeURIComponent(fileId)}/reprocess`, {
      method: "POST",
    });
  },
  deleteFile(fileId: string): Promise<void> {
    return request<void>(`/files/${encodeURIComponent(fileId)}`, {
      method: "DELETE",
    });
  },
  uploadProjectFiles(projectId: string, files: File[]): Promise<BatchUploadResponse> {
    const formData = new FormData();
    for (const file of files) {
      formData.append("files", file);
    }
    return request<BatchUploadResponse>(`/projects/${encodeURIComponent(projectId)}/files`, {
      method: "POST",
      body: formData,
    });
  },
  listProjectDatasets(projectId: string): Promise<DatasetSummary[]> {
    return request<DatasetSummary[]>(`/projects/${encodeURIComponent(projectId)}/datasets`);
  },
  getDataset(datasetId: string): Promise<DatasetDetail> {
    return request<DatasetDetail>(`/datasets/${encodeURIComponent(datasetId)}`);
  },
  patchDatasetMappings(
    datasetId: string,
    body: {
      mappings?: Array<{
        mapping_id: string;
        canonical_field?: string;
        data_type?: FieldDataType;
      }>;
      cell_overrides?: Array<{ row_index: number; column_key: string; value: unknown }>;
      issue_resolutions?: Array<{ issue_id: string; resolution: "accepted" | "dismissed" }>;
      confirm_mappings?: boolean;
    }
  ): Promise<DatasetDetail> {
    return request<DatasetDetail>(`/datasets/${encodeURIComponent(datasetId)}/mappings`, {
      method: "PATCH",
      body: JSON.stringify(body),
    });
  },
  generateDashboard(
    projectId: string,
    body: { dataset_id?: string; domain_override?: DomainName; title?: string } = {}
  ): Promise<DashboardView> {
    return request<DashboardView>(
      `/projects/${encodeURIComponent(projectId)}/dashboard/generate`,
      { method: "POST", body: JSON.stringify(body) }
    );
  },
  getLatestDashboard(projectId: string): Promise<DashboardView | null> {
    return request<DashboardView | null>(`/projects/${encodeURIComponent(projectId)}/dashboard`);
  },
  queryDashboard(dashboardId: string, query: DashboardQuery): Promise<DashboardView> {
    return request<DashboardView>(`/dashboards/${encodeURIComponent(dashboardId)}/query`, {
      method: "POST",
      body: JSON.stringify(query),
    });
  },
  patchDashboard(
    dashboardId: string,
    body: {
      title?: string;
      domain_override?: DomainName;
      widgets?: Array<{ id: string; title?: string; chart_type?: ChartType }>;
      remove_widget_ids?: string[];
    }
  ): Promise<DashboardView> {
    return request<DashboardView>(`/dashboards/${encodeURIComponent(dashboardId)}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    });
  },
  previewExcelExport(
    projectId: string,
    body: { dataset_ids: string[]; segment_by?: string | null }
  ): Promise<ExcelExportPreview> {
    return request<ExcelExportPreview>(
      `/projects/${encodeURIComponent(projectId)}/exports/xlsx/preview`,
      { method: "POST", body: JSON.stringify(body) }
    );
  },
  createExcelExport(
    projectId: string,
    body: { dataset_ids: string[]; segment_by?: string | null }
  ): Promise<ExportRecord> {
    return request<ExportRecord>(`/projects/${encodeURIComponent(projectId)}/exports/xlsx`, {
      method: "POST",
      body: JSON.stringify(body),
    });
  },
  createPdfReport(
    projectId: string,
    body: {
      reporting_period: string;
      sections: ReportSection[];
      custom_summary?: string;
      filters: DashboardQuery;
    }
  ): Promise<ExportRecord> {
    return request<ExportRecord>(`/projects/${encodeURIComponent(projectId)}/reports/pdf`, {
      method: "POST",
      body: JSON.stringify(body),
    });
  },
  listExports(projectId: string): Promise<ExportRecord[]> {
    return request<ExportRecord[]>(`/projects/${encodeURIComponent(projectId)}/exports`);
  },
  getGmailStatus(): Promise<GmailIntegrationStatus> {
    return request<GmailIntegrationStatus>("/integrations/gmail/status");
  },
  getGmailConnectUrl(): Promise<{ authorize_url: string }> {
    return request<{ authorize_url: string }>("/integrations/gmail/connect");
  },
  disconnectGmail(): Promise<void> {
    return request<void>("/integrations/gmail", { method: "DELETE" });
  },
  listProjectEmails(projectId: string): Promise<EmailDelivery[]> {
    return request<EmailDelivery[]>(`/projects/${encodeURIComponent(projectId)}/emails`);
  },
  createEmailDraft(
    projectId: string,
    body: {
      recipients: string[];
      subject: string;
      body: string;
      attachment_ids: string[];
    }
  ): Promise<EmailDelivery> {
    return request<EmailDelivery>(`/projects/${encodeURIComponent(projectId)}/emails/draft`, {
      method: "POST",
      body: JSON.stringify(body),
    });
  },
  confirmAndSendEmail(
    deliveryId: string,
    body: {
      confirm_send: boolean;
      recipients: string[];
      subject: string;
      body: string;
      attachment_ids: string[];
    }
  ): Promise<EmailDelivery> {
    return request<EmailDelivery>(`/emails/${encodeURIComponent(deliveryId)}/send`, {
      method: "POST",
      body: JSON.stringify(body),
    });
  },
  reconcileEmail(
    deliveryId: string,
    body: { resolution: "sent" | "failed"; provider_message_id?: string; note?: string }
  ): Promise<EmailDelivery> {
    return request<EmailDelivery>(`/emails/${encodeURIComponent(deliveryId)}/reconcile`, {
      method: "POST",
      body: JSON.stringify(body),
    });
  },
};
