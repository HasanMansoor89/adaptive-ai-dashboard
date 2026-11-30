"use client";

import { AlertTriangle, Trash2 } from "lucide-react";

interface ConfirmDeleteModalProps {
  open: boolean;
  title: string;
  description: string;
  confirmLabel?: string;
  deleting: boolean;
  error?: string | null;
  onCancel: () => void;
  onConfirm: () => void;
}

export function ConfirmDeleteModal({
  open,
  title,
  description,
  confirmLabel = "Delete permanently",
  deleting,
  error,
  onCancel,
  onConfirm,
}: ConfirmDeleteModalProps) {
  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-[#17202A]/45 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="confirm-delete-title"
    >
      <div className="w-full max-w-md surface-card p-6 space-y-4">
        <div className="flex items-start gap-3">
          <span className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[#C0392B]/10 text-[#C0392B]">
            <AlertTriangle className="h-5 w-5" />
          </span>
          <div className="space-y-1">
            <h2 id="confirm-delete-title" className="text-base font-semibold text-[#17202A]">
              {title}
            </h2>
            <p className="text-sm text-[#667085] leading-relaxed">{description}</p>
          </div>
        </div>

        {error && (
          <p
            role="alert"
            className="rounded-[8px] border border-[#C0392B]/30 bg-[#C0392B]/10 px-3 py-2 text-xs text-[#C0392B]"
          >
            {error}
          </p>
        )}

        <div className="flex items-center justify-end gap-2.5 pt-2">
          <button
            type="button"
            disabled={deleting}
            onClick={onCancel}
            className="rounded-[8px] border border-[#E4E7EC] px-4 py-2 text-xs font-medium text-[#17202A] hover:bg-[#F7F8FA] disabled:opacity-50"
          >
            Cancel
          </button>
          <button
            type="button"
            disabled={deleting}
            onClick={onConfirm}
            className="inline-flex items-center gap-1.5 rounded-[8px] bg-[#C0392B] hover:bg-[#A93226] px-4 py-2 text-xs font-medium text-white disabled:opacity-50"
          >
            <Trash2 className="h-3.5 w-3.5" />
            <span>{deleting ? "Deleting..." : confirmLabel}</span>
          </button>
        </div>
      </div>
    </div>
  );
}
