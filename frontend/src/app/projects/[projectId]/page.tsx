"use client";

import {
  ArrowRight,
  ChevronRight,
  Download,
  FileSpreadsheet,
  RefreshCw,
  Trash2,
} from "lucide-react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { ConfirmDeleteModal } from "@/components/ConfirmDeleteModal";
import { DashboardPanel } from "@/components/DashboardPanel";
import { ExtractionReviewPanel } from "@/components/ExtractionReviewPanel";
import { FileDropzone } from "@/components/FileDropzone";
import { PresentationOverlay } from "@/components/PresentationOverlay";
import { ReportsExportsPanel } from "@/components/ReportsExportsPanel";
import { StatusBadge } from "@/components/StatusBadge";
import { ToastStack, type ToastItem } from "@/components/Toast";
import { WorkflowStepper } from "@/components/WorkflowStepper";
import {
  ApiError,
  api,
  buildDownloadHref,
  formatFileSize,
  formatUtcToLocal,
} from "@/lib/api";
import type {
  BatchFileResult,
  DashboardView,
  DatasetDetail,
  DatasetSummary,
  EmailDelivery,
  ExportRecord,
  GmailIntegrationStatus,
  Project,
  SourceFile,
  User,
} from "@/lib/types";

type ProjectTab = "overview" | "files" | "review" | "dashboard" | "reports";

function ProjectDetailSkeleton() {
  return (
    <div className="min-h-screen bg-[#F7F8FA] p-8">
      <div className="max-w-6xl mx-auto space-y-4">
        <div className="h-8 w-64 rounded-[8px] bg-[#E4E7EC]/70 animate-pulse" />
        <div className="h-24 rounded-[12px] bg-[#FFFFFF] border border-[#E4E7EC] animate-pulse" />
        <div className="h-44 rounded-[12px] bg-[#FFFFFF] border border-[#E4E7EC] animate-pulse" />
      </div>
    </div>
  );
}

export default function ProjectDetailPage() {
  return (
    <Suspense fallback={<ProjectDetailSkeleton />}>
      <ProjectDetailContent />
    </Suspense>
  );
}

function ProjectDetailContent() {
  const params = useParams<{ projectId: string }>();
  const router = useRouter();
  const projectId = params.projectId;

  const [user, setUser] = useState<User | null>(null);
  const [project, setProject] = useState<Project | null>(null);
  const [files, setFiles] = useState<SourceFile[]>([]);
  const [datasets, setDatasets] = useState<DatasetSummary[]>([]);
  const [selectedDataset, setSelectedDataset] = useState<DatasetDetail | null>(null);
  const [dashboard, setDashboard] = useState<DashboardView | null>(null);
  const [exportsList, setExportsList] = useState<ExportRecord[]>([]);
  const [gmailStatus, setGmailStatus] = useState<GmailIntegrationStatus | null>(null);
  const [deliveries, setDeliveries] = useState<EmailDelivery[]>([]);
  const [presentationOpen, setPresentationOpen] = useState(false);
  const [loadingDatasetDetail, setLoadingDatasetDetail] = useState(false);
  const [activeTab, setActiveTab] = useState<ProjectTab>("overview");

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [batchResults, setBatchResults] = useState<BatchFileResult[]>([]);
  const [deleteTarget, setDeleteTarget] = useState<
    { kind: "project" } | { kind: "file"; file: SourceFile } | null
  >(null);
  const [deletingTarget, setDeletingTarget] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const [reloadTick, setReloadTick] = useState(0);

  const pushToast = useCallback((tone: ToastItem["tone"], message: string) => {
    const id = `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
    setToasts((prev) => [...prev.slice(-3), { id, tone, message }]);
    window.setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 4500);
  }, []);

  const reportRequestError = useCallback(
    (err: unknown, context: string) => {
      if (err instanceof ApiError && err.status === 401) {
        router.replace("/login");
        return;
      }
      pushToast("error", `${context}: ${err instanceof Error ? err.message : "Request failed."}`);
    },
    [pushToast, router]
  );

  useEffect(() => {
    let active = true;
    Promise.all([
      api.me(),
      api.getProject(projectId),
      api.listProjectFiles(projectId),
      api.listProjectDatasets(projectId),
      api.getLatestDashboard(projectId),
      api.listExports(projectId),
      api.getGmailStatus(),
      api.listProjectEmails(projectId),
    ])
      .then(([me, proj, fileList, dsList, dash, expList, gStatus, emailList]) => {
        if (!active) return;
        setUser(me);
        setProject(proj);
        setFiles(fileList);
        setDatasets(dsList);
        setDashboard(dash);
        setExportsList(expList);
        setGmailStatus(gStatus);
        setDeliveries(emailList);
        setError(null);
        if (dsList.length > 0) {
          setLoadingDatasetDetail(true);
          void api
            .getDataset(dsList[0].id)
            .then((detail) => {
              if (active) setSelectedDataset(detail);
            })
            .catch((err: unknown) => {
              if (active) reportRequestError(err, "Unable to load extracted data");
            })
            .finally(() => {
              if (active) setLoadingDatasetDetail(false);
            });
        } else {
          setSelectedDataset(null);
        }
      })
      .catch((err) => {
        if (!active) return;
        if (err instanceof ApiError && err.status === 401) {
          router.replace("/login");
          return;
        }
        setError(err instanceof Error ? err.message : "Unable to load project.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [projectId, reportRequestError, router, reloadTick]);

  function retryLoadProject() {
    setLoading(true);
    setError(null);
    setReloadTick((t) => t + 1);
  }

  const hasPendingFiles = files.some((f) => f.status === "queued" || f.status === "processing");

  useEffect(() => {
    if (!hasPendingFiles) return;
    const timer = window.setInterval(() => {
      void Promise.all([api.listProjectFiles(projectId), api.listProjectDatasets(projectId)])
        .then(([updatedFiles, updatedDatasets]) => {
          setFiles(updatedFiles);
          setDatasets(updatedDatasets);
          if (updatedDatasets.length > 0 && !selectedDataset) {
            void api
              .getDataset(updatedDatasets[0].id)
              .then(setSelectedDataset)
              .catch((err: unknown) => {
                reportRequestError(err, "Unable to load extracted data");
              });
          }
        })
        .catch((err: unknown) => {
          window.clearInterval(timer);
          reportRequestError(err, "Unable to refresh extraction status");
        });
    }, 1500);
    return () => window.clearInterval(timer);
  }, [hasPendingFiles, projectId, reportRequestError, selectedDataset]);

  async function handleReprocessFile(fileId: string) {
    setUploadError(null);
    try {
      const updated = await api.reprocessFile(fileId);
      setFiles((prev) => prev.map((f) => (f.id === fileId ? updated : f)));
      pushToast("info", `Re-queued '${updated.original_filename}' for extraction.`);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to queue file reprocessing.";
      setUploadError(msg);
      pushToast("error", msg);
    }
  }

  async function handleConfirmDelete() {
    if (!deleteTarget || !project) return;
    setDeletingTarget(true);
    setDeleteError(null);
    try {
      if (deleteTarget.kind === "project") {
        await api.deleteProject(project.id);
        setDeleteTarget(null);
        router.push("/");
        return;
      }

      const removedFile = deleteTarget.file;
      await api.deleteFile(removedFile.id);
      const [updatedProject, updatedFiles, updatedDatasets, updatedDash] = await Promise.all([
        api.getProject(projectId),
        api.listProjectFiles(projectId),
        api.listProjectDatasets(projectId),
        api.getLatestDashboard(projectId),
      ]);
      setProject(updatedProject);
      setFiles(updatedFiles);
      setDatasets(updatedDatasets);
      setDashboard(updatedDash);

      if (updatedDatasets.length === 0) {
        setSelectedDataset(null);
      } else if (!selectedDataset || !updatedDatasets.some((d) => d.id === selectedDataset.id)) {
        setLoadingDatasetDetail(true);
        try {
          const detail = await api.getDataset(updatedDatasets[0].id);
          setSelectedDataset(detail);
        } finally {
          setLoadingDatasetDetail(false);
        }
      }

      setDeleteTarget(null);
      pushToast("success", `File "${removedFile.original_filename}" deleted.`);
    } catch (err) {
      const msg =
        err instanceof Error
          ? err.message
          : deleteTarget.kind === "project"
            ? "Unable to delete project."
            : "Unable to delete file.";
      setDeleteError(msg);
      pushToast("error", msg);
    } finally {
      setDeletingTarget(false);
    }
  }

  async function handleSignOut() {
    await api.logout().catch(() => undefined);
    router.replace("/login");
  }

  async function handleSelectDataset(datasetId: string) {
    setLoadingDatasetDetail(true);
    try {
      const detail = await api.getDataset(datasetId);
      setSelectedDataset(detail);
    } catch (err) {
      reportRequestError(err, "Unable to load selected dataset");
    } finally {
      setLoadingDatasetDetail(false);
    }
  }

  function handleDatasetUpdated(updated: DatasetDetail) {
    setSelectedDataset(updated);
    const openCount = updated.quality_issues.filter((q) => q.resolution === "open").length;
    setDatasets((prev) =>
      prev.map((d) =>
        d.id === updated.id
          ? {
              ...d,
              mappings_confirmed: updated.mappings_confirmed,
              open_warnings_count: openCount,
              mappings: updated.mappings,
              updated_at: updated.updated_at,
            }
          : d
      )
    );
    pushToast(
      "success",
      updated.mappings_confirmed ? "Schema mappings confirmed." : "Dataset changes saved."
    );
  }

  async function handleFilesSelected(selected: File[]) {
    setUploading(true);
    setUploadError(null);
    setBatchResults([]);
    try {
      const response = await api.uploadProjectFiles(projectId, selected);
      setBatchResults(response.results);
      const acceptedCount = response.results.filter((r) => r.accepted).length;
      const rejectedCount = response.results.length - acceptedCount;
      if (acceptedCount > 0) {
        pushToast(
          rejectedCount > 0 ? "warning" : "success",
          `${acceptedCount} file(s) accepted${rejectedCount > 0 ? `, ${rejectedCount} rejected` : ""}.`
        );
      } else {
        pushToast("error", "All files in batch were rejected. Review reasons below.");
      }

      const [updatedProject, updatedFiles, updatedDatasets] = await Promise.all([
        api.getProject(projectId),
        api.listProjectFiles(projectId),
        api.listProjectDatasets(projectId),
      ]);
      setProject(updatedProject);
      setFiles(updatedFiles);
      setDatasets(updatedDatasets);
      if (updatedDatasets.length > 0) {
        await handleSelectDataset(updatedDatasets[0].id);
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Upload failed.";
      setUploadError(msg);
      pushToast("error", msg);
    } finally {
      setUploading(false);
    }
  }

  if (loading) {
    return <ProjectDetailSkeleton />;
  }

  if (error || !user || !project) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#F7F8FA] p-4">
        <div className="max-w-md w-full surface-card p-6 space-y-4">
          <h1 className="text-lg font-semibold text-[#17202A]">Project unavailable</h1>
          <p className="text-sm text-[#C0392B]">{error ?? "Could not load this project."}</p>
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={retryLoadProject}
              className="rounded-[8px] bg-[#315EFB] hover:bg-[#244DE0] px-4 py-2 text-sm font-medium text-white"
            >
              Retry
            </button>
            <Link
              href="/"
              className="rounded-[8px] border border-[#E4E7EC] px-4 py-2 text-sm font-medium text-[#17202A]"
            >
              Back to Workspace
            </Link>
          </div>
        </div>
      </div>
    );
  }

  const mappingsConfirmed =
    datasets.length > 0 && datasets.every((ds) => ds.mappings_confirmed);
  const openWarningsTotal = datasets.reduce((sum, d) => sum + d.open_warnings_count, 0);

  return (
    <AppShell user={user} onSignOut={() => void handleSignOut()}>
      <div className="max-w-6xl mx-auto space-y-6">
        <header className="space-y-4 border-b border-[#E4E7EC] pb-4">
          <div className="flex items-center gap-1.5 text-xs text-[#667085]">
            <Link href="/" className="hover:text-[#17202A]">
              Workspace
            </Link>
            <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
            <span className="text-[#17202A] font-medium truncate">{project.name}</span>
          </div>

          <div className="flex flex-col sm:flex-row sm:items-end sm:justify-between gap-3">
            <div>
              <h1 className="text-2xl font-semibold text-[#17202A] tracking-tight">
                {project.name}
              </h1>
              {project.description && (
                <p className="text-sm text-[#667085] mt-1">{project.description}</p>
              )}
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <p className="text-xs text-[#667085] tabular-nums">
                Last updated {formatUtcToLocal(project.updated_at)}
              </p>
              <button
                type="button"
                onClick={() => {
                  setDeleteError(null);
                  setDeleteTarget({ kind: "project" });
                }}
                className="inline-flex items-center gap-1.5 rounded-[8px] border border-[#F5B7B1] bg-white hover:bg-[#FDEDEC] px-3 py-1.5 text-xs font-medium text-[#C0392B] transition-colors"
              >
                <Trash2 className="h-3.5 w-3.5" />
                <span>Delete project</span>
              </button>
            </div>
          </div>

          <WorkflowStepper
            hasFiles={files.length > 0}
            hasDatasets={datasets.length > 0}
            mappingsConfirmed={mappingsConfirmed}
            hasDashboard={dashboard !== null}
            hasExports={exportsList.length > 0}
            activeTab={activeTab}
            onNavigate={setActiveTab}
          />

          <div
            role="tablist"
            aria-label="Project sections"
            className="flex flex-wrap items-center gap-2 pt-1"
          >
            {(
              [
                { id: "overview", label: "Overview" },
                { id: "files", label: `Files & Data (${files.length})` },
                { id: "review", label: `Extraction Review (${datasets.length})` },
                { id: "dashboard", label: "Dashboard" },
                { id: "reports", label: `Reports & Exports (${exportsList.length})` },
              ] as const
            ).map((tab) => (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={activeTab === tab.id}
                onClick={() => setActiveTab(tab.id)}
                className={`px-3.5 py-1.5 rounded-[8px] text-sm font-medium tabular-nums transition-colors ${
                  activeTab === tab.id
                    ? "bg-[#315EFB] text-white"
                    : "text-[#667085] hover:text-[#17202A] bg-[#FFFFFF] border border-[#E4E7EC]"
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>
        </header>

        {activeTab === "overview" && (
          <section className="space-y-5">
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
              <div className="surface-card p-4">
                <p className="text-xs font-medium text-[#667085]">Uploaded files</p>
                <p className="text-2xl font-semibold text-[#17202A] tabular-nums mt-1">
                  {files.length}
                </p>
              </div>
              <div className="surface-card p-4">
                <p className="text-xs font-medium text-[#667085]">Extracted tables</p>
                <p className="text-2xl font-semibold text-[#16845B] tabular-nums mt-1">
                  {datasets.length}
                </p>
              </div>
              <div className="surface-card p-4">
                <p className="text-xs font-medium text-[#667085]">Open quality warnings</p>
                <p
                  className={`text-2xl font-semibold tabular-nums mt-1 ${
                    openWarningsTotal > 0 ? "text-[#B7791F]" : "text-[#16845B]"
                  }`}
                >
                  {openWarningsTotal}
                </p>
              </div>
              <div className="surface-card p-4">
                <p className="text-xs font-medium text-[#667085]">Reporting context</p>
                <p className="text-base font-medium text-[#17202A] mt-2">
                  {project.reporting_context ?? "Auto-detect"}
                </p>
              </div>
            </div>

            {datasets.length > 0 && (
              <div className="surface-card p-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
                <div className="space-y-0.5">
                  <p className="text-sm font-semibold text-[#17202A]">
                    {mappingsConfirmed
                      ? dashboard
                        ? "Dashboard ready to inspect, present, or export"
                        : "Mappings confirmed — ready to generate dashboard"
                      : "Extracted tables are ready for schema & quality review"}
                  </p>
                  <p className="text-xs text-[#667085]">
                    {mappingsConfirmed
                      ? "Open the Dashboard tab to explore KPIs and charts, or export a clean workbook."
                      : "Verify inferred column types and resolve or dismiss any flagged warnings."}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() =>
                    setActiveTab(mappingsConfirmed ? "dashboard" : "review")
                  }
                  className="inline-flex items-center gap-1.5 rounded-[8px] bg-[#315EFB] hover:bg-[#244DE0] px-4 py-2 text-xs font-medium text-white shrink-0"
                >
                  <span>
                    {mappingsConfirmed ? "Open Dashboard" : "Review extracted data"}
                  </span>
                  <ArrowRight className="h-3.5 w-3.5" />
                </button>
              </div>
            )}

            <FileDropzone uploading={uploading} onFilesSelected={handleFilesSelected} />
          </section>
        )}

        {activeTab === "files" && (
          <section className="space-y-4">
            <FileDropzone uploading={uploading} onFilesSelected={handleFilesSelected} />
          </section>
        )}

        {(activeTab === "overview" || activeTab === "files") && uploadError && (
          <p
            role="alert"
            className="rounded-[8px] border border-[#C0392B]/30 bg-[#C0392B]/10 px-4 py-3 text-sm text-[#C0392B]"
          >
            {uploadError}
          </p>
        )}

        {(activeTab === "overview" || activeTab === "files") && batchResults.length > 0 && (
          <section
            aria-label="Latest upload batch results"
            className="surface-card p-4 space-y-2"
          >
            <h2 className="text-sm font-semibold text-[#17202A]">Latest upload batch</h2>
            <ul className="divide-y divide-[#E4E7EC]">
              {batchResults.map((item, idx) => (
                <li
                  key={`${item.original_filename}-${idx}`}
                  className="py-2 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 text-sm"
                >
                  <span className="font-medium text-[#17202A]">{item.original_filename}</span>
                  {item.accepted ? (
                    <span className="text-xs font-medium text-[#16845B]">
                      ✓ Validated and stored privately
                    </span>
                  ) : (
                    <span className="text-xs font-medium text-[#C0392B]">
                      ✕ {item.error ?? "Rejected"}
                    </span>
                  )}
                </li>
              ))}
            </ul>
          </section>
        )}

        {activeTab === "files" && (
          <section className="surface-card overflow-hidden">
            <div className="px-5 py-4 border-b border-[#E4E7EC] flex items-center justify-between">
              <div className="flex items-center gap-2">
                <FileSpreadsheet className="h-4 w-4 text-[#315EFB]" />
                <h2 className="text-base font-semibold text-[#17202A]">Uploaded source files</h2>
              </div>
              <span className="text-xs text-[#667085]">Originals preserved immutably</span>
            </div>

            {files.length === 0 ? (
              <div className="p-8 text-center text-sm text-[#667085]">
                No files uploaded to this project yet. Use the upload area above to add
                spreadsheets, PDFs, or table images.
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm border-collapse">
                  <thead>
                    <tr className="border-b border-[#E4E7EC] bg-[#F7F8FA] text-xs font-medium text-[#667085]">
                      <th className="py-3 px-4">Filename</th>
                      <th className="py-3 px-4">Format</th>
                      <th className="py-3 px-4">Size</th>
                      <th className="py-3 px-4">Status</th>
                      <th className="py-3 px-4">Uploaded</th>
                      <th className="py-3 px-4 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E4E7EC]">
                    {files.map((file) => {
                      const href = buildDownloadHref(file.download_url);
                      return (
                        <tr key={file.id} className="hover:bg-[#F7F8FA]/60">
                          <td className="py-3 px-4 font-medium text-[#17202A]">
                            {file.original_filename}
                          </td>
                          <td className="py-3 px-4 text-[#667085] uppercase text-xs font-medium">
                            {file.extension}
                          </td>
                          <td className="py-3 px-4 text-[#667085] tabular-nums">
                            {formatFileSize(file.size_bytes)}
                          </td>
                          <td className="py-3 px-4">
                            <div className="space-y-1">
                              <StatusBadge status={file.status} />
                              {file.error_message && (
                                <p className="text-[11px] text-[#C0392B] max-w-xs">
                                  {file.error_message}
                                </p>
                              )}
                            </div>
                          </td>
                          <td className="py-3 px-4 text-[#667085] tabular-nums text-xs">
                            {formatUtcToLocal(file.created_at)}
                          </td>
                          <td className="py-3 px-4 text-right whitespace-nowrap">
                            <div className="inline-flex items-center gap-3">
                              <button
                                type="button"
                                onClick={() => void handleReprocessFile(file.id)}
                                disabled={
                                  file.status === "queued" || file.status === "processing"
                                }
                                className="inline-flex items-center gap-1 text-xs font-medium text-[#667085] hover:text-[#17202A] disabled:opacity-40"
                              >
                                <RefreshCw className="h-3 w-3" />
                                <span>Reprocess</span>
                              </button>
                              {href ? (
                                <a
                                  href={href}
                                  className="inline-flex items-center gap-1 text-xs font-medium text-[#315EFB] hover:underline"
                                >
                                  <Download className="h-3 w-3" />
                                  <span>Download</span>
                                </a>
                              ) : (
                                <span className="text-xs text-[#667085]">—</span>
                              )}
                              <button
                                type="button"
                                onClick={() => {
                                  setDeleteError(null);
                                  setDeleteTarget({ kind: "file", file });
                                }}
                                aria-label={`Delete file ${file.original_filename}`}
                                className="inline-flex items-center gap-1 text-xs font-medium text-[#C0392B] hover:underline"
                              >
                                <Trash2 className="h-3 w-3" />
                                <span>Delete</span>
                              </button>
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        )}

        {activeTab === "review" && (
          <ExtractionReviewPanel
            datasets={datasets}
            selectedDataset={selectedDataset}
            loadingDetail={loadingDatasetDetail}
            onSelectDataset={(id) => void handleSelectDataset(id)}
            onDatasetUpdated={handleDatasetUpdated}
          />
        )}

        {activeTab === "dashboard" && (
          <DashboardPanel
            projectId={projectId}
            datasets={datasets}
            dashboard={dashboard}
            onDashboardChanged={(dash) => {
              setDashboard(dash);
              pushToast("success", "Dashboard updated.");
            }}
            onDashboardFiltered={(dash) => {
              setDashboard(dash);
            }}
            onOpenPresentation={() => setPresentationOpen(true)}
          />
        )}

        {activeTab === "reports" && (
          <ReportsExportsPanel
            projectId={projectId}
            projectName={project.name}
            datasets={datasets}
            selectedDataset={selectedDataset}
            dashboard={dashboard}
            exportsList={exportsList}
            gmailStatus={gmailStatus}
            deliveries={deliveries}
            onExportCreated={(rec) => {
              setExportsList((prev) => [rec, ...prev]);
              pushToast("success", `Generated '${rec.filename}'.`);
            }}
            onGmailStatusChanged={setGmailStatus}
            onDeliveryChanged={(deliv) => {
              setDeliveries((prev) => {
                const exists = prev.some((d) => d.id === deliv.id);
                return exists
                  ? prev.map((d) => (d.id === deliv.id ? deliv : d))
                  : [deliv, ...prev];
              });
              if (deliv.status === "sent") {
                pushToast("success", `Email sent to ${deliv.recipients.join(", ")}.`);
              } else if (deliv.status === "failed") {
                pushToast("error", deliv.error_message ?? "Email send failed.");
              }
            }}
          />
        )}
      </div>

      {dashboard && (
        <PresentationOverlay
          open={presentationOpen}
          projectName={project.name}
          dashboard={dashboard}
          onClose={() => setPresentationOpen(false)}
        />
      )}

      <ConfirmDeleteModal
        open={deleteTarget !== null}
        title={
          deleteTarget?.kind === "project"
            ? `Delete project "${project.name}"?`
            : deleteTarget?.kind === "file"
              ? `Delete file "${deleteTarget.file.original_filename}"?`
              : "Confirm deletion"
        }
        description={
          deleteTarget?.kind === "project"
            ? "This permanently removes the project along with all uploaded files, normalized datasets, dashboards, and exports. This action cannot be undone."
            : "This permanently removes the uploaded source file and any extracted datasets derived solely from it, and updates or removes dashboards that depended on it."
        }
        confirmLabel={deleteTarget?.kind === "project" ? "Delete project" : "Delete file"}
        deleting={deletingTarget}
        error={deleteError}
        onCancel={() => {
          if (!deletingTarget) {
            setDeleteTarget(null);
            setDeleteError(null);
          }
        }}
        onConfirm={() => void handleConfirmDelete()}
      />

      <ToastStack
        toasts={toasts}
        onDismiss={(id) => setToasts((prev) => prev.filter((t) => t.id !== id))}
      />
    </AppShell>
  );
}
