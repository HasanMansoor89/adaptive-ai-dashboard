"use client";

import {
  Download,
  Eye,
  FileSpreadsheet,
  FileText,
  Layers,
  TableProperties,
} from "lucide-react";
import { useState } from "react";
import { EmailReviewPanel } from "@/components/EmailReviewPanel";
import { api, buildDownloadHref, formatUtcToLocal } from "@/lib/api";
import type {
  DashboardView,
  DatasetDetail,
  DatasetSummary,
  EmailDelivery,
  ExcelExportPreview,
  ExportRecord,
  GmailIntegrationStatus,
  ReportSection,
} from "@/lib/types";

interface ReportsExportsPanelProps {
  projectId: string;
  projectName: string;
  datasets: DatasetSummary[];
  selectedDataset: DatasetDetail | null;
  dashboard: DashboardView | null;
  exportsList: ExportRecord[];
  gmailStatus: GmailIntegrationStatus | null;
  deliveries: EmailDelivery[];
  onExportCreated: (record: ExportRecord) => void;
  onGmailStatusChanged: (next: GmailIntegrationStatus) => void;
  onDeliveryChanged: (delivery: EmailDelivery) => void;
}

const ALL_SECTIONS: Array<{ id: ReportSection; label: string }> = [
  { id: "overview", label: "Executive overview" },
  { id: "kpis", label: "KPI summary" },
  { id: "charts", label: "Chart breakdowns" },
  { id: "data_notes", label: "Data quality & freshness notes" },
];

export function ReportsExportsPanel({
  projectId,
  projectName,
  datasets,
  selectedDataset,
  dashboard,
  exportsList,
  gmailStatus,
  deliveries,
  onExportCreated,
  onGmailStatusChanged,
  onDeliveryChanged,
}: ReportsExportsPanelProps) {
  const [selectedIds, setSelectedIds] = useState<string[]>(
    datasets.length > 0 ? [datasets[0].id] : []
  );
  const [segmentBy, setSegmentBy] = useState<string>("");
  const [preview, setPreview] = useState<ExcelExportPreview | null>(null);

  const [reportingPeriod, setReportingPeriod] = useState("Current reporting period");
  const [sections, setSections] = useState<ReportSection[]>([
    "overview",
    "kpis",
    "charts",
    "data_notes",
  ]);
  const [customSummary, setCustomSummary] = useState("");
  const [showPdfPreview, setShowPdfPreview] = useState(false);

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const datasetIdSet = new Set(datasets.map((d) => d.id));
  const validSelectedIds = selectedIds.filter((id) => datasetIdSet.has(id));
  const effectiveIds =
    validSelectedIds.length > 0 ? validSelectedIds : datasets.slice(0, 1).map((d) => d.id);

  const selectedExportDatasets = datasets.filter((d) => effectiveIds.includes(d.id));
  const resolvedFieldLists = selectedExportDatasets.map((ds) => {
    const srcMappings =
      ds.mappings && ds.mappings.length > 0
        ? ds.mappings
        : selectedDataset?.id === ds.id
          ? selectedDataset.mappings
          : [];
    return srcMappings.map((m) => m.canonical_field);
  });
  const availableFields =
    resolvedFieldLists.length === 0
      ? []
      : resolvedFieldLists.length === 1
        ? resolvedFieldLists[0]
        : resolvedFieldLists[0].filter((f) =>
            resolvedFieldLists.slice(1).every((other) => other.includes(f))
          );
  const effectiveSegmentBy = availableFields.includes(segmentBy) ? segmentBy : "";

  async function handlePreviewExcel() {
    if (effectiveIds.length === 0) return;
    setBusy(true);
    setError(null);
    try {
      const res = await api.previewExcelExport(projectId, {
        dataset_ids: effectiveIds,
        segment_by: effectiveSegmentBy || null,
      });
      setPreview(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to preview workbook.");
    } finally {
      setBusy(false);
    }
  }

  async function handleGenerateExcel() {
    if (effectiveIds.length === 0) return;
    setBusy(true);
    setError(null);
    try {
      const created = await api.createExcelExport(projectId, {
        dataset_ids: effectiveIds,
        segment_by: effectiveSegmentBy || null,
      });
      onExportCreated(created);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to generate Excel export.");
    } finally {
      setBusy(false);
    }
  }

  async function handleGeneratePdf() {
    if (!dashboard || sections.length === 0) return;
    setBusy(true);
    setError(null);
    try {
      const created = await api.createPdfReport(projectId, {
        reporting_period: reportingPeriod.trim() || "Current reporting period",
        sections,
        custom_summary: customSummary.trim() || undefined,
        filters: dashboard.applied_filters,
      });
      onExportCreated(created);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to generate PDF report.");
    } finally {
      setBusy(false);
    }
  }

  function toggleDataset(id: string) {
    setPreview(null);
    setSelectedIds((prev) => {
      const cleanPrev = prev.filter((item) => datasetIdSet.has(item));
      return cleanPrev.includes(id)
        ? cleanPrev.filter((item) => item !== id)
        : [...cleanPrev, id];
    });
  }

  function toggleSection(section: ReportSection) {
    setSections((prev) =>
      prev.includes(section) ? prev.filter((s) => s !== section) : [...prev, section]
    );
  }

  return (
    <div className="space-y-6">
      {error && (
        <p
          role="alert"
          className="rounded-[8px] border border-[#C0392B]/30 bg-[#C0392B]/10 px-4 py-2.5 text-sm text-[#C0392B]"
        >
          {error}
        </p>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <section className="surface-card p-5 space-y-4">
          <div className="flex items-start gap-2.5">
            <span className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-[8px] bg-[#16845B]/10 text-[#16845B]">
              <FileSpreadsheet className="h-4 w-4" />
            </span>
            <div>
              <h2 className="text-base font-semibold text-[#17202A]">Aligned Excel export (.xlsx)</h2>
              <p className="text-xs text-[#667085] mt-0.5">
                Deterministic workbook with <code>Master</code>, segmented tabs,{" "}
                <code>Data Dictionary</code>, and <code>Processing Notes</code>.
              </p>
            </div>
          </div>

          {datasets.length === 0 ? (
            <p className="text-sm text-[#667085]">
              Upload and extract at least one dataset to export an aligned workbook.
            </p>
          ) : (
            <div className="space-y-4">
              <div className="rounded-[8px] border border-[#E4E7EC] p-3 space-y-2">
                <p className="text-xs font-semibold text-[#17202A]">
                  Step 1 • Select source table(s)
                </p>
                <div className="space-y-1.5">
                  {datasets.map((ds) => (
                    <label key={ds.id} className="flex items-center gap-2 text-xs text-[#17202A]">
                      <input
                        type="checkbox"
                        checked={effectiveIds.includes(ds.id)}
                        onChange={() => toggleDataset(ds.id)}
                      />
                      <span className="truncate">{ds.name}</span>
                      <span className="text-[#667085] tabular-nums">({ds.row_count} rows)</span>
                    </label>
                  ))}
                </div>
              </div>

              <div className="rounded-[8px] border border-[#E4E7EC] p-3 space-y-2">
                <label
                  htmlFor="export-segment-by"
                  className="block text-xs font-semibold text-[#17202A]"
                >
                  Step 2 • Segment sheets by field (optional)
                </label>
                <select
                  id="export-segment-by"
                  value={effectiveSegmentBy}
                  onChange={(e) => {
                    setPreview(null);
                    setSegmentBy(e.target.value);
                  }}
                  className="w-full rounded-[8px] border border-[#E4E7EC] px-3 py-2 text-xs bg-white"
                >
                  <option value="">No segmentation (Master + Dictionary + Notes only)</option>
                  {availableFields.map((f) => (
                    <option key={f} value={f}>
                      {f}
                    </option>
                  ))}
                </select>
              </div>

              <div className="rounded-[8px] border border-[#E4E7EC] p-3 space-y-3">
                <p className="text-xs font-semibold text-[#17202A]">
                  Step 3 • Preview sheet structure &amp; generate
                </p>
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void handlePreviewExcel()}
                    className="inline-flex items-center gap-1.5 rounded-[8px] border border-[#E4E7EC] px-3 py-2 text-xs font-medium text-[#17202A] hover:bg-[#F7F8FA]"
                  >
                    <TableProperties className="h-3.5 w-3.5" />
                    <span>Preview sheets</span>
                  </button>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void handleGenerateExcel()}
                    className="inline-flex items-center gap-1.5 rounded-[8px] bg-[#667085] hover:bg-[#475467] px-4 py-2 text-xs font-medium text-white disabled:opacity-50"
                  >
                    <FileSpreadsheet className="h-3.5 w-3.5" />
                    <span>{busy ? "Generating..." : "Generate .xlsx"}</span>
                  </button>
                </div>

                {preview && (
                  <div className="rounded-[8px] bg-[#F7F8FA] border border-[#E4E7EC] p-3 text-xs space-y-2">
                    <p className="font-medium text-[#17202A] tabular-nums">
                      {preview.total_active_rows} active row(s) • {preview.excluded_rows} excluded
                      row(s)
                    </p>
                    {preview.warnings.map((w, i) => (
                      <p key={i} className="text-[#B7791F]">
                        ! {w}
                      </p>
                    ))}
                    <div className="flex flex-wrap gap-1.5 pt-1">
                      {preview.sheets.map((s) => (
                        <span
                          key={s.sheet_name}
                          className="inline-flex items-center gap-1 rounded-[6px] border border-[#E4E7EC] bg-white px-2 py-1 text-[11px]"
                        >
                          <Layers className="h-3 w-3 text-[#16845B]" />
                          <strong className="text-[#17202A]">{s.sheet_name}</strong>
                          <span className="text-[#667085] tabular-nums">({s.row_count})</span>
                        </span>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            </div>
          )}
        </section>

        <section className="surface-card p-5 space-y-4">
          <div className="flex items-start gap-2.5">
            <span className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-[8px] bg-[#667085]/10 text-[#667085]">
              <FileText className="h-4 w-4" />
            </span>
            <div>
              <h2 className="text-base font-semibold text-[#17202A]">PDF report builder</h2>
              <p className="text-xs text-[#667085] mt-0.5">
                Generates a printable PDF snapshot matching your current dashboard values and
                filters.
              </p>
            </div>
          </div>

          {!dashboard ? (
            <p className="text-sm text-[#667085]">
              Generate a dashboard in the Dashboard tab first to build a PDF report.
            </p>
          ) : (
            <>
              <div>
                <label
                  htmlFor="report-period"
                  className="block text-xs font-medium text-[#17202A] mb-1"
                >
                  Reporting period
                </label>
                <input
                  id="report-period"
                  type="text"
                  value={reportingPeriod}
                  onChange={(e) => setReportingPeriod(e.target.value)}
                  className="w-full rounded-[8px] border border-[#E4E7EC] px-3 py-2 text-xs bg-white"
                />
              </div>

              <div className="space-y-1.5">
                <p className="text-xs font-medium text-[#17202A]">Included sections</p>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-1.5">
                  {ALL_SECTIONS.map((sec) => (
                    <label key={sec.id} className="flex items-center gap-2 text-xs text-[#17202A]">
                      <input
                        type="checkbox"
                        checked={sections.includes(sec.id)}
                        onChange={() => toggleSection(sec.id)}
                      />
                      <span>{sec.label}</span>
                    </label>
                  ))}
                </div>
              </div>

              <div>
                <label
                  htmlFor="report-summary"
                  className="block text-xs font-medium text-[#17202A] mb-1"
                >
                  Executive summary <span className="text-[#667085]">(optional override)</span>
                </label>
                <textarea
                  id="report-summary"
                  rows={3}
                  value={customSummary}
                  onChange={(e) => setCustomSummary(e.target.value)}
                  placeholder={dashboard.summary_text}
                  className="w-full rounded-[8px] border border-[#E4E7EC] px-3 py-2 text-xs bg-white"
                />
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={() => setShowPdfPreview((p) => !p)}
                  className="inline-flex items-center gap-1.5 rounded-[8px] border border-[#E4E7EC] px-3 py-2 text-xs font-medium text-[#17202A] hover:bg-[#F7F8FA]"
                >
                  <Eye className="h-3.5 w-3.5" />
                  <span>{showPdfPreview ? "Hide preview" : "Preview document"}</span>
                </button>
                <button
                  type="button"
                  disabled={busy || sections.length === 0}
                  onClick={() => void handleGeneratePdf()}
                  className="inline-flex items-center gap-1.5 rounded-[8px] bg-[#667085] hover:bg-[#475467] px-4 py-2 text-xs font-medium text-white disabled:opacity-50"
                >
                  <FileText className="h-3.5 w-3.5" />
                  <span>{busy ? "Generating..." : "Generate .pdf report"}</span>
                </button>
              </div>

              {showPdfPreview && (
                <div className="rounded-[8px] bg-[#FFFFFF] border border-[#E4E7EC] shadow-xs p-4 text-xs space-y-3">
                  <div className="border-b border-[#E4E7EC] pb-2">
                    <p className="text-sm font-semibold text-[#17202A]">{projectName}</p>
                    <p className="text-[11px] text-[#667085] tabular-nums">
                      Period: {reportingPeriod} • {dashboard.active_row_count}/
                      {dashboard.total_row_count} active rows
                    </p>
                  </div>
                  {sections.includes("overview") && (
                    <div className="space-y-0.5">
                      <p className="font-semibold text-[#17202A]">Executive Overview</p>
                      <p className="text-[#667085]">
                        {customSummary.trim() || dashboard.summary_text}
                      </p>
                    </div>
                  )}
                  {sections.includes("kpis") && (
                    <div className="space-y-1">
                      <p className="font-semibold text-[#17202A]">Key Metrics</p>
                      <div className="grid grid-cols-2 gap-1.5 tabular-nums">
                        {dashboard.kpis.map((k) => (
                          <div
                            key={k.id}
                            className="rounded border border-[#E4E7EC] bg-[#F7F8FA] px-2 py-1"
                          >
                            <span className="block text-[10px] text-[#667085]">{k.name}</span>
                            <span className="font-semibold text-[#17202A]">{k.formatted_value}</span>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                  {sections.includes("charts") && (
                    <div className="space-y-1">
                      <p className="font-semibold text-[#17202A]">Chart Summaries</p>
                      <ul className="space-y-0.5 text-[#667085]">
                        {dashboard.charts.map((c) => (
                          <li key={c.id}>
                            • <strong>{c.title}:</strong> {c.accessible_summary}
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                  {sections.includes("data_notes") && (
                    <div className="space-y-1">
                      <p className="font-semibold text-[#17202A]">
                        Data Quality &amp; Freshness Notes
                      </p>
                      <p className="text-[#667085] tabular-nums">
                        Dashboard updated: {formatUtcToLocal(dashboard.updated_at)}
                      </p>
                      {dashboard.warnings.length > 0 ? (
                        <ul className="space-y-0.5 text-[#B7791F]">
                          {dashboard.warnings.map((w, idx) => (
                            <li key={idx}>! {w}</li>
                          ))}
                        </ul>
                      ) : (
                        <p className="text-[#16845B]">
                          All {dashboard.dataset_ids.length} source dataset(s) validated and
                          confirmed.
                        </p>
                      )}
                    </div>
                  )}
                </div>
              )}
            </>
          )}
        </section>
      </div>

      <EmailReviewPanel
        projectId={projectId}
        projectName={projectName}
        gmailStatus={gmailStatus}
        exportsList={exportsList}
        deliveries={deliveries}
        onGmailStatusChanged={onGmailStatusChanged}
        onDeliveryChanged={onDeliveryChanged}
      />

      <section className="surface-card overflow-hidden">
        <div className="px-5 py-3.5 border-b border-[#E4E7EC] flex items-center justify-between">
          <h3 className="text-sm font-semibold text-[#17202A]">Generated exports &amp; reports</h3>
          <span className="text-xs text-[#667085] tabular-nums">{exportsList.length} file(s)</span>
        </div>
        {exportsList.length === 0 ? (
          <div className="p-6 text-center text-sm text-[#667085]">
            No workbooks or PDF reports generated yet.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="bg-[#F7F8FA] border-b border-[#E4E7EC] text-[#667085]">
                  <th className="py-2.5 px-4 font-medium">Filename</th>
                  <th className="py-2.5 px-4 font-medium">Type</th>
                  <th className="py-2.5 px-4 font-medium">Created</th>
                  <th className="py-2.5 px-4 font-medium text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E4E7EC]">
                {exportsList.map((exp) => {
                  const href = buildDownloadHref(exp.download_url);
                  return (
                    <tr key={exp.id} className="hover:bg-[#F7F8FA]/60">
                      <td className="py-2.5 px-4 font-medium text-[#17202A]">{exp.filename}</td>
                      <td className="py-2.5 px-4">
                        <span className="rounded bg-[#F7F8FA] border border-[#E4E7EC] px-2 py-0.5 text-[10px] font-semibold uppercase text-[#667085]">
                          {exp.output_type}
                        </span>
                      </td>
                      <td className="py-2.5 px-4 tabular-nums text-[#667085]">
                        {formatUtcToLocal(exp.created_at)}
                      </td>
                      <td className="py-2.5 px-4 text-right">
                        {href && (
                          <a
                            href={href}
                            className="inline-flex items-center gap-1 font-medium text-[#667085] hover:underline"
                          >
                            <Download className="h-3.5 w-3.5" />
                            <span>Download</span>
                          </a>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
