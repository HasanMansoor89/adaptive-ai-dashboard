"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { CreateProjectModal } from "@/components/CreateProjectModal";
import { ApiError, api, formatUtcToLocal } from "@/lib/api";
import type { Project, ReportingContext, User } from "@/lib/types";

const CONTEXT_LABELS: Record<ReportingContext, string> = {
  project_management: "Project Management",
  sales: "Sales",
  operations: "Operations",
  general: "General",
};

export default function WorkspacePage() {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [projects, setProjects] = useState<Project[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  const [modalOpen, setModalOpen] = useState(false);
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);

  const [reloadTick, setReloadTick] = useState(0);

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
        <div className="max-w-md w-full rounded-[12px] bg-[#FFFFFF] border border-[#E4E7EC] p-6 space-y-4">
          <h1 className="text-lg font-semibold text-[#17202A]">Unable to load workspace</h1>
          <p className="text-sm text-[#C0392B]">{loadError ?? "Session unavailable."}</p>
          <button
            type="button"
            onClick={retryLoadWorkspace}
            className="rounded-[8px] bg-[#315EFB] hover:bg-[#244DE0] px-4 py-2 text-sm font-medium text-white"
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
            <h1 className="text-2xl font-semibold text-[#17202A]">Workspace</h1>
            <p className="text-sm text-[#667085]">
              Create a project to upload operational spreadsheets and review extracted data.
            </p>
          </div>
          <button
            type="button"
            onClick={() => {
              setCreateError(null);
              setModalOpen(true);
            }}
            className="inline-flex items-center justify-center rounded-[8px] bg-[#315EFB] hover:bg-[#244DE0] px-4 py-2 text-sm font-medium text-white shrink-0"
          >
            New project
          </button>
        </header>

        {projects.length === 0 ? (
          <section className="rounded-[12px] bg-[#FFFFFF] border border-[#E4E7EC] p-8 md:p-12 text-center space-y-3">
            <h2 className="text-lg font-semibold text-[#17202A]">No projects yet</h2>
            <p className="text-sm text-[#667085] max-w-md mx-auto">
              Start by creating a project for your team’s spreadsheets, then upload .csv or .xlsx
              files to validate and inspect them.
            </p>
            <div className="pt-2">
              <button
                type="button"
                onClick={() => {
                  setCreateError(null);
                  setModalOpen(true);
                }}
                className="rounded-[8px] bg-[#315EFB] hover:bg-[#244DE0] px-4 py-2 text-sm font-medium text-white"
              >
                Create your first project
              </button>
            </div>
          </section>
        ) : (
          <section
            aria-label="Projects"
            className="grid grid-cols-1 md:grid-cols-2 gap-4"
          >
            {projects.map((project) => (
              <Link
                key={project.id}
                href={`/projects/${project.id}`}
                className="block rounded-[12px] bg-[#FFFFFF] border border-[#E4E7EC] hover:border-[#315EFB] p-5 space-y-3 transition-colors"
              >
                <div className="flex items-start justify-between gap-3">
                  <h2 className="text-base font-semibold text-[#17202A]">{project.name}</h2>
                  {project.reporting_context && (
                    <span className="shrink-0 rounded-full border border-[#E4E7EC] bg-[#F7F8FA] px-2.5 py-0.5 text-xs font-medium text-[#667085]">
                      {CONTEXT_LABELS[project.reporting_context]}
                    </span>
                  )}
                </div>

                {project.description && (
                  <p className="text-sm text-[#667085] line-clamp-2">{project.description}</p>
                )}

                <div className="pt-2 border-t border-[#E4E7EC] flex items-center justify-between text-xs text-[#667085]">
                  <span className="tabular-nums font-medium text-[#17202A]">
                    {project.file_count} {project.file_count === 1 ? "file" : "files"}
                  </span>
                  <span className="tabular-nums">Updated {formatUtcToLocal(project.updated_at)}</span>
                </div>
              </Link>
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
    </AppShell>
  );
}
