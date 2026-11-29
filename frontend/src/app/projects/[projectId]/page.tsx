"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { DashboardPanel } from "@/components/DashboardPanel";
import { ExtractionReviewPanel } from "@/components/ExtractionReviewPanel";
import { FileDropzone } from "@/components/FileDropzone";
import { PresentationOverlay } from "@/components/PresentationOverlay";
import { ReportsExportsPanel } from "@/components/ReportsExportsPanel";
import { StatusBadge } from "@/components/StatusBadge";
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

function ProjectDetailSkeleton() {
  return (
    <div className="min-h-screen bg-[#F7F8FA] p-8">
      <div className="max-w-5xl mx-auto space-y-4">
        <div className="h-8 w-64 rounded-[8px] bg-[#E4E7EC]/70 animate-pulse" />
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
  const [activeTab, setActiveTab] = useState<
    "overview" | "files" | "review" | "dashboard" | "reports"
  >("overview");

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [batchResults, setBatchResults] = useState<BatchFileResult[]>([]);

  const [reloadTick, setReloadTick] = useState(0);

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
  }, [projectId, router, reloadTick]);

  function retryLoadProject() {
    setLoading(true);
    setError(null);
    setReloadTick((t) => t + 1);
  }

  const hasPendingFiles = files.some((f) => f.status === "queued" || f.status === "processing");

  useEffect(() => {
    if (!hasPendingFiles) return;
    const timer = window.setInterval(() => {
      void Promise.all([api.listProjectFiles(projectId), api.listProjectDatasets(projectId)]).then(
        ([updatedFiles, updatedDatasets]) => {
          setFiles(updatedFiles);
          setDatasets(updatedDatasets);
          if (updatedDatasets.length > 0 && !selectedDataset) {
            void api.getDataset(updatedDatasets[0].id).then(setSelectedDataset);
          }
        }
      );
    }, 1500);
    return () => window.clearInterval(timer);
  }, [hasPendingFiles, projectId, selectedDataset]);

  async function handleReprocessFile(fileId: string) {
    setUploadError(null);
    try {
      const updated = await api.reprocessFile(fileId);
      setFiles((prev) => prev.map((f) => (f.id === fileId ? updated : f)));
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : "Failed to queue file reprocessing.");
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
              updated_at: updated.updated_at,
            }
          : d
      )
    );
  }

  async function handleFilesSelected(selected: File[]) {
    setUploading(true);
    setUploadError(null);
    setBatchResults([]);
    try {
      const response = await api.uploadProjectFiles(projectId, selected);
      setBatchResults(response.results);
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
      setUploadError(err instanceof Error ? err.message : "Upload failed.");
    } finally {
      setUploading(false);
    }
  }

  if (loading) {
    return (
      <div className="min-h-screen bg-[#F7F8FA] p-8">
        <div className="max-w-5xl mx-auto space-y-4">
          <div className="h-8 w-64 rounded-[8px] bg-[#E4E7EC]/70 animate-pulse" />
          <div className="h-44 rounded-[12px] bg-[#FFFFFF] border border-[#E4E7EC] animate-pulse" />
        </div>
      </div>
    );
  }

  if (error || !user || !project) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#F7F8FA] p-4">
        <div className="max-w-md w-full rounded-[12px] bg-[#FFFFFF] border border-[#E4E7EC] p-6 space-y-4">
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

  return (
    <AppShell user={user} onSignOut={() => void handleSignOut()}>
      <div className="max-w-5xl mx-auto space-y-6">
        <header className="space-y-3 border-b border-[#E4E7EC] pb-4">
          <div className="text-xs text-[#667085]">
            <Link href="/" className="hover:text-[#17202A]">
              Workspace
            </Link>{" "}
            / <span className="text-[#17202A] font-medium">{project.name}</span>
          </div>

          <div className="flex flex-col sm:flex-row sm:items-end sm:justify-between gap-2">
            <div>
              <h1 className="text-2xl font-semibold text-[#17202A]">{project.name}</h1>
              {project.description && (
                <p className="text-sm text-[#667085] mt-1">{project.description}</p>
              )}
            </div>
            <p className="text-xs text-[#667085] tabular-nums">
              Last updated {formatUtcToLocal(project.updated_at)}
            </p>
          </div>

          <div role="tablist" aria-label="Project sections" className="flex items-center gap-2 pt-2">
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === "overview"}
              onClick={() => setActiveTab("overview")}
              className={`px-3 py-1.5 rounded-[8px] text-sm font-medium ${
                activeTab === "overview"
                  ? "bg-[#315EFB] text-white"
                  : "text-[#667085] hover:text-[#17202A] bg-[#FFFFFF] border border-[#E4E7EC]"
              }`}
            >
              Overview
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === "files"}
              onClick={() => setActiveTab("files")}
              className={`px-3 py-1.5 rounded-[8px] text-sm font-medium tabular-nums ${
                activeTab === "files"
                  ? "bg-[#315EFB] text-white"
                  : "text-[#667085] hover:text-[#17202A] bg-[#FFFFFF] border border-[#E4E7EC]"
              }`}
            >
              Files & Data ({files.length})
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === "review"}
              onClick={() => setActiveTab("review")}
              className={`px-3 py-1.5 rounded-[8px] text-sm font-medium tabular-nums ${
                activeTab === "review"
                  ? "bg-[#315EFB] text-white"
                  : "text-[#667085] hover:text-[#17202A] bg-[#FFFFFF] border border-[#E4E7EC]"
              }`}
            >
              Extraction Review ({datasets.length})
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === "dashboard"}
              onClick={() => setActiveTab("dashboard")}
              className={`px-3 py-1.5 rounded-[8px] text-sm font-medium ${
                activeTab === "dashboard"
                  ? "bg-[#315EFB] text-white"
                  : "text-[#667085] hover:text-[#17202A] bg-[#FFFFFF] border border-[#E4E7EC]"
              }`}
            >
              Dashboard
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === "reports"}
              onClick={() => setActiveTab("reports")}
              className={`px-3 py-1.5 rounded-[8px] text-sm font-medium tabular-nums ${
                activeTab === "reports"
                  ? "bg-[#315EFB] text-white"
                  : "text-[#667085] hover:text-[#17202A] bg-[#FFFFFF] border border-[#E4E7EC]"
              }`}
            >
              Reports &amp; Exports ({exportsList.length})
            </button>
          </div>
        </header>

        {activeTab === "overview" && (
          <section className="space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <div className="rounded-[12px] bg-[#FFFFFF] border border-[#E4E7EC] p-4">
                <p className="text-xs font-medium text-[#667085]">Uploaded files</p>
                <p className="text-2xl font-semibold text-[#17202A] tabular-nums mt-1">
                  {files.length}
                </p>
              </div>
              <div className="rounded-[12px] bg-[#FFFFFF] border border-[#E4E7EC] p-4">
                <p className="text-xs font-medium text-[#667085]">Extracted tables</p>
                <p className="text-2xl font-semibold text-[#16845B] tabular-nums mt-1">
                  {datasets.length}
                </p>
              </div>
              <div className="rounded-[12px] bg-[#FFFFFF] border border-[#E4E7EC] p-4">
                <p className="text-xs font-medium text-[#667085]">Reporting context</p>
                <p className="text-base font-medium text-[#17202A] mt-2">
                  {project.reporting_context ?? "Auto-detect"}
                </p>
              </div>
            </div>

            <FileDropzone uploading={uploading} onFilesSelected={handleFilesSelected} />
          </section>
        )}

        {activeTab === "files" && (
          <section className="space-y-4">
            <FileDropzone uploading={uploading} onFilesSelected={handleFilesSelected} />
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
            onDashboardChanged={setDashboard}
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
            onExportCreated={(rec) => setExportsList((prev) => [rec, ...prev])}
            onGmailStatusChanged={setGmailStatus}
            onDeliveryChanged={(deliv) =>
              setDeliveries((prev) => {
                const exists = prev.some((d) => d.id === deliv.id);
                return exists
                  ? prev.map((d) => (d.id === deliv.id ? deliv : d))
                  : [deliv, ...prev];
              })
            }
          />
        )}

        {uploadError && (
          <p
            role="alert"
            className="rounded-[8px] border border-[#C0392B]/30 bg-[#C0392B]/10 px-4 py-3 text-sm text-[#C0392B]"
          >
            {uploadError}
          </p>
        )}

        {batchResults.length > 0 && (
          <section
            aria-label="Latest upload batch results"
            className="rounded-[12px] bg-[#FFFFFF] border border-[#E4E7EC] p-4 space-y-2"
          >
            <h2 className="text-sm font-semibold text-[#17202A]">Upload batch results</h2>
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

        <section className="rounded-[12px] bg-[#FFFFFF] border border-[#E4E7EC] overflow-hidden">
          <div className="px-5 py-4 border-b border-[#E4E7EC] flex items-center justify-between">
            <h2 className="text-base font-semibold text-[#17202A]">Uploaded source files</h2>
            <span className="text-xs text-[#667085]">Originals preserved immutably</span>
          </div>

          {files.length === 0 ? (
            <div className="p-8 text-center text-sm text-[#667085]">
              No files uploaded to this project yet. Use the upload area above to add spreadsheets,
              PDFs, or table images.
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
                    <th className="py-3 px-4 text-right">Original</th>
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
                        <td className="py-3 px-4 text-[#667085] uppercase">{file.extension}</td>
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
                        <td className="py-3 px-4 text-[#667085] tabular-nums">
                          {formatUtcToLocal(file.created_at)}
                        </td>
                        <td className="py-3 px-4 text-right space-x-3 whitespace-nowrap">
                          <button
                            type="button"
                            onClick={() => void handleReprocessFile(file.id)}
                            disabled={file.status === "queued" || file.status === "processing"}
                            className="text-xs font-medium text-[#667085] hover:text-[#17202A] disabled:opacity-40"
                          >
                            Reprocess
                          </button>
                          {href ? (
                            <a
                              href={href}
                              className="text-xs font-medium text-[#315EFB] hover:underline"
                            >
                              Download
                            </a>
                          ) : (
                            <span className="text-xs text-[#667085]">—</span>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </div>
      {dashboard && (
        <PresentationOverlay
          open={presentationOpen}
          projectName={project.name}
          dashboard={dashboard}
          onClose={() => setPresentationOpen(false)}
        />
      )}
    </AppShell>
  );
}
