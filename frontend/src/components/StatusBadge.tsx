interface StatusBadgeProps {
  status: string;
}

interface StatusStyle {
  label: string;
  symbol: string;
  classes: string;
}

const STATUS_MAP: Record<string, StatusStyle> = {
  completed: {
    label: "Validated",
    symbol: "✓",
    classes: "bg-[#16845B]/10 text-[#16845B] border-[#16845B]/25",
  },
  queued: {
    label: "Queued",
    symbol: "◷",
    classes: "bg-[#2878A8]/10 text-[#2878A8] border-[#2878A8]/25",
  },
  processing: {
    label: "Processing",
    symbol: "↻",
    classes: "bg-[#2878A8]/10 text-[#2878A8] border-[#2878A8]/25",
  },
  needs_review: {
    label: "Needs review",
    symbol: "!",
    classes: "bg-[#B7791F]/10 text-[#B7791F] border-[#B7791F]/25",
  },
  failed: {
    label: "Failed",
    symbol: "✕",
    classes: "bg-[#C0392B]/10 text-[#C0392B] border-[#C0392B]/25",
  },
};

export function StatusBadge({ status }: StatusBadgeProps) {
  const style = STATUS_MAP[status] ?? {
    label: status,
    symbol: "•",
    classes: "bg-[#667085]/10 text-[#667085] border-[#E4E7EC]",
  };

  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full border text-xs font-medium ${style.classes}`}
    >
      <span aria-hidden="true">{style.symbol}</span>
      <span>{style.label}</span>
    </span>
  );
}
