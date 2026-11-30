import { AlertTriangle, CheckCircle2, Clock, Loader2, XCircle } from "lucide-react";

interface StatusBadgeProps {
  status: string;
}

interface StatusStyle {
  label: string;
  classes: string;
  icon: React.ReactNode;
}

const STATUS_MAP: Record<string, StatusStyle> = {
  completed: {
    label: "Validated",
    classes: "bg-[#16845B]/10 text-[#16845B] border-[#16845B]/25",
    icon: <CheckCircle2 className="h-3.5 w-3.5" />,
  },
  queued: {
    label: "Queued",
    classes: "bg-[#667085]/10 text-[#667085] border-[#667085]/25",
    icon: <Clock className="h-3.5 w-3.5" />,
  },
  processing: {
    label: "Processing",
    classes: "bg-[#667085]/10 text-[#667085] border-[#667085]/25",
    icon: <Loader2 className="h-3.5 w-3.5 animate-spin" />,
  },
  needs_review: {
    label: "Needs review",
    classes: "bg-[#B7791F]/10 text-[#B7791F] border-[#B7791F]/25",
    icon: <AlertTriangle className="h-3.5 w-3.5" />,
  },
  failed: {
    label: "Failed",
    classes: "bg-[#C0392B]/10 text-[#C0392B] border-[#C0392B]/25",
    icon: <XCircle className="h-3.5 w-3.5" />,
  },
};

export function StatusBadge({ status }: StatusBadgeProps) {
  const style = STATUS_MAP[status] ?? {
    label: status,
    classes: "bg-[#667085]/10 text-[#667085] border-[#E4E7EC]",
    icon: <Clock className="h-3.5 w-3.5" />,
  };

  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full border text-xs font-medium ${style.classes}`}
    >
      <span aria-hidden="true">{style.icon}</span>
      <span>{style.label}</span>
    </span>
  );
}
