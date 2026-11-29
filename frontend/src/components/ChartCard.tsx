"use client";

import { useState } from "react";
import type { ChartResult, ChartType } from "@/lib/types";

interface ChartCardProps {
  chart: ChartResult;
  editable?: boolean;
  onChangeType?: (chartId: string, newType: ChartType) => void;
  onRemove?: (chartId: string) => void;
}

const PALETTE = ["#315EFB", "#16845B", "#2878A8", "#B7791F", "#667085", "#17202A"];

const SWITCHABLE_TYPES: ChartType[] = ["bar", "donut", "pie", "line", "area", "table"];

export function ChartCard({ chart, editable = true, onChangeType, onRemove }: ChartCardProps) {
  const [showDataTable, setShowDataTable] = useState(false);
  const [showDefinition, setShowDefinition] = useState(false);

  const isEmpty =
    Boolean(chart.empty_reason) ||
    (chart.chart_type === "table" ? chart.table_rows.length === 0 : chart.series.length === 0);

  return (
    <article className="rounded-[12px] bg-[#FFFFFF] border border-[#E4E7EC] p-5 flex flex-col justify-between gap-4">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h3 className="text-base font-semibold text-[#17202A]">{chart.title}</h3>
          <p className="text-xs text-[#667085] mt-0.5">
            {chart.aggregation}
            {chart.measure ? `(${chart.measure})` : ""}
            {chart.dimension ? ` by ${chart.dimension}` : ""}
            {chart.unit ? ` • ${chart.unit}` : ""}
          </p>
        </div>

        {editable && (
          <div className="flex items-center gap-2 shrink-0">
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
                className="text-xs text-[#667085] hover:text-[#C0392B] px-1.5 py-1 rounded"
                aria-label={`Remove ${chart.title}`}
              >
                Remove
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
                  <tr key={i}>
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
                  <th className="py-2 px-3 font-medium text-right">Value</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E4E7EC]">
                {chart.series.map((pt) => (
                  <tr key={pt.label}>
                    <td className="py-2 px-3">{pt.label}</td>
                    <td className="py-2 px-3 text-right tabular-nums font-medium">
                      {pt.value.toLocaleString()}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      ) : chart.chart_type === "pie" || chart.chart_type === "donut" ? (
        <DonutVisualization chart={chart} />
      ) : chart.chart_type === "line" ||
        chart.chart_type === "area" ||
        chart.chart_type === "burndown" ? (
        <LineVisualization chart={chart} />
      ) : (
        <BarVisualization chart={chart} />
      )}

      <p className="sr-only">{chart.accessible_summary}</p>

      <div className="pt-2 border-t border-[#E4E7EC] flex flex-wrap items-center justify-between gap-2 text-xs text-[#667085]">
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={() => setShowDefinition((s) => !s)}
            className="hover:text-[#17202A] font-medium"
          >
            {showDefinition ? "Hide definition" : "Source & formula"}
          </button>
          {chart.chart_type !== "table" && (
            <button
              type="button"
              onClick={() => setShowDataTable((s) => !s)}
              className="hover:text-[#17202A] font-medium"
            >
              {showDataTable ? "View chart" : "View data table"}
            </button>
          )}
        </div>
        <span>{chart.accessible_summary}</span>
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

function BarVisualization({ chart }: { chart: ChartResult }) {
  const maxVal = Math.max(...chart.series.map((p) => p.value), 1);
  return (
    <div className="space-y-2.5" role="img" aria-label={chart.accessible_summary}>
      {chart.series.map((pt, idx) => {
        const pct = Math.max(2, Math.round((pt.value / maxVal) * 100));
        return (
          <div key={pt.label} className="space-y-1">
            <div className="flex items-center justify-between text-xs gap-2">
              <span className="text-[#17202A] truncate">{pt.label}</span>
              <span className="tabular-nums font-medium text-[#17202A]">
                {pt.value.toLocaleString()}
              </span>
            </div>
            <div className="h-2.5 w-full rounded-full bg-[#F7F8FA] overflow-hidden">
              <div
                className="h-full rounded-full"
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

function DonutVisualization({ chart }: { chart: ChartResult }) {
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

  return (
    <div
      className="flex flex-col sm:flex-row items-center gap-5"
      role="img"
      aria-label={chart.accessible_summary}
    >
      <svg width="140" height="140" viewBox="0 0 140 140" className="shrink-0">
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
            />
          ))}
        </g>
      </svg>

      <ul className="flex-1 w-full space-y-1.5 text-xs">
        {segments.map((seg) => (
          <li key={seg.label} className="flex items-center justify-between gap-2">
            <span className="inline-flex items-center gap-2 truncate">
              <span
                aria-hidden="true"
                className="h-2.5 w-2.5 rounded-xs shrink-0"
                style={{ backgroundColor: seg.color }}
              />
              <span className="truncate text-[#17202A]">{seg.label}</span>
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
  const width = 460;
  const height = 180;
  const padX = 28;
  const padY = 20;
  const maxVal = Math.max(...chart.series.map((p) => p.value), 1);
  const minVal = Math.min(...chart.series.map((p) => p.value), 0);
  const span = maxVal - minVal || 1;

  const coords = chart.series.map((pt, idx) => {
    const x =
      chart.series.length === 1
        ? width / 2
        : padX + (idx / (chart.series.length - 1)) * (width - padX * 2);
    const y = height - padY - ((pt.value - minVal) / span) * (height - padY * 2);
    return { x, y, pt };
  });

  const polyline = coords.map((c) => `${c.x},${c.y}`).join(" ");
  const strokeColor = chart.chart_type === "burndown" ? "#16845B" : "#315EFB";

  return (
    <div className="space-y-2" role="img" aria-label={chart.accessible_summary}>
      <svg viewBox={`0 0 ${width} ${height}`} className="w-full h-44 overflow-visible">
        <line
          x1={padX}
          y1={height - padY}
          x2={width - padX}
          y2={height - padY}
          stroke="#E4E7EC"
        />
        {coords.length > 1 && (
          <polyline fill="none" stroke={strokeColor} strokeWidth="2.5" points={polyline} />
        )}
        {coords.map((c) => (
          <g key={c.pt.label}>
            <circle cx={c.x} cy={c.y} r="4" fill={strokeColor} />
            <title>{`${c.pt.label}: ${c.pt.value}`}</title>
          </g>
        ))}
      </svg>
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
