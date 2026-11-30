"use client";

import { useState, type FormEvent } from "react";
import type { ReportingContext } from "@/lib/types";

interface CreateProjectModalProps {
  open: boolean;
  submitting: boolean;
  serverError: string | null;
  onClose: () => void;
  onSubmit: (data: {
    name: string;
    description?: string;
    reporting_context?: ReportingContext;
  }) => Promise<void>;
}

export function CreateProjectModal({
  open,
  submitting,
  serverError,
  onClose,
  onSubmit,
}: CreateProjectModalProps) {
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [reportingContext, setReportingContext] = useState<ReportingContext | "">("");
  const [clientError, setClientError] = useState<string | null>(null);

  if (!open) return null;

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmed = name.trim();
    if (!trimmed) {
      setClientError("Project name is required.");
      return;
    }
    setClientError(null);
    await onSubmit({
      name: trimmed,
      description: description.trim() || undefined,
      reporting_context: reportingContext || undefined,
    });
  }

  const displayedError = clientError ?? serverError;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-[#17202A]/40 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="create-project-title"
    >
      <div className="w-full max-w-lg rounded-[12px] bg-[#FFFFFF] border border-[#E4E7EC] p-6 shadow-sm">
        <div className="flex items-center justify-between mb-4">
          <h2 id="create-project-title" className="text-lg font-semibold text-[#17202A]">
            New project
          </h2>
          <button
            type="button"
            onClick={onClose}
            className="text-sm text-[#667085] hover:text-[#17202A] px-2 py-1 rounded-[8px]"
            aria-label="Close modal"
          >
            ✕
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label htmlFor="project-name" className="block text-sm font-medium text-[#17202A] mb-1">
              Project name <span className="text-[#C0392B]">*</span>
            </label>
            <input
              id="project-name"
              type="text"
              required
              maxLength={160}
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g. Q4 Engineering Sprint Report"
              className="w-full rounded-[8px] border border-[#E4E7EC] px-3 py-2 text-sm text-[#17202A] bg-white"
            />
          </div>

          <div>
            <label
              htmlFor="project-description"
              className="block text-sm font-medium text-[#17202A] mb-1"
            >
              Description <span className="text-[#667085] font-normal">(optional)</span>
            </label>
            <textarea
              id="project-description"
              rows={3}
              maxLength={2000}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Weekly delivery status, blockers, and team velocity."
              className="w-full rounded-[8px] border border-[#E4E7EC] px-3 py-2 text-sm text-[#17202A] bg-white"
            />
          </div>

          <div>
            <label
              htmlFor="reporting-context"
              className="block text-sm font-medium text-[#17202A] mb-1"
            >
              Reporting context <span className="text-[#667085] font-normal">(optional)</span>
            </label>
            <select
              id="reporting-context"
              value={reportingContext}
              onChange={(e) => setReportingContext(e.target.value as ReportingContext | "")}
              className="w-full rounded-[8px] border border-[#E4E7EC] px-3 py-2 text-sm text-[#17202A] bg-white"
            >
              <option value="">Auto-detect after upload</option>
              <option value="project_management">Project Management</option>
              <option value="sales">Sales</option>
              <option value="operations">Operations</option>
              <option value="general">General</option>
            </select>
          </div>

          {displayedError && (
            <p
              role="alert"
              className="rounded-[8px] border border-[#C0392B]/30 bg-[#C0392B]/10 px-3 py-2 text-sm text-[#C0392B]"
            >
              {displayedError}
            </p>
          )}

          <div className="flex items-center justify-end gap-3 pt-2">
            <button
              type="button"
              onClick={onClose}
              disabled={submitting}
              className="px-4 py-2 rounded-[8px] border border-[#E4E7EC] text-sm font-medium text-[#17202A] hover:bg-[#F7F8FA] disabled:opacity-50"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="px-4 py-2 rounded-[8px] bg-[#667085] hover:bg-[#475467] text-sm font-medium text-white disabled:opacity-50"
            >
              {submitting ? "Creating..." : "Create project"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
