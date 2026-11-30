"use client";

import {
  Check,
  Hash,
  Layers,
  Pencil,
  Presentation,
  RefreshCw,
  Sigma,
  SlidersHorizontal,
  TrendingUp,
  X,
} from "lucide-react";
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
  onDashboardFiltered: (dash: DashboardView) => void;
  onOpenPresentation: () => void;
}

const ALL_DATASETS_VALUE = "__all__";

const DOMAIN_LABELS: Record<DomainName, string> = {
  software_pm: "Software / IT Project Management",
  sales: "Sales",
  operations: "Operations",
  generic: "Generic",
};

function KpiIcon({ aggregation }: { aggregation: string }) {
  if (aggregation === "count") return <Hash className="h-4 w-4 text-[#667085]" />;
  if (aggregation === "distinct_count") return <Layers className="h-4 w-4 text-[#667085]" />;
  if (aggregation === "avg") return <TrendingUp className="h-4 w-4 text-[#16845B]" />;
  return <Sigma className="h-4 w-4 text-[#667085]" />;
}

export function DashboardPanel({
  projectId,
  datasets,
  dashboard,
  onDashboardChanged,
  onDashboardFiltered,
  onOpenPresentation,
}: DashboardPanelProps) {
  const [selectedDatasetId, setSelectedDatasetId] = useState<string>(() => {
    if (dashboard && dashboard.dataset_ids.length > 1) return ALL_DATASETS_VALUE;
    return dashboard?.dataset_ids[0] ?? datasets[0]?.id ?? "";
  });
  const [domainOverride, setDomainOverride] = useState<DomainName | "">("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [expandedKpiId, setExpandedKpiId] = useState<string | null>(null);
  const [editingTitle, setEditingTitle] = useState(false);
  const [titleDraft, setTitleDraft] = useState("");

  const effectiveDatasetId =
    selectedDatasetId === ALL_DATASETS_VALUE && datasets.length > 1
      ? ALL_DATASETS_VALUE
      : datasets.some((d) => d.id === selectedDatasetId)
        ? selectedDatasetId
        : dashboard && dashboard.dataset_ids.length > 1 && datasets.length > 1
          ? ALL_DATASETS_VALUE
          : (datasets.find((d) => dashboard?.dataset_ids.includes(d.id))?.id ??
            datasets[0]?.id ??
            "");

  if (datasets.length === 0) {
    return (
      <section className="surface-card p-8 text-center space-y-2">
        <h2 className="text-base font-semibold text-[#17202A]">No data to visualize yet</h2>
        <p className="text-sm text-[#667085]">
          Upload a spreadsheet, PDF, or table image first, confirm mappings in Extraction Review,
          and then generate your dashboard.
        </p>
      </section>
    );
  }

  async function handleGenerate(override?: DomainName, datasetChoice?: string) {
    const chosen = datasetChoice ?? effectiveDatasetId;
    setBusy(true);
    setError(null);
    try {
      const next = await api.generateDashboard(projectId, {
        dataset_id: chosen === ALL_DATASETS_VALUE ? undefined : chosen || undefined,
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
      onDashboardFiltered(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to filter dashboard.");
    } finally {
      setBusy(false);
    }
  }

  async function handleSaveTitle() {
    if (!dashboard || !titleDraft.trim()) {
      setEditingTitle(false);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const updated = await api.patchDashboard(dashboard.id, { title: titleDraft.trim() });
      onDashboardChanged(updated);
      setEditingTitle(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to rename dashboard.");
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
      <section className="surface-card p-6 md:p-8 space-y-4">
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
              value={effectiveDatasetId}
              onChange={(e) => setSelectedDatasetId(e.target.value)}
              className="w-full rounded-[8px] border border-[#E4E7EC] px-3 py-2 text-sm bg-white"
            >
              {datasets.length > 1 && (
                <option value={ALL_DATASETS_VALUE}>
                  All eligible datasets ({datasets.length})
                </option>
              )}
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
          className="rounded-[8px] bg-[#667085] hover:bg-[#475467] px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
        >
          {busy ? "Generating..." : "Generate dashboard"}
        </button>
      </section>
    );
  }

  const dateFacet = dashboard.facets.find((f) => f.data_type === "date");
  const categoryFacets = dashboard.facets.filter((f) => f.data_type !== "date").slice(0, 3);
  const activeFilterEntries = Object.entries(dashboard.applied_filters.dimension_filters).filter(
    ([, val]) => val !== ""
  );

  return (
    <div className="space-y-5">
      <div className="surface-card p-4 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            {editingTitle ? (
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  void handleSaveTitle();
                }}
                className="flex items-center gap-1.5"
              >
                <input
                  type="text"
                  value={titleDraft}
                  onChange={(e) => setTitleDraft(e.target.value)}
                  className="rounded-[6px] border border-[#667085] px-2.5 py-1 text-sm font-semibold"
                  autoFocus
                />
                <button
                  type="submit"
                  disabled={busy}
                  className="inline-flex h-7 w-7 items-center justify-center rounded-[6px] bg-[#667085] text-white"
                  aria-label="Save dashboard title"
                >
                  <Check className="h-3.5 w-3.5" />
                </button>
                <button
                  type="button"
                  onClick={() => setEditingTitle(false)}
                  className="inline-flex h-7 w-7 items-center justify-center rounded-[6px] border border-[#E4E7EC] text-[#667085]"
                  aria-label="Cancel title edit"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </form>
            ) : (
              <>
                <h2 className="text-lg font-semibold text-[#17202A]">{dashboard.title}</h2>
                <button
                  type="button"
                  onClick={() => {
                    setTitleDraft(dashboard.title);
                    setEditingTitle(true);
                  }}
                  aria-label="Rename dashboard"
                  className="text-[#667085] hover:text-[#17202A] p-1 rounded"
                >
                  <Pencil className="h-3.5 w-3.5" />
                </button>
              </>
            )}

            <span className="rounded-full bg-[#667085]/10 text-[#667085] px-2.5 py-0.5 text-xs font-medium">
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
            aria-label="Source dataset for dashboard"
            value={effectiveDatasetId}
            disabled={busy}
            onChange={(e) => {
              const nextDs = e.target.value;
              setSelectedDatasetId(nextDs);
              void handleGenerate(undefined, nextDs);
            }}
            className="max-w-[220px] rounded-[8px] border border-[#E4E7EC] px-3 py-1.5 text-xs bg-white"
          >
            {datasets.length > 1 && (
              <option value={ALL_DATASETS_VALUE}>
                All eligible datasets ({datasets.length})
              </option>
            )}
            {datasets.map((d) => (
              <option key={d.id} value={d.id}>
                {d.name} ({d.row_count} rows)
              </option>
            ))}
          </select>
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
            className="inline-flex items-center gap-1.5 rounded-[8px] border border-[#E4E7EC] px-3 py-1.5 text-xs font-medium text-[#17202A] hover:bg-[#F7F8FA]"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            <span>Regenerate</span>
          </button>
          <button
            type="button"
            onClick={onOpenPresentation}
            className="inline-flex items-center gap-1.5 rounded-[8px] bg-[#667085] hover:bg-[#475467] px-3.5 py-1.5 text-xs font-medium text-white"
          >
            <Presentation className="h-3.5 w-3.5" />
            <span>Presentation mode</span>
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
        <div className="surface-card p-4 space-y-3">
          <div className="flex flex-wrap items-end gap-4">
            <div className="inline-flex items-center gap-1.5 text-xs font-medium text-[#667085] pb-1.5">
              <SlidersHorizontal className="h-3.5 w-3.5" />
              <span>Filters</span>
            </div>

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

            {(activeFilterEntries.length > 0 ||
              dashboard.applied_filters.date_from ||
              dashboard.applied_filters.date_to) && (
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
                Clear all
              </button>
            )}
          </div>

          {activeFilterEntries.length > 0 && (
            <div className="flex flex-wrap items-center gap-1.5 pt-1">
              {activeFilterEntries.map(([field, val]) => (
                <button
                  key={field}
                  type="button"
                  onClick={() => {
                    const nextDim = { ...dashboard.applied_filters.dimension_filters };
                    delete nextDim[field];
                    void handleFilterChange({
                      ...dashboard.applied_filters,
                      dimension_filters: nextDim,
                    });
                  }}
                  className="inline-flex items-center gap-1 rounded-full bg-[#667085]/10 text-[#667085] px-2.5 py-0.5 text-[11px] font-medium"
                >
                  <span>
                    {field}: {val}
                  </span>
                  <X className="h-3 w-3" />
                </button>
              ))}
            </div>
          )}
        </div>
      )}

      <section aria-label="Key metrics" className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {dashboard.kpis.map((kpi) => (
          <div key={kpi.id} className="surface-card p-4 space-y-2.5">
            <div className="flex items-center justify-between gap-2">
              <p className="text-xs font-medium text-[#667085] truncate">{kpi.name}</p>
              <span className="inline-flex h-7 w-7 items-center justify-center rounded-[8px] bg-[#F7F8FA] border border-[#E4E7EC]">
                <KpiIcon aggregation={kpi.aggregation} />
              </span>
            </div>

            <p className="text-2xl font-semibold text-[#17202A] tabular-nums">
              {kpi.formatted_value}
            </p>

            <div className="flex items-center justify-between text-[11px]">
              <button
                type="button"
                onClick={() => setExpandedKpiId(expandedKpiId === kpi.id ? null : kpi.id)}
                className="font-medium text-[#667085] hover:underline"
              >
                {expandedKpiId === kpi.id ? "Hide formula" : "Formula & source"}
              </button>
              <span className="text-[#667085] tabular-nums">{kpi.row_count_used} rows</span>
            </div>

            {expandedKpiId === kpi.id && (
              <div className="pt-2 text-[11px] text-[#667085] border-t border-[#E4E7EC] space-y-0.5">
                <p>{kpi.definition}</p>
                <p>Fields: {kpi.source_fields.join(", ")}</p>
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

      <section className="surface-card p-4 space-y-1">
        <h3 className="text-sm font-semibold text-[#17202A]">Key observations (source-grounded)</h3>
        <p className="text-sm text-[#667085]">{dashboard.summary_text}</p>
      </section>
    </div>
  );
}
