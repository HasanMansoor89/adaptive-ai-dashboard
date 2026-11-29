"use client";

import { useState } from "react";
import { ChartCard } from "@/components/ChartCard";
import { api, formatUtcToLocal } from "@/lib/api";
import type {
  ChartType,
  DashboardQuery,
  DashboardView,
  DatasetSummary,
  DomainName,
} from "@/lib/types";

interface DashboardPanelProps {
  projectId: string;
  datasets: DatasetSummary[];
  dashboard: DashboardView | null;
  onDashboardChanged: (dash: DashboardView) => void;
  onOpenPresentation: () => void;
}

const DOMAIN_LABELS: Record<DomainName, string> = {
  software_pm: "Software / IT Project Management",
  sales: "Sales",
  operations: "Operations",
  generic: "Generic",
};

export function DashboardPanel({
  projectId,
  datasets,
  dashboard,
  onDashboardChanged,
  onOpenPresentation,
}: DashboardPanelProps) {
  const [selectedDatasetId, setSelectedDatasetId] = useState<string>(datasets[0]?.id ?? "");
  const [domainOverride, setDomainOverride] = useState<DomainName | "">("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [expandedKpiId, setExpandedKpiId] = useState<string | null>(null);

  if (datasets.length === 0) {
    return (
      <section className="rounded-[12px] bg-[#FFFFFF] border border-[#E4E7EC] p-8 text-center space-y-2">
        <h2 className="text-base font-semibold text-[#17202A]">No data to visualize yet</h2>
        <p className="text-sm text-[#667085]">
          Upload a .csv or .xlsx spreadsheet first, confirm mappings in Extraction Review, and then
          generate your dashboard.
        </p>
      </section>
    );
  }

  async function handleGenerate(override?: DomainName) {
    setBusy(true);
    setError(null);
    try {
      const next = await api.generateDashboard(projectId, {
        dataset_id: selectedDatasetId || datasets[0]?.id,
        domain_override: override ?? (domainOverride || undefined),
      });
      onDashboardChanged(next);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to generate dashboard.");
    } finally {
      setBusy(false);
    }
  }

  async function handleFilterChange(nextQuery: DashboardQuery) {
    if (!dashboard) return;
    setBusy(true);
    setError(null);
    try {
      const updated = await api.queryDashboard(dashboard.id, nextQuery);
      onDashboardChanged(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to filter dashboard.");
    } finally {
      setBusy(false);
    }
  }

  async function handleChangeChartType(chartId: string, newType: ChartType) {
    if (!dashboard) return;
    setBusy(true);
    setError(null);
    try {
      const updated = await api.patchDashboard(dashboard.id, {
        widgets: [{ id: chartId, chart_type: newType }],
      });
      onDashboardChanged(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to update widget.");
    } finally {
      setBusy(false);
    }
  }

  async function handleRemoveWidget(chartId: string) {
    if (!dashboard) return;
    setBusy(true);
    setError(null);
    try {
      const updated = await api.patchDashboard(dashboard.id, {
        remove_widget_ids: [chartId],
      });
      onDashboardChanged(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to remove widget.");
    } finally {
      setBusy(false);
    }
  }

  if (!dashboard) {
    return (
      <section className="rounded-[12px] bg-[#FFFFFF] border border-[#E4E7EC] p-6 md:p-8 space-y-4">
        <div className="space-y-1">
          <h2 className="text-lg font-semibold text-[#17202A]">Generate adaptive dashboard</h2>
          <p className="text-sm text-[#667085]">
            Choose a dataset and optional domain template. All KPIs and charts are computed
            deterministically from your normalized rows.
          </p>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 max-w-2xl">
          <div>
            <label htmlFor="dash-dataset" className="block text-xs font-medium text-[#17202A] mb-1">
              Source table
            </label>
            <select
              id="dash-dataset"
              value={selectedDatasetId || datasets[0]?.id}
              onChange={(e) => setSelectedDatasetId(e.target.value)}
              className="w-full rounded-[8px] border border-[#E4E7EC] px-3 py-2 text-sm bg-white"
            >
              {datasets.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name} ({d.row_count} rows)
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="dash-domain" className="block text-xs font-medium text-[#17202A] mb-1">
              Domain template
            </label>
            <select
              id="dash-domain"
              value={domainOverride}
              onChange={(e) => setDomainOverride(e.target.value as DomainName | "")}
              className="w-full rounded-[8px] border border-[#E4E7EC] px-3 py-2 text-sm bg-white"
            >
              <option value="">Auto-detect from schema</option>
              <option value="software_pm">Software / IT Project Management</option>
              <option value="sales">Sales</option>
              <option value="operations">Operations</option>
              <option value="generic">Generic</option>
            </select>
          </div>
        </div>

        {error && (
          <p className="text-sm text-[#C0392B]" role="alert">
            {error}
          </p>
        )}

        <button
          type="button"
          disabled={busy}
          onClick={() => void handleGenerate()}
          className="rounded-[8px] bg-[#315EFB] hover:bg-[#244DE0] px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
        >
          {busy ? "Generating..." : "Generate dashboard"}
        </button>
      </section>
    );
  }

  const dateFacet = dashboard.facets.find((f) => f.data_type === "date");
  const categoryFacets = dashboard.facets.filter((f) => f.data_type !== "date").slice(0, 3);

  return (
    <div className="space-y-5">
      <div className="rounded-[12px] bg-[#FFFFFF] border border-[#E4E7EC] p-4 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-lg font-semibold text-[#17202A]">{dashboard.title}</h2>
            <span className="rounded-full bg-[#315EFB]/10 text-[#315EFB] px-2.5 py-0.5 text-xs font-medium">
              {DOMAIN_LABELS[dashboard.domain as DomainName] ?? dashboard.domain} (
              {Math.round(dashboard.domain_confidence * 100)}%)
            </span>
          </div>
          <p className="text-xs text-[#667085] tabular-nums">
            Showing {dashboard.active_row_count} of {dashboard.total_row_count} active rows •
            Updated {formatUtcToLocal(dashboard.updated_at)} • Engine: {dashboard.ai_provider}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Override dashboard domain"
            value={dashboard.domain}
            disabled={busy}
            onChange={(e) => void handleGenerate(e.target.value as DomainName)}
            className="rounded-[8px] border border-[#E4E7EC] px-3 py-1.5 text-xs bg-white"
          >
            <option value="software_pm">Software / IT PM</option>
            <option value="sales">Sales</option>
            <option value="operations">Operations</option>
            <option value="generic">Generic</option>
          </select>
          <button
            type="button"
            disabled={busy}
            onClick={() => void handleGenerate()}
            className="rounded-[8px] border border-[#E4E7EC] px-3 py-1.5 text-xs font-medium text-[#17202A] hover:bg-[#F7F8FA]"
          >
            Regenerate
          </button>
          <button
            type="button"
            onClick={onOpenPresentation}
            className="rounded-[8px] bg-[#315EFB] hover:bg-[#244DE0] px-3 py-1.5 text-xs font-medium text-white"
          >
            Presentation mode
          </button>
        </div>
      </div>

      {dashboard.warnings.length > 0 && (
        <div
          role="status"
          className="rounded-[8px] border border-[#B7791F]/30 bg-[#B7791F]/10 px-4 py-2.5 text-xs text-[#B7791F] space-y-1"
        >
          {dashboard.warnings.map((w, i) => (
            <p key={i}>! {w}</p>
          ))}
        </div>
      )}

      {error && (
        <p
          role="alert"
          className="rounded-[8px] border border-[#C0392B]/30 bg-[#C0392B]/10 px-4 py-2 text-sm text-[#C0392B]"
        >
          {error}
        </p>
      )}

      {(categoryFacets.length > 0 || dateFacet) && (
        <div className="rounded-[12px] bg-[#FFFFFF] border border-[#E4E7EC] p-4 flex flex-wrap items-end gap-4">
          {categoryFacets.map((facet) => (
            <div key={facet.field}>
              <label
                htmlFor={`filter-${facet.field}`}
                className="block text-[11px] font-medium text-[#667085] mb-1"
              >
                {facet.field}
              </label>
              <select
                id={`filter-${facet.field}`}
                disabled={busy}
                value={dashboard.applied_filters.dimension_filters[facet.field] ?? ""}
                onChange={(e) => {
                  const nextDim = {
                    ...dashboard.applied_filters.dimension_filters,
                    [facet.field]: e.target.value,
                  };
                  void handleFilterChange({
                    ...dashboard.applied_filters,
                    dimension_filters: nextDim,
                  });
                }}
                className="rounded-[8px] border border-[#E4E7EC] px-2.5 py-1.5 text-xs bg-white"
              >
                <option value="">All</option>
                {facet.values.map((v) => (
                  <option key={v} value={v}>
                    {v}
                  </option>
                ))}
              </select>
            </div>
          ))}

          {dateFacet && (
            <>
              <div>
                <label
                  htmlFor="filter-date-from"
                  className="block text-[11px] font-medium text-[#667085] mb-1"
                >
                  From ({dateFacet.field})
                </label>
                <input
                  id="filter-date-from"
                  type="date"
                  disabled={busy}
                  value={dashboard.applied_filters.date_from ?? ""}
                  onChange={(e) =>
                    void handleFilterChange({
                      ...dashboard.applied_filters,
                      date_field: dateFacet.field,
                      date_from: e.target.value || null,
                    })
                  }
                  className="rounded-[8px] border border-[#E4E7EC] px-2.5 py-1.5 text-xs bg-white"
                />
              </div>
              <div>
                <label
                  htmlFor="filter-date-to"
                  className="block text-[11px] font-medium text-[#667085] mb-1"
                >
                  To ({dateFacet.field})
                </label>
                <input
                  id="filter-date-to"
                  type="date"
                  disabled={busy}
                  value={dashboard.applied_filters.date_to ?? ""}
                  onChange={(e) =>
                    void handleFilterChange({
                      ...dashboard.applied_filters,
                      date_field: dateFacet.field,
                      date_to: e.target.value || null,
                    })
                  }
                  className="rounded-[8px] border border-[#E4E7EC] px-2.5 py-1.5 text-xs bg-white"
                />
              </div>
            </>
          )}

          <button
            type="button"
            disabled={busy}
            onClick={() =>
              void handleFilterChange({
                dimension_filters: {},
                date_field: null,
                date_from: null,
                date_to: null,
              })
            }
            className="rounded-[8px] border border-[#E4E7EC] px-3 py-1.5 text-xs font-medium text-[#667085] hover:text-[#17202A]"
          >
            Reset filters
          </button>
        </div>
      )}

      <section aria-label="Key metrics" className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {dashboard.kpis.map((kpi) => (
          <div
            key={kpi.id}
            className="rounded-[12px] bg-[#FFFFFF] border border-[#E4E7EC] p-4 space-y-2"
          >
            <p className="text-xs font-medium text-[#667085]">{kpi.name}</p>
            <p className="text-2xl font-semibold text-[#17202A] tabular-nums">
              {kpi.formatted_value}
            </p>
            <button
              type="button"
              onClick={() => setExpandedKpiId(expandedKpiId === kpi.id ? null : kpi.id)}
              className="text-[11px] font-medium text-[#315EFB] hover:underline"
            >
              {expandedKpiId === kpi.id ? "Hide formula" : "Formula & source"}
            </button>
            {expandedKpiId === kpi.id && (
              <div className="pt-1 text-[11px] text-[#667085] border-t border-[#E4E7EC] space-y-0.5">
                <p>{kpi.definition}</p>
                <p>
                  Fields: {kpi.source_fields.join(", ")} ({kpi.row_count_used} rows)
                </p>
              </div>
            )}
          </div>
        ))}
      </section>

      <section aria-label="Charts" className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {dashboard.charts.map((chart) => (
          <ChartCard
            key={chart.id}
            chart={chart}
            onChangeType={(id, type) => void handleChangeChartType(id, type)}
            onRemove={(id) => void handleRemoveWidget(id)}
          />
        ))}
      </section>

      <section className="rounded-[12px] bg-[#FFFFFF] border border-[#E4E7EC] p-4 space-y-1">
        <h3 className="text-sm font-semibold text-[#17202A]">Key observations (source-grounded)</h3>
        <p className="text-sm text-[#667085]">{dashboard.summary_text}</p>
      </section>
    </div>
  );
}
