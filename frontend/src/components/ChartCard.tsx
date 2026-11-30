"use client";

import { BarChart3, Info, Table2, Trash2 } from "lucide-react";
import { useState } from "react";
import type { ChartResult, ChartType } from "@/lib/types";

interface ChartCardProps {
  chart: ChartResult;
  editable?: boolean;
  onChangeType?: (chartId: string, newType: ChartType) => void;
  onRemove?: (chartId: string) => void;
}

const PALETTE = ["#315EFB", "#16845B", "#2878A8", "#B7791F", "#667085", "#17202A"];

const SWITCHABLE_TYPES: ChartType[] = [
  "bar",
  "stacked_bar",
  "donut",
  "pie",
  "line",
  "area",
  "funnel",
  "table",
];

export function ChartCard({ chart, editable = true, onChangeType, onRemove }: ChartCardProps) {
  const [showDataTable, setShowDataTable] = useState(false);
  const [showDefinition, setShowDefinition] = useState(false);

  const isEmpty =
    Boolean(chart.empty_reason) ||
    (chart.chart_type === "table" ? chart.table_rows.length === 0 : chart.series.length === 0);

  return (
    <article className="surface-card p-5 flex flex-col justify-between gap-4">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="text-base font-semibold text-[#17202A] truncate">{chart.title}</h3>
          <p className="text-xs text-[#667085] mt-0.5">
            {chart.aggregation}
            {chart.measure ? `(${chart.measure})` : ""}
            {chart.dimension ? ` by ${chart.dimension}` : ""}
            {chart.unit ? ` • ${chart.unit}` : ""}
          </p>
        </div>

        {editable && (
          <div className="flex items-center gap-1.5 shrink-0">
            {chart.chart_type !== "table" && chart.chart_type !== "burndown" && onChangeType && (
              <select
                aria-label={`Chart type for ${chart.title}`}
                value={chart.chart_type}
                onChange={(e) => onChangeType(chart.id, e.target.value as ChartType)}
                className="rounded-[6px] border border-[#E4E7EC] px-2 py-1 text-xs bg-white text-[#17202A]"
              >
                {SWITCHABLE_TYPES.map((t) => (
                  <option key={t} value={t}>
                    {t}
                  </option>
                ))}
              </select>
            )}
            {onRemove && (
              <button
                type="button"
                onClick={() => onRemove(chart.id)}
                className="inline-flex items-center justify-center h-7 w-7 text-[#667085] hover:text-[#C0392B] hover:bg-[#C0392B]/10 rounded-[6px] transition-colors"
                aria-label={`Remove ${chart.title}`}
                title="Remove widget"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            )}
          </div>
        )}
      </div>

      {isEmpty ? (
        <div className="py-10 text-center text-sm text-[#667085] border border-dashed border-[#E4E7EC] rounded-[8px]">
          {chart.empty_reason ?? "Insufficient data to render this chart."}
        </div>
      ) : showDataTable || chart.chart_type === "table" ? (
        <div className="overflow-x-auto max-h-64 border border-[#E4E7EC] rounded-[8px]">
          {chart.chart_type === "table" ? (
            <table className="w-full text-left text-xs border-collapse">
              <thead className="bg-[#F7F8FA] border-b border-[#E4E7EC] text-[#667085]">
                <tr>
                  {chart.table_columns.map((col) => (
                    <th key={col} className="py-2 px-3 font-medium whitespace-nowrap">
                      {col}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E4E7EC]">
                {chart.table_rows.map((row, i) => (
                  <tr key={i} className={i % 2 === 1 ? "bg-[#F7F8FA]/40" : ""}>
                    {chart.table_columns.map((col) => (
                      <td key={col} className="py-2 px-3 whitespace-nowrap tabular-nums">
                        {row[col] === null || row[col] === undefined ? "—" : String(row[col])}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <table className="w-full text-left text-xs border-collapse">
              <thead className="bg-[#F7F8FA] border-b border-[#E4E7EC] text-[#667085]">
                <tr>
                  <th className="py-2 px-3 font-medium">{chart.dimension ?? "Category"}</th>
                  {chart.chart_type === "stacked_bar" &&
                    (chart.series_keys ?? []).map((sk) => (
                      <th key={sk} className="py-2 px-3 font-medium text-right whitespace-nowrap">
                        {sk}
                      </th>
                    ))}
                  <th className="py-2 px-3 font-medium text-right">
                    {chart.chart_type === "stacked_bar" ? "Total" : "Value"}
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E4E7EC]">
                {chart.series.map((pt, i) => (
                  <tr key={pt.label} className={i % 2 === 1 ? "bg-[#F7F8FA]/40" : ""}>
                    <td className="py-2 px-3">{pt.label}</td>
                    {chart.chart_type === "stacked_bar" &&
                      (chart.series_keys ?? []).map((sk) => (
                        <td key={sk} className="py-2 px-3 text-right tabular-nums text-[#667085]">
                          {(pt.breakdown?.[sk] ?? 0).toLocaleString()}
                        </td>
                      ))}
                    <td className="py-2 px-3 text-right tabular-nums font-medium">
                      {pt.value.toLocaleString()}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      ) : chart.chart_type === "stacked_bar" ? (
        <StackedBarVisualization chart={chart} />
      ) : chart.chart_type === "pie" || chart.chart_type === "donut" ? (
        <DonutVisualization chart={chart} />
      ) : chart.chart_type === "line" ||
        chart.chart_type === "area" ||
        chart.chart_type === "burndown" ? (
        <LineVisualization chart={chart} />
      ) : chart.chart_type === "funnel" ? (
        <FunnelVisualization chart={chart} />
      ) : (
        <BarVisualization chart={chart} />
      )}

      <p className="sr-only">{chart.accessible_summary}</p>

      <div className="pt-2.5 border-t border-[#E4E7EC] flex flex-wrap items-center justify-between gap-2 text-xs text-[#667085]">
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={() => setShowDefinition((s) => !s)}
            className="inline-flex items-center gap-1 hover:text-[#17202A] font-medium"
          >
            <Info className="h-3.5 w-3.5" />
            <span>{showDefinition ? "Hide formula" : "Source & formula"}</span>
          </button>
          {chart.chart_type !== "table" && (
            <button
              type="button"
              onClick={() => setShowDataTable((s) => !s)}
              className="inline-flex items-center gap-1 hover:text-[#17202A] font-medium"
            >
              {showDataTable ? (
                <>
                  <BarChart3 className="h-3.5 w-3.5" />
                  <span>View chart</span>
                </>
              ) : (
                <>
                  <Table2 className="h-3.5 w-3.5" />
                  <span>View data</span>
                </>
              )}
            </button>
          )}
        </div>
        <span className="truncate max-w-xs" title={chart.accessible_summary}>
          {chart.accessible_summary}
        </span>
      </div>

      {showDefinition && (
        <div className="rounded-[8px] bg-[#F7F8FA] border border-[#E4E7EC] p-3 text-xs text-[#667085] space-y-1">
          <p>{chart.definition}</p>
          <p>
            Source fields:{" "}
            <span className="font-medium text-[#17202A]">
              {chart.source_fields.join(", ") || "N/A"}
            </span>
          </p>
        </div>
      )}
    </article>
  );
}

function StackedBarVisualization({ chart }: { chart: ChartResult }) {
  const [hoveredSegment, setHoveredSegment] = useState<{
    label: string;
    series: string;
    value: number;
  } | null>(null);
  const seriesKeys =
    chart.series_keys && chart.series_keys.length > 0
      ? chart.series_keys
      : Array.from(
          new Set(chart.series.flatMap((pt) => Object.keys(pt.breakdown ?? {})))
        );
  const maxTotal = Math.max(...chart.series.map((p) => p.value), 1);

  if (seriesKeys.length === 0) {
    return <BarVisualization chart={chart} />;
  }

  return (
    <div className="space-y-3" role="img" aria-label={chart.accessible_summary}>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-[#667085]">
        {seriesKeys.map((sk, idx) => (
          <span key={sk} className="inline-flex items-center gap-1.5">
            <span
              aria-hidden="true"
              className="h-2.5 w-2.5 rounded-xs shrink-0"
              style={{ backgroundColor: PALETTE[idx % PALETTE.length] }}
            />
            <span className="text-[#17202A] font-medium">{sk}</span>
          </span>
        ))}
      </div>

      <div className="space-y-2.5">
        {chart.series.map((pt) => {
          const rowTotal = Math.max(0, pt.value);
          return (
            <div key={pt.label} className="space-y-1">
              <div className="flex items-center justify-between text-xs gap-2">
                <span className="text-[#17202A] font-medium truncate">{pt.label}</span>
                <span className="tabular-nums text-[#17202A] font-semibold shrink-0">
                  {rowTotal.toLocaleString()}
                </span>
              </div>
              <div className="h-3 w-full rounded-full bg-[#F7F8FA] border border-[#E4E7EC]/60 overflow-hidden flex">
                {seriesKeys.map((sk, idx) => {
                  const segVal = Math.max(0, pt.breakdown?.[sk] ?? 0);
                  if (segVal <= 0) return null;
                  const widthPct = (segVal / maxTotal) * 100;
                  return (
                    <div
                      key={sk}
                      className="h-full transition-opacity cursor-pointer"
                      style={{
                        width: `${widthPct}%`,
                        backgroundColor: PALETTE[idx % PALETTE.length],
                        opacity:
                          hoveredSegment &&
                          (hoveredSegment.label !== pt.label || hoveredSegment.series !== sk)
                            ? 0.55
                            : 1,
                      }}
                      title={`${pt.label} • ${sk}: ${segVal.toLocaleString()}`}
                      onMouseEnter={() =>
                        setHoveredSegment({ label: pt.label, series: sk, value: segVal })
                      }
                      onMouseLeave={() => setHoveredSegment(null)}
                    />
                  );
                })}
              </div>
            </div>
          );
        })}
      </div>

      {hoveredSegment && (
        <div className="inline-flex items-center gap-2 rounded-[6px] border border-[#E4E7EC] bg-[#F7F8FA] px-2.5 py-1 text-[11px] tabular-nums">
          <span className="font-medium text-[#17202A]">
            {hoveredSegment.label} — {hoveredSegment.series}:
          </span>
          <span className="font-semibold text-[#315EFB]">
            {hoveredSegment.value.toLocaleString()}
          </span>
        </div>
      )}
    </div>
  );
}

function BarVisualization({ chart }: { chart: ChartResult }) {
  const maxVal = Math.max(...chart.series.map((p) => p.value), 1);
  const total = chart.series.reduce((sum, p) => sum + Math.max(0, p.value), 0) || 1;

  return (
    <div className="space-y-3" role="img" aria-label={chart.accessible_summary}>
      {chart.series.map((pt, idx) => {
        const pct = Math.max(2, Math.round((pt.value / maxVal) * 100));
        const share = Math.round((Math.max(0, pt.value) / total) * 100);
        return (
          <div key={pt.label} className="space-y-1">
            <div className="flex items-center justify-between text-xs gap-2">
              <span className="text-[#17202A] font-medium truncate">{pt.label}</span>
              <span className="tabular-nums text-[#17202A] shrink-0">
                <strong>{pt.value.toLocaleString()}</strong>{" "}
                <span className="text-[#667085]">({share}%)</span>
              </span>
            </div>
            <div className="h-2.5 w-full rounded-full bg-[#F7F8FA] border border-[#E4E7EC]/60 overflow-hidden">
              <div
                className="h-full rounded-full transition-all"
                style={{
                  width: `${pct}%`,
                  backgroundColor: PALETTE[idx % PALETTE.length],
                }}
              />
            </div>
          </div>
        );
      })}
    </div>
  );
}

function FunnelVisualization({ chart }: { chart: ChartResult }) {
  const maxVal = Math.max(...chart.series.map((p) => p.value), 1);
  return (
    <div className="space-y-2 py-1" role="img" aria-label={chart.accessible_summary}>
      {chart.series.map((pt, idx) => {
        const widthPct = Math.max(24, Math.round((pt.value / maxVal) * 100));
        return (
          <div key={pt.label} className="flex items-center gap-3 text-xs">
            <span className="w-24 truncate text-[#667085] text-right">{pt.label}</span>
            <div className="flex-1 flex justify-center">
              <div
                className="h-7 rounded-[6px] flex items-center justify-center text-white font-medium tabular-nums px-2"
                style={{
                  width: `${widthPct}%`,
                  backgroundColor: PALETTE[idx % PALETTE.length],
                }}
              >
                {pt.value.toLocaleString()}
              </div>
            </div>
          </div>
        );
      })}
    </div>
  );
}

function DonutVisualization({ chart }: { chart: ChartResult }) {
  const [hoveredLabel, setHoveredLabel] = useState<string | null>(null);
  const total = chart.series.reduce((sum, p) => sum + Math.max(0, p.value), 0) || 1;
  const radius = 54;
  const circumference = 2 * Math.PI * radius;

  const segments = chart.series.reduce<
    Array<{ label: string; value: number; dash: number; offset: number; color: string }>
  >((acc, pt, idx) => {
    const prevDash = acc.reduce((sum, item) => sum + item.dash, 0);
    const ratio = Math.max(0, pt.value) / total;
    const dash = ratio * circumference;
    acc.push({
      label: pt.label,
      value: pt.value,
      dash,
      offset: -prevDash,
      color: PALETTE[idx % PALETTE.length],
    });
    return acc;
  }, []);

  const activeSeg = segments.find((s) => s.label === hoveredLabel);

  return (
    <div
      className="flex flex-col sm:flex-row items-center gap-6"
      role="img"
      aria-label={chart.accessible_summary}
    >
      <div className="relative h-[148px] w-[148px] shrink-0">
        <svg width="148" height="148" viewBox="0 0 140 140">
          <g transform="rotate(-90 70 70)">
            {segments.map((seg) => (
              <circle
                key={seg.label}
                cx="70"
                cy="70"
                r={radius}
                fill="transparent"
                stroke={seg.color}
                strokeWidth={chart.chart_type === "pie" ? 48 : 22}
                strokeDasharray={`${seg.dash} ${circumference}`}
                strokeDashoffset={seg.offset}
                className="cursor-pointer transition-opacity"
                opacity={hoveredLabel && hoveredLabel !== seg.label ? 0.45 : 1}
                onMouseEnter={() => setHoveredLabel(seg.label)}
                onMouseLeave={() => setHoveredLabel(null)}
              />
            ))}
          </g>
        </svg>
        {chart.chart_type !== "pie" && (
          <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center text-center px-3">
            <span className="text-[10px] text-[#667085] truncate max-w-[76px]">
              {activeSeg ? activeSeg.label : "Total"}
            </span>
            <span className="text-sm font-semibold text-[#17202A] tabular-nums">
              {(activeSeg ? activeSeg.value : total).toLocaleString()}
            </span>
          </div>
        )}
      </div>

      <ul className="flex-1 w-full space-y-1.5 text-xs">
        {segments.map((seg) => (
          <li
            key={seg.label}
            onMouseEnter={() => setHoveredLabel(seg.label)}
            onMouseLeave={() => setHoveredLabel(null)}
            className={`flex items-center justify-between gap-2 rounded px-1.5 py-0.5 cursor-default ${
              hoveredLabel === seg.label ? "bg-[#F7F8FA]" : ""
            }`}
          >
            <span className="inline-flex items-center gap-2 truncate">
              <span
                aria-hidden="true"
                className="h-2.5 w-2.5 rounded-xs shrink-0"
                style={{ backgroundColor: seg.color }}
              />
              <span className="truncate text-[#17202A] font-medium">{seg.label}</span>
            </span>
            <span className="tabular-nums text-[#667085]">
              {seg.value.toLocaleString()} ({Math.round((seg.value / total) * 100)}%)
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function LineVisualization({ chart }: { chart: ChartResult }) {
  const [hoveredIdx, setHoveredIdx] = useState<number | null>(null);
  const width = 480;
  const height = 196;
  const padLeft = 42;
  const padRight = 16;
  const padTop = 16;
  const padBottom = 26;

  const maxVal = Math.max(...chart.series.map((p) => p.value), 1);
  const minVal = Math.min(...chart.series.map((p) => p.value), 0);
  const span = maxVal - minVal || 1;
  const innerW = width - padLeft - padRight;
  const innerH = height - padTop - padBottom;

  const coords = chart.series.map((pt, idx) => {
    const x =
      chart.series.length === 1
        ? padLeft + innerW / 2
        : padLeft + (idx / (chart.series.length - 1)) * innerW;
    const y = padTop + innerH - ((pt.value - minVal) / span) * innerH;
    return { x, y, pt };
  });

  const polyline = coords.map((c) => `${c.x},${c.y}`).join(" ");
  const strokeColor = chart.chart_type === "burndown" ? "#16845B" : "#315EFB";
  const showArea = chart.chart_type === "area" || chart.chart_type === "burndown";
  const areaPoints =
    coords.length > 1
      ? `${coords[0].x},${padTop + innerH} ${polyline} ${coords[coords.length - 1].x},${padTop + innerH}`
      : "";

  const yTicks = [0, 0.5, 1].map((t) => ({
    y: padTop + innerH - t * innerH,
    label: (minVal + t * span).toLocaleString(undefined, { maximumFractionDigits: 1 }),
  }));

  const activePoint = hoveredIdx !== null ? coords[hoveredIdx] : null;

  return (
    <div className="space-y-2" role="img" aria-label={chart.accessible_summary}>
      <div className="relative">
        <svg viewBox={`0 0 ${width} ${height}`} className="w-full h-48 overflow-visible">
          {yTicks.map((tick) => (
            <g key={tick.y}>
              <line
                x1={padLeft}
                y1={tick.y}
                x2={width - padRight}
                y2={tick.y}
                stroke="#E4E7EC"
                strokeDasharray="3 3"
              />
              <text
                x={padLeft - 6}
                y={tick.y + 3}
                textAnchor="end"
                className="fill-[#667085] text-[10px] tabular-nums"
              >
                {tick.label}
              </text>
            </g>
          ))}

          {chart.chart_type === "burndown" && coords.length > 1 && (
            <line
              x1={coords[0].x}
              y1={coords[0].y}
              x2={coords[coords.length - 1].x}
              y2={padTop + innerH}
              stroke="#667085"
              strokeWidth="1.25"
              strokeDasharray="4 4"
              opacity={0.55}
            />
          )}

          {showArea && areaPoints && (
            <polygon points={areaPoints} fill={strokeColor} opacity={0.1} />
          )}

          {coords.length > 1 && (
            <polyline fill="none" stroke={strokeColor} strokeWidth="2.5" points={polyline} />
          )}

          {coords.map((c, idx) => (
            <g key={c.pt.label}>
              <circle
                cx={c.x}
                cy={c.y}
                r={hoveredIdx === idx ? 5.5 : 3.5}
                fill={strokeColor}
                stroke="#FFFFFF"
                strokeWidth="1.5"
                className="cursor-pointer"
                onMouseEnter={() => setHoveredIdx(idx)}
                onMouseLeave={() => setHoveredIdx(null)}
              />
            </g>
          ))}
        </svg>

        {activePoint && (
          <div className="mt-1 inline-flex items-center gap-2 rounded-[6px] border border-[#E4E7EC] bg-[#F7F8FA] px-2.5 py-1 text-[11px] tabular-nums">
            <span className="font-medium text-[#17202A]">{activePoint.pt.label}:</span>
            <span className="font-semibold text-[#315EFB]">
              {activePoint.pt.value.toLocaleString()}
            </span>
          </div>
        )}
      </div>

      <div className="flex items-center justify-between text-[11px] text-[#667085] tabular-nums">
        <span>{chart.series[0]?.label}</span>
        <span>
          Min: {minVal.toLocaleString()} • Max: {maxVal.toLocaleString()}
        </span>
        <span>{chart.series[chart.series.length - 1]?.label}</span>
      </div>
    </div>
  );
}
