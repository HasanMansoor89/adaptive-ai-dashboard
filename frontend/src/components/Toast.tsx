"use client";

import { AlertTriangle, CheckCircle2, Info, X, XCircle } from "lucide-react";

export interface ToastItem {
  id: string;
  tone: "success" | "info" | "warning" | "error";
  message: string;
}

interface ToastStackProps {
  toasts: ToastItem[];
  onDismiss: (id: string) => void;
}

const TONE_CLASSES: Record<ToastItem["tone"], string> = {
  success: "border-[#16845B]/30 bg-[#FFFFFF] text-[#17202A]",
  info: "border-[#2878A8]/30 bg-[#FFFFFF] text-[#17202A]",
  warning: "border-[#B7791F]/30 bg-[#FFFFFF] text-[#17202A]",
  error: "border-[#C0392B]/40 bg-[#FFFFFF] text-[#C0392B]",
};

function ToneIcon({ tone }: { tone: ToastItem["tone"] }) {
  if (tone === "success") return <CheckCircle2 className="h-4 w-4 text-[#16845B] shrink-0" />;
  if (tone === "warning") return <AlertTriangle className="h-4 w-4 text-[#B7791F] shrink-0" />;
  if (tone === "error") return <XCircle className="h-4 w-4 text-[#C0392B] shrink-0" />;
  return <Info className="h-4 w-4 text-[#2878A8] shrink-0" />;
}

export function ToastStack({ toasts, onDismiss }: ToastStackProps) {
  if (toasts.length === 0) return null;

  return (
    <div
      aria-live="polite"
      className="fixed bottom-4 right-4 z-50 flex flex-col gap-2 w-full max-w-sm px-4 sm:px-0"
    >
      {toasts.map((toast) => (
        <div
          key={toast.id}
          role={toast.tone === "error" ? "alert" : "status"}
          className={`flex items-start gap-2.5 rounded-[10px] border px-3.5 py-3 shadow-md text-xs font-medium ${TONE_CLASSES[toast.tone]}`}
        >
          <ToneIcon tone={toast.tone} />
          <p className="flex-1 leading-relaxed">{toast.message}</p>
          <button
            type="button"
            onClick={() => onDismiss(toast.id)}
            aria-label="Dismiss notification"
            className="text-[#667085] hover:text-[#17202A] p-0.5 rounded"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      ))}
    </div>
  );
}
