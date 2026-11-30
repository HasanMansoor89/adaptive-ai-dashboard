"use client";

import { ArrowRight, FileSpreadsheet, FolderOpen, Plus, Search, Trash2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { ConfirmDeleteModal } from "@/components/ConfirmDeleteModal";
import { CreateProjectModal } from "@/components/CreateProjectModal";
import { ToastStack, type ToastItem } from "@/components/Toast";
import { ApiError, api, formatUtcToLocal } from "@/lib/api";
import type { Project, ReportingContext, User } from "@/lib/types";

const CONTEXT_LABELS: Record<ReportingContext, string> = {
  project_management: "Project Management",
  sales: "Sales",
  operations: "Operations",
  general: "General",
};

const GMAIL_CALLBACK_ERRORS: Record<string, string> = {
  access_denied: "Gmail access was not granted.",
  missing_parameters: "The Gmail connection response was incomplete. Please try again.",
  invalid_state: "The Gmail connection expired. Please start the connection again.",
  authorization_failed: "Google could not authorize the Gmail connection. Please try again.",
  provider_unavailable: "Google sign-in is temporarily unavailable. Please try again later.",
  oauth_not_configured: "Gmail integration is not configured. Contact your administrator.",
  callback_failed: "Gmail could not be connected. Please try again.",
};

export default function WorkspacePage() {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [projects, setProjects] = useState<Project[]>([]);
  const [searchQuery, setSearchQuery] = useState("");
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  const [modalOpen, setModalOpen] = useState(false);
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<Project | null>(null);
  const [deletingProject, setDeletingProject] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const [reloadTick, setReloadTick] = useState(0);

  const pushToast = useCallback((tone: ToastItem["tone"], message: string) => {
    const id = `${Date.now()}-${Math.random().toString(16).slice(2)}`;
    setToasts((prev) => [...prev.slice(-3), { id, tone, message }]);
    window.setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 4500);
  }, []);

  useEffect(() => {
    const url = new URL(window.location.href);
    const connected = url.searchParams.get("gmail_connected");
    const error = url.searchParams.get("gmail_error");
    if (connected !== "1" && error === null) return;

    const tone = connected === "1" ? "success" : "error";
    const message =
      connected === "1"
        ? "Gmail connected successfully."
        : (GMAIL_CALLBACK_ERRORS[error ?? ""] ??
          "Gmail could not be connected. Please try again.");
    const toastTimer = window.setTimeout(() => pushToast(tone, message), 0);

    url.searchParams.delete("gmail_connected");
    url.searchParams.delete("gmail_error");
    window.history.replaceState(
      window.history.state,
      "",
      `${url.pathname}${url.search}${url.hash}`
    );
    return () => window.clearTimeout(toastTimer);
  }, [pushToast]);

  useEffect(() => {
    let active = true;
    Promise.all([api.me(), api.listProjects()])
      .then(([me, list]) => {
        if (!active) return;
        setUser(me);
        setProjects(list);
        setLoadError(null);
      })
      .catch((err) => {
        if (!active) return;
        if (err instanceof ApiError && err.status === 401) {
          router.replace("/login");
          return;
        }
        setLoadError(err instanceof Error ? err.message : "Failed to load workspace.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [router, reloadTick]);

  function retryLoadWorkspace() {
    setLoading(true);
    setLoadError(null);
    setReloadTick((t) => t + 1);
  }

  async function handleSignOut() {
    await api.logout().catch(() => undefined);
    router.replace("/login");
  }

  async function handleCreateProject(data: {
    name: string;
    description?: string;
    reporting_context?: ReportingContext;
  }) {
    setCreating(true);
    setCreateError(null);
    try {
      const created = await api.createProject(data);
      setModalOpen(false);
      router.push(`/projects/${created.id}`);
    } catch (err) {
      setCreateError(err instanceof Error ? err.message : "Unable to create project.");
    } finally {
      setCreating(false);
    }
  }

  async function handleConfirmDeleteProject() {
    if (!deleteTarget) return;
    setDeletingProject(true);
    setDeleteError(null);
    const removed = deleteTarget;
    try {
      await api.deleteProject(removed.id);
      setProjects((prev) => prev.filter((p) => p.id !== removed.id));
      setDeleteTarget(null);
      pushToast("success", `Project "${removed.name}" deleted.`);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Unable to delete project.";
      setDeleteError(msg);
      pushToast("error", msg);
    } finally {
      setDeletingProject(false);
    }
  }

  const filteredProjects = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return projects;
    return projects.filter(
      (p) =>
        p.name.toLowerCase().includes(q) ||
        (p.description ?? "").toLowerCase().includes(q) ||
        (p.reporting_context ?? "").toLowerCase().includes(q)
    );
  }, [projects, searchQuery]);

  if (loading) {
    return (
      <div className="min-h-screen bg-[#F7F8FA] p-8">
        <div className="max-w-5xl mx-auto space-y-4">
          <div className="h-8 w-56 rounded-[8px] bg-[#E4E7EC]/70 animate-pulse" />
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="h-36 rounded-[12px] bg-[#FFFFFF] border border-[#E4E7EC] animate-pulse" />
            <div className="h-36 rounded-[12px] bg-[#FFFFFF] border border-[#E4E7EC] animate-pulse" />
          </div>
        </div>
      </div>
    );
  }

  if (loadError || !user) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#F7F8FA] p-4">
        <div className="max-w-md w-full surface-card p-6 space-y-4">
          <h1 className="text-lg font-semibold text-[#17202A]">Unable to load workspace</h1>
          <p className="text-sm text-[#C0392B]">{loadError ?? "Session unavailable."}</p>
          <button
            type="button"
            onClick={retryLoadWorkspace}
            className="rounded-[8px] bg-[#667085] hover:bg-[#475467] px-4 py-2 text-sm font-medium text-white"
          >
            Retry
          </button>
        </div>
      </div>
    );
  }

  return (
    <AppShell user={user} onSignOut={() => void handleSignOut()}>
      <div className="max-w-5xl mx-auto space-y-6">
        <header className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
          <div>
            <h1 className="text-2xl font-semibold text-[#17202A] tracking-tight">Workspace</h1>
            <p className="text-sm text-[#667085]">
              Upload operational files, verify extracted tables, and generate dashboards and
              reports.
            </p>
          </div>
          <button
            type="button"
            onClick={() => {
              setCreateError(null);
              setModalOpen(true);
            }}
            className="inline-flex items-center justify-center gap-1.5 rounded-[8px] bg-[#667085] hover:bg-[#475467] px-4 py-2 text-sm font-medium text-white shrink-0 transition-colors"
          >
            <Plus className="h-4 w-4" />
            <span>New project</span>
          </button>
        </header>

        {projects.length > 0 && (
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
            <div className="relative flex-1 max-w-sm">
              <Search
                aria-hidden="true"
                className="h-4 w-4 text-[#667085] absolute left-3 top-1/2 -translate-y-1/2"
              />
              <input
                type="search"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search projects..."
                aria-label="Search projects"
                className="w-full rounded-[8px] border border-[#E4E7EC] bg-[#FFFFFF] pl-9 pr-3 py-2 text-sm text-[#17202A]"
              />
            </div>
            <p className="text-xs text-[#667085] tabular-nums">
              {filteredProjects.length} of {projects.length} project(s)
            </p>
          </div>
        )}

        {projects.length === 0 ? (
          <section className="surface-card p-8 md:p-12 text-center space-y-3">
            <div className="mx-auto h-11 w-11 rounded-full bg-[#667085]/10 text-[#667085] flex items-center justify-center">
              <FolderOpen className="h-5 w-5" />
            </div>
            <h2 className="text-lg font-semibold text-[#17202A]">No projects yet</h2>
            <p className="text-sm text-[#667085] max-w-md mx-auto">
              Create your first project to upload spreadsheets, PDFs, or table images and turn them
              into a reviewable dashboard and report.
            </p>
            <div className="pt-2">
              <button
                type="button"
                onClick={() => {
                  setCreateError(null);
                  setModalOpen(true);
                }}
                className="inline-flex items-center gap-1.5 rounded-[8px] bg-[#667085] hover:bg-[#475467] px-4 py-2 text-sm font-medium text-white"
              >
                <Plus className="h-4 w-4" />
                <span>Create your first project</span>
              </button>
            </div>
          </section>
        ) : filteredProjects.length === 0 ? (
          <section className="surface-card p-8 text-center text-sm text-[#667085]">
            No projects match &ldquo;{searchQuery}&rdquo;.
          </section>
        ) : (
          <section aria-label="Projects" className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {filteredProjects.map((project) => (
              <div
                key={project.id}
                className="group surface-card hover:border-[#667085] p-5 flex flex-col justify-between gap-4 transition-all"
              >
                <Link
                  href={`/projects/${project.id}`}
                  className="block space-y-2 focus:outline-none focus-visible:ring-2 focus-visible:ring-[#667085] rounded-[6px]"
                >
                  <div className="flex items-start justify-between gap-3">
                    <div className="flex items-center gap-2 min-w-0">
                      <span className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-[8px] bg-[#F7F8FA] border border-[#E4E7EC] text-[#667085]">
                        <FileSpreadsheet className="h-4 w-4" />
                      </span>
                      <h2 className="text-base font-semibold text-[#17202A] truncate group-hover:text-[#667085] transition-colors">
                        {project.name}
                      </h2>
                    </div>
                    {project.reporting_context && (
                      <span className="shrink-0 rounded-full border border-[#E4E7EC] bg-[#F7F8FA] px-2.5 py-0.5 text-[11px] font-medium text-[#667085]">
                        {CONTEXT_LABELS[project.reporting_context]}
                      </span>
                    )}
                  </div>

                  {project.description && (
                    <p className="text-sm text-[#667085] line-clamp-2">{project.description}</p>
                  )}
                </Link>

                <div className="pt-3 border-t border-[#E4E7EC] flex items-center justify-between gap-2 text-xs text-[#667085]">
                  <span className="tabular-nums font-medium text-[#17202A]">
                    {project.file_count} {project.file_count === 1 ? "file" : "files"}
                  </span>
                  <div className="inline-flex items-center gap-3">
                    <Link
                      href={`/projects/${project.id}`}
                      className="inline-flex items-center gap-1 tabular-nums hover:text-[#667085] transition-colors"
                    >
                      <span>Updated {formatUtcToLocal(project.updated_at)}</span>
                      <ArrowRight className="h-3.5 w-3.5 text-[#667085] group-hover:text-[#667085] transition-colors" />
                    </Link>
                    <button
                      type="button"
                      onClick={() => {
                        setDeleteError(null);
                        setDeleteTarget(project);
                      }}
                      aria-label={`Delete project ${project.name}`}
                      className="inline-flex items-center gap-1 rounded-[6px] border border-[#E4E7EC] px-2 py-1 text-xs font-medium text-[#667085] hover:text-[#C0392B] hover:border-[#F5B7B1] hover:bg-[#FDEDEC] transition-colors"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                      <span>Delete</span>
                    </button>
                  </div>
                </div>
              </div>
            ))}
          </section>
        )}
      </div>

      <CreateProjectModal
        open={modalOpen}
        submitting={creating}
        serverError={createError}
        onClose={() => setModalOpen(false)}
        onSubmit={handleCreateProject}
      />

      <ConfirmDeleteModal
        open={deleteTarget !== null}
        title={deleteTarget ? `Delete project "${deleteTarget.name}"?` : "Delete project?"}
        description="This permanently removes the project along with its uploaded files, normalized datasets, dashboards, exports, and audit-linked deliverables. This action cannot be undone."
        confirmLabel="Delete project"
        deleting={deletingProject}
        error={deleteError}
        onCancel={() => {
          if (!deletingProject) {
            setDeleteTarget(null);
            setDeleteError(null);
          }
        }}
        onConfirm={() => void handleConfirmDeleteProject()}
      />

      <ToastStack
        toasts={toasts}
        onDismiss={(id) => setToasts((prev) => prev.filter((t) => t.id !== id))}
      />
    </AppShell>
  );
}
