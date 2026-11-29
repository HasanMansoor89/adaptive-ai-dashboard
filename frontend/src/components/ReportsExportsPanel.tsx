"use client";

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

  const effectiveIds = selectedIds.length > 0 ? selectedIds : datasets.slice(0, 1).map((d) => d.id);
  const availableFields =
    selectedDataset?.mappings.map((m) => m.canonical_field) ?? [];

  async function handlePreviewExcel() {
    if (effectiveIds.length === 0) return;
    setBusy(true);
    setError(null);
    try {
      const res = await api.previewExcelExport(projectId, {
        dataset_ids: effectiveIds,
        segment_by: segmentBy || null,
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
        segment_by: segmentBy || null,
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
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    );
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
        <section className="rounded-[12px] bg-[#FFFFFF] border border-[#E4E7EC] p-5 space-y-4">
          <div>
            <h2 className="text-base font-semibold text-[#17202A]">Aligned Excel export (.xlsx)</h2>
            <p className="text-xs text-[#667085] mt-1">
              Includes <code>Master</code>, optional segmentation tabs, <code>Data Dictionary</code>
              , and <code>Processing Notes</code>.
            </p>
          </div>

          {datasets.length === 0 ? (
            <p className="text-sm text-[#667085]">
              Upload and extract at least one spreadsheet to export an aligned workbook.
            </p>
          ) : (
            <>
              <div className="space-y-2">
                <p className="text-xs font-medium text-[#17202A]">1. Select source dataset(s)</p>
                <div className="space-y-1.5">
                  {datasets.map((ds) => (
                    <label key={ds.id} className="flex items-center gap-2 text-xs text-[#17202A]">
                      <input
                        type="checkbox"
                        checked={effectiveIds.includes(ds.id)}
                        onChange={() => toggleDataset(ds.id)}
                      />
                      <span>
                        {ds.name} ({ds.row_count} rows)
                      </span>
                    </label>
                  ))}
                </div>
              </div>

              <div>
                <label
                  htmlFor="export-segment-by"
                  className="block text-xs font-medium text-[#17202A] mb-1"
                >
                  2. Optional segmentation tab field
                </label>
                <select
                  id="export-segment-by"
                  value={segmentBy}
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

              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void handlePreviewExcel()}
                  className="rounded-[8px] border border-[#E4E7EC] px-3 py-2 text-xs font-medium text-[#17202A] hover:bg-[#F7F8FA]"
                >
                  Preview sheet structure
                </button>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void handleGenerateExcel()}
                  className="rounded-[8px] bg-[#315EFB] hover:bg-[#244DE0] px-4 py-2 text-xs font-medium text-white disabled:opacity-50"
                >
                  {busy ? "Generating..." : "Generate .xlsx workbook"}
                </button>
              </div>

              {preview && (
                <div className="rounded-[8px] bg-[#F7F8FA] border border-[#E4E7EC] p-3 text-xs space-y-2">
                  <p className="font-medium text-[#17202A] tabular-nums">
                    Workbook preview: {preview.total_active_rows} active row(s),{" "}
                    {preview.excluded_rows} excluded row(s)
                  </p>
                  {preview.warnings.map((w, i) => (
                    <p key={i} className="text-[#B7791F]">
                      ! {w}
                    </p>
                  ))}
                  <ul className="space-y-1">
                    {preview.sheets.map((s) => (
                      <li key={s.sheet_name} className="flex justify-between gap-2">
                        <span className="font-medium text-[#17202A]">{s.sheet_name}</span>
                        <span className="text-[#667085] tabular-nums">{s.row_count} rows</span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </>
          )}
        </section>

        <section className="rounded-[12px] bg-[#FFFFFF] border border-[#E4E7EC] p-5 space-y-4">
          <div>
            <h2 className="text-base font-semibold text-[#17202A]">PDF report builder</h2>
            <p className="text-xs text-[#667085] mt-1">
              Generates a printable PDF matching your current dashboard values and filters.
            </p>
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
                  className="rounded-[8px] border border-[#E4E7EC] px-3 py-2 text-xs font-medium text-[#17202A] hover:bg-[#F7F8FA]"
                >
                  {showPdfPreview ? "Hide preview" : "Preview report"}
                </button>
                <button
                  type="button"
                  disabled={busy || sections.length === 0}
                  onClick={() => void handleGeneratePdf()}
                  className="rounded-[8px] bg-[#315EFB] hover:bg-[#244DE0] px-4 py-2 text-xs font-medium text-white disabled:opacity-50"
                >
                  {busy ? "Generating..." : "Generate .pdf report"}
                </button>
              </div>

              {showPdfPreview && (
                <div className="rounded-[8px] bg-[#F7F8FA] border border-[#E4E7EC] p-3 text-xs space-y-2">
                  <p className="font-semibold text-[#17202A]">
                    Preview — {dashboard.title} ({reportingPeriod})
                  </p>
                  {sections.includes("overview") && (
                    <p className="text-[#667085]">
                      {customSummary.trim() || dashboard.summary_text}
                    </p>
                  )}
                  {sections.includes("kpis") && (
                    <ul className="space-y-0.5 tabular-nums">
                      {dashboard.kpis.map((k) => (
                        <li key={k.id}>
                          • <strong>{k.name}:</strong> {k.formatted_value}
                        </li>
                      ))}
                    </ul>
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

      <section className="rounded-[12px] bg-[#FFFFFF] border border-[#E4E7EC] overflow-hidden">
        <div className="px-5 py-3 border-b border-[#E4E7EC]">
          <h3 className="text-sm font-semibold text-[#17202A]">Generated exports &amp; reports</h3>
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
                    <tr key={exp.id}>
                      <td className="py-2.5 px-4 font-medium text-[#17202A]">{exp.filename}</td>
                      <td className="py-2.5 px-4 uppercase text-[#667085]">{exp.output_type}</td>
                      <td className="py-2.5 px-4 tabular-nums text-[#667085]">
                        {formatUtcToLocal(exp.created_at)}
                      </td>
                      <td className="py-2.5 px-4 text-right">
                        {href && (
                          <a
                            href={href}
                            className="font-medium text-[#315EFB] hover:underline"
                          >
                            Download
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
