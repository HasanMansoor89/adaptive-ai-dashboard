"use client";

import { ChevronLeft, ChevronRight, StickyNote, X } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { ChartCard } from "@/components/ChartCard";
import { formatUtcToLocal } from "@/lib/api";
import type { DashboardView } from "@/lib/types";

interface PresentationOverlayProps {
  open: boolean;
  projectName: string;
  dashboard: DashboardView;
  onClose: () => void;
}

export function PresentationOverlay({
  open,
  projectName,
  dashboard,
  onClose,
}: PresentationOverlayProps) {
  const [slideIndex, setSlideIndex] = useState(0);
  const [showNotes, setShowNotes] = useState(true);

  const slides = useMemo(() => {
    const items: Array<{
      id: string;
      kind: "title" | "kpis" | "chart" | "notes";
      heading: string;
      notes: string;
      chartIdx?: number;
    }> = [
      {
        id: "title",
        kind: "title",
        heading: dashboard.title,
        notes: dashboard.summary_text,
      },
      {
        id: "kpis",
        kind: "kpis",
        heading: "Key Metrics Overview",
        notes: dashboard.kpis
          .map((k) => `${k.name}: ${k.formatted_value} (${k.definition})`)
          .join(" "),
      },
    ];

    dashboard.charts.forEach((chart, idx) => {
      items.push({
        id: `chart-${chart.id}`,
        kind: "chart",
        heading: chart.title,
        notes: `${chart.accessible_summary} ${chart.definition}`.trim(),
        chartIdx: idx,
      });
    });

    items.push({
      id: "notes",
      kind: "notes",
      heading: "Data Freshness & Quality Notes",
      notes:
        dashboard.warnings.length > 0
          ? dashboard.warnings.join(" ")
          : "All underlying datasets passed review with no open quality warnings.",
    });

    return items;
  }, [dashboard]);

  const currentIndex = Math.min(slideIndex, Math.max(0, slides.length - 1));

  useEffect(() => {
    if (!open) return;
    function handleKey(event: KeyboardEvent) {
      if (event.key === "Escape") {
        onClose();
      } else if (event.key === "ArrowRight") {
        setSlideIndex((i) => Math.min(slides.length - 1, i + 1));
      } else if (event.key === "ArrowLeft") {
        setSlideIndex((i) => Math.max(0, i - 1));
      }
    }
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, [open, onClose, slides.length]);

  if (!open) return null;
  const slide = slides[currentIndex];

  return (
    <div
      className="fixed inset-0 z-50 bg-[#17202A] text-white flex flex-col"
      role="dialog"
      aria-modal="true"
      aria-label="Presentation mode"
    >
      <header className="px-6 py-4 border-b border-white/15 flex items-center justify-between gap-4">
        <div className="min-w-0">
          <p className="text-xs text-white/70 truncate">{projectName}</p>
          <p className="text-xs text-white/70 tabular-nums">
            Data last updated: {formatUtcToLocal(dashboard.updated_at)} •{" "}
            {dashboard.active_row_count}/{dashboard.total_row_count} active rows
          </p>
        </div>

        <div className="flex items-center gap-3 shrink-0">
          <button
            type="button"
            onClick={() => setShowNotes((n) => !n)}
            className="inline-flex items-center gap-1.5 rounded-[8px] border border-white/25 px-3 py-1.5 text-xs font-medium hover:bg-white/10"
          >
            <StickyNote className="h-3.5 w-3.5" />
            <span>{showNotes ? "Hide notes" : "Show notes"}</span>
          </button>
          <button
            type="button"
            onClick={onClose}
            className="inline-flex items-center gap-1.5 rounded-[8px] bg-white text-[#17202A] px-3 py-1.5 text-xs font-semibold"
          >
            <X className="h-3.5 w-3.5" />
            <span>Exit (Esc)</span>
          </button>
        </div>
      </header>

      <div className="flex-1 min-h-0 flex flex-col lg:flex-row overflow-y-auto">
        <main className="flex-1 p-6 md:p-12 flex items-center justify-center">
          <div className="w-full max-w-4xl space-y-6">
            {slide.kind === "title" && (
              <div className="space-y-4">
                <span className="inline-block rounded-full bg-[#315EFB] px-3 py-1 text-xs font-medium">
                  Domain: {dashboard.domain}
                </span>
                <h1 className="text-3xl md:text-5xl font-semibold tracking-tight">
                  {dashboard.title}
                </h1>
                <p className="text-lg text-white/80 max-w-2xl">{dashboard.summary_text}</p>
              </div>
            )}

            {slide.kind === "kpis" && (
              <div className="space-y-6">
                <h2 className="text-2xl md:text-3xl font-semibold">{slide.heading}</h2>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  {dashboard.kpis.map((kpi) => (
                    <div
                      key={kpi.id}
                      className="rounded-[12px] bg-[#FFFFFF] text-[#17202A] p-6 space-y-2"
                    >
                      <p className="text-sm font-medium text-[#667085]">{kpi.name}</p>
                      <p className="text-4xl font-semibold tabular-nums">{kpi.formatted_value}</p>
                      <p className="text-xs text-[#667085]">{kpi.definition}</p>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {slide.kind === "chart" && slide.chartIdx !== undefined && (
              <div className="space-y-4 text-[#17202A]">
                <h2 className="text-2xl font-semibold text-white">{slide.heading}</h2>
                <ChartCard chart={dashboard.charts[slide.chartIdx]} editable={false} />
              </div>
            )}

            {slide.kind === "notes" && (
              <div className="space-y-4">
                <h2 className="text-2xl md:text-3xl font-semibold">{slide.heading}</h2>
                <div className="rounded-[12px] bg-white/10 border border-white/15 p-6 space-y-3 text-base">
                  <p>
                    Active records in view:{" "}
                    <strong className="tabular-nums">
                      {dashboard.active_row_count} / {dashboard.total_row_count}
                    </strong>
                  </p>
                  {dashboard.warnings.length === 0 ? (
                    <p className="text-[#6EE7B7]">
                      All selected dataset mappings are confirmed with no open warnings.
                    </p>
                  ) : (
                    <ul className="list-disc pl-5 space-y-1 text-[#FCD34D]">
                      {dashboard.warnings.map((w, i) => (
                        <li key={i}>{w}</li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>
            )}
          </div>
        </main>

        {showNotes && (
          <aside className="w-full lg:w-80 border-t lg:border-t-0 lg:border-l border-white/15 p-6 bg-black/20 space-y-2">
            <h3 className="text-xs font-semibold uppercase tracking-wide text-white/70">
              Speaker notes (source-grounded)
            </h3>
            <p className="text-sm text-white/90 leading-relaxed">{slide.notes}</p>
          </aside>
        )}
      </div>

      <footer className="px-6 py-4 border-t border-white/15 flex items-center justify-between gap-4">
        <button
          type="button"
          disabled={currentIndex === 0}
          onClick={() => setSlideIndex((i) => Math.max(0, i - 1))}
          className="inline-flex items-center gap-1 rounded-[8px] border border-white/25 px-4 py-2 text-xs font-medium disabled:opacity-40 hover:bg-white/10"
        >
          <ChevronLeft className="h-3.5 w-3.5" />
          <span>Previous</span>
        </button>

        <div className="flex items-center gap-2">
          <div className="hidden sm:flex items-center gap-1.5">
            {slides.map((s, idx) => (
              <button
                key={s.id}
                type="button"
                onClick={() => setSlideIndex(idx)}
                aria-label={`Go to slide ${idx + 1}`}
                className={`h-2 rounded-full transition-all ${
                  idx === currentIndex ? "w-5 bg-[#315EFB]" : "w-2 bg-white/30 hover:bg-white/50"
                }`}
              />
            ))}
          </div>
          <span className="text-xs text-white/80 tabular-nums">
            Slide {currentIndex + 1} of {slides.length}
          </span>
        </div>

        <button
          type="button"
          disabled={currentIndex >= slides.length - 1}
          onClick={() => setSlideIndex((i) => Math.min(slides.length - 1, i + 1))}
          className="inline-flex items-center gap-1 rounded-[8px] border border-white/25 px-4 py-2 text-xs font-medium disabled:opacity-40 hover:bg-white/10"
        >
          <span>Next</span>
          <ChevronRight className="h-3.5 w-3.5" />
        </button>
      </footer>
    </div>
  );
}
