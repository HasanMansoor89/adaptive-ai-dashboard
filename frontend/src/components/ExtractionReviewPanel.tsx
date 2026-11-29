"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import type {
  DatasetDetail,
  DatasetSummary,
  FieldDataType,
  QualityIssue,
} from "@/lib/types";

interface ExtractionReviewPanelProps {
  datasets: DatasetSummary[];
  selectedDataset: DatasetDetail | null;
  loadingDetail: boolean;
  onSelectDataset: (datasetId: string) => void;
  onDatasetUpdated: (updated: DatasetDetail) => void;
}

const DATA_TYPES: FieldDataType[] = [
  "string",
  "number",
  "date",
  "boolean",
  "status",
  "identifier",
];

export function ExtractionReviewPanel({
  datasets,
  selectedDataset,
  loadingDetail,
  onSelectDataset,
  onDatasetUpdated,
}: ExtractionReviewPanelProps) {
  const [viewMode, setViewMode] = useState<"normalized" | "raw">("normalized");
  const [highlightedIssueId, setHighlightedIssueId] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [editingCell, setEditingCell] = useState<{
    rowIndex: number;
    columnKey: string;
    value: string;
  } | null>(null);

  if (datasets.length === 0) {
    return (
      <section className="rounded-[12px] bg-[#FFFFFF] border border-[#E4E7EC] p-8 text-center space-y-2">
        <h2 className="text-base font-semibold text-[#17202A]">No extracted tables yet</h2>
        <p className="text-sm text-[#667085]">
          Upload a .csv or .xlsx file in Overview or Files &amp; Data to inspect extracted tables
          and quality flags.
        </p>
      </section>
    );
  }

  const activeIssue: QualityIssue | undefined = selectedDataset?.quality_issues.find(
    (q) => q.id === highlightedIssueId
  );

  async function applyPatch(body: Parameters<typeof api.patchDatasetMappings>[1]) {
    if (!selectedDataset) return;
    setSaving(true);
    setActionError(null);
    try {
      const updated = await api.patchDatasetMappings(selectedDataset.id, body);
      onDatasetUpdated(updated);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to save changes.");
    } finally {
      setSaving(false);
    }
  }

  const openIssues =
    selectedDataset?.quality_issues.filter((q) => q.resolution === "open") ?? [];

  return (
    <div className="space-y-4">
      {selectedDataset && (
        <div className="rounded-[12px] bg-[#FFFFFF] border border-[#E4E7EC] px-4 py-3 flex flex-wrap items-center justify-between gap-3 text-sm">
          <div className="flex flex-wrap items-center gap-4 tabular-nums">
            <span>
              <strong className="text-[#17202A]">{datasets.length}</strong>{" "}
              <span className="text-[#667085]">extracted table(s)</span>
            </span>
            <span>
              <strong className="text-[#17202A]">{selectedDataset.row_count}</strong>{" "}
              <span className="text-[#667085]">rows</span>
            </span>
            <span>
              <strong
                className={openIssues.length > 0 ? "text-[#B7791F]" : "text-[#16845B]"}
              >
                {openIssues.length}
              </strong>{" "}
              <span className="text-[#667085]">open warning(s)</span>
            </span>
          </div>

          <div className="flex items-center gap-2">
            <span
              className={`px-2.5 py-0.5 rounded-full text-xs font-medium border ${
                selectedDataset.mappings_confirmed
                  ? "bg-[#16845B]/10 text-[#16845B] border-[#16845B]/25"
                  : "bg-[#B7791F]/10 text-[#B7791F] border-[#B7791F]/25"
              }`}
            >
              {selectedDataset.mappings_confirmed
                ? "✓ Mappings confirmed"
                : "! Confirmation needed"}
            </span>
            {!selectedDataset.mappings_confirmed && (
              <button
                type="button"
                disabled={saving}
                onClick={() => void applyPatch({ confirm_mappings: true })}
                className="rounded-[8px] bg-[#315EFB] hover:bg-[#244DE0] px-3 py-1.5 text-xs font-medium text-white disabled:opacity-50"
              >
                Confirm mappings
              </button>
            )}
          </div>
        </div>
      )}

      {actionError && (
        <p
          role="alert"
          className="rounded-[8px] border border-[#C0392B]/30 bg-[#C0392B]/10 px-4 py-2 text-sm text-[#C0392B]"
        >
          {actionError}
        </p>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
        <aside className="lg:col-span-3 rounded-[12px] bg-[#FFFFFF] border border-[#E4E7EC] p-3 space-y-2">
          <h3 className="text-xs font-semibold uppercase tracking-wide text-[#667085] px-2">
            Source tables
          </h3>
          <ul className="space-y-1">
            {datasets.map((ds) => {
              const active = ds.id === selectedDataset?.id;
              return (
                <li key={ds.id}>
                  <button
                    type="button"
                    onClick={() => onSelectDataset(ds.id)}
                    className={`w-full text-left px-3 py-2 rounded-[8px] text-sm transition-colors ${
                      active
                        ? "bg-[#315EFB]/10 text-[#315EFB] font-medium"
                        : "hover:bg-[#F7F8FA] text-[#17202A]"
                    }`}
                  >
                    <p className="truncate">{ds.name}</p>
                    <p className="text-xs text-[#667085] tabular-nums">
                      {ds.row_count} rows • {ds.open_warnings_count} warnings
                    </p>
                  </button>
                </li>
              );
            })}
          </ul>
        </aside>

        <section className="lg:col-span-5 rounded-[12px] bg-[#FFFFFF] border border-[#E4E7EC] overflow-hidden">
          {loadingDetail || !selectedDataset ? (
            <div className="p-8 text-sm text-[#667085]">Loading extracted table...</div>
          ) : (
            <>
              <div className="px-4 py-3 border-b border-[#E4E7EC] flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h3 className="text-sm font-semibold text-[#17202A]">
                    {selectedDataset.source_filename} ({selectedDataset.sheet_name})
                  </h3>
                  <p className="text-xs text-[#667085]">
                    {viewMode === "raw"
                      ? "Raw values are immutable."
                      : "Normalized values (click any cell to edit)."}
                  </p>
                </div>

                <div className="inline-flex rounded-[8px] bg-[#F7F8FA] p-0.5 border border-[#E4E7EC]">
                  <button
                    type="button"
                    onClick={() => setViewMode("normalized")}
                    className={`px-2.5 py-1 rounded-[6px] text-xs font-medium ${
                      viewMode === "normalized" ? "bg-white text-[#17202A]" : "text-[#667085]"
                    }`}
                  >
                    Normalized
                  </button>
                  <button
                    type="button"
                    onClick={() => setViewMode("raw")}
                    className={`px-2.5 py-1 rounded-[6px] text-xs font-medium ${
                      viewMode === "raw" ? "bg-white text-[#17202A]" : "text-[#667085]"
                    }`}
                  >
                    Raw (Read-only)
                  </button>
                </div>
              </div>

              <div className="overflow-x-auto max-h-[460px]">
                <table className="w-full text-left text-xs border-collapse">
                  <thead className="sticky top-0 bg-[#F7F8FA] border-b border-[#E4E7EC] text-[#667085]">
                    <tr>
                      <th className="py-2 px-3 font-medium">Row</th>
                      {viewMode === "raw"
                        ? selectedDataset.raw_columns.map((col) => (
                            <th key={col} className="py-2 px-3 font-medium whitespace-nowrap">
                              {col}
                            </th>
                          ))
                        : selectedDataset.mappings.map((m) => (
                            <th key={m.id} className="py-2 px-3 font-medium whitespace-nowrap">
                              <div>{m.canonical_field}</div>
                              <div className="text-[10px] text-[#667085] font-normal">
                                {m.data_type}
                              </div>
                            </th>
                          ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E4E7EC]">
                    {(viewMode === "raw"
                      ? selectedDataset.raw_rows
                      : selectedDataset.normalized_rows
                    )
                      .slice(0, 100)
                      .map((row) => {
                        const rowIndex = Number(row._row_index ?? 0);
                        const isExcluded = Boolean(row._excluded);
                        const rowHighlighted = activeIssue?.row_index === rowIndex;
                        return (
                          <tr
                            key={rowIndex}
                            className={`${isExcluded ? "opacity-50 bg-[#F7F8FA]" : ""} ${
                              rowHighlighted ? "bg-[#B7791F]/15" : ""
                            }`}
                          >
                            <td className="py-2 px-3 tabular-nums text-[#667085] whitespace-nowrap">
                              {rowIndex}
                              {isExcluded ? " (excl.)" : ""}
                            </td>
                            {viewMode === "raw"
                              ? selectedDataset.raw_columns.map((col) => (
                                  <td key={col} className="py-2 px-3 whitespace-nowrap">
                                    {row[col] === null || row[col] === undefined ? (
                                      <span className="text-[#B7791F]">—</span>
                                    ) : (
                                      String(row[col])
                                    )}
                                  </td>
                                ))
                              : selectedDataset.mappings.map((m) => {
                                  const cellVal = row[m.canonical_field];
                                  const isCellEditing =
                                    editingCell?.rowIndex === rowIndex &&
                                    editingCell?.columnKey === m.canonical_field;
                                  const cellFlagged =
                                    activeIssue?.row_index === rowIndex &&
                                    activeIssue?.column_name === m.source_field;
                                  return (
                                    <td
                                      key={m.id}
                                      className={`py-2 px-3 whitespace-nowrap ${
                                        cellFlagged ? "ring-2 ring-[#B7791F] bg-[#B7791F]/10" : ""
                                      }`}
                                    >
                                      {isCellEditing ? (
                                        <form
                                          onSubmit={(e) => {
                                            e.preventDefault();
                                            void applyPatch({
                                              cell_overrides: [
                                                {
                                                  row_index: rowIndex,
                                                  column_key: m.canonical_field,
                                                  value: editingCell.value,
                                                },
                                              ],
                                            }).then(() => setEditingCell(null));
                                          }}
                                          className="flex items-center gap-1"
                                        >
                                          <input
                                            type="text"
                                            value={editingCell.value}
                                            onChange={(e) =>
                                              setEditingCell({
                                                ...editingCell,
                                                value: e.target.value,
                                              })
                                            }
                                            className="w-24 rounded border border-[#315EFB] px-1.5 py-0.5 text-xs"
                                            autoFocus
                                          />
                                          <button
                                            type="submit"
                                            className="text-[#315EFB] font-medium"
                                          >
                                            Save
                                          </button>
                                        </form>
                                      ) : (
                                        <button
                                          type="button"
                                          onClick={() =>
                                            setEditingCell({
                                              rowIndex,
                                              columnKey: m.canonical_field,
                                              value:
                                                cellVal === null || cellVal === undefined
                                                  ? ""
                                                  : String(cellVal),
                                            })
                                          }
                                          className="text-left hover:underline"
                                          title="Click to edit normalized cell"
                                        >
                                          {cellVal === null || cellVal === undefined ? (
                                            <span className="text-[#B7791F]">—</span>
                                          ) : (
                                            String(cellVal)
                                          )}
                                        </button>
                                      )}
                                    </td>
                                  );
                                })}
                          </tr>
                        );
                      })}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </section>

        <aside className="lg:col-span-4 space-y-4">
          {selectedDataset && (
            <>
              <div className="rounded-[12px] bg-[#FFFFFF] border border-[#E4E7EC] p-4 space-y-3">
                <h3 className="text-sm font-semibold text-[#17202A]">Schema &amp; mappings</h3>
                <div className="space-y-2 max-h-64 overflow-y-auto pr-1">
                  {selectedDataset.mappings.map((m) => (
                    <div
                      key={m.id}
                      className="rounded-[8px] border border-[#E4E7EC] p-2.5 space-y-1.5"
                    >
                      <div className="flex items-center justify-between gap-2 text-xs">
                        <span className="font-medium text-[#17202A] truncate">
                          {m.source_field}
                        </span>
                        <span className="text-[#667085] tabular-nums">
                          {m.user_overridden
                            ? "Edited"
                            : `Conf: ${Math.round(m.confidence * 100)}%`}
                        </span>
                      </div>
                      <div className="grid grid-cols-2 gap-2">
                        <input
                          type="text"
                          defaultValue={m.canonical_field}
                          aria-label={`Canonical field name for ${m.source_field}`}
                          onBlur={(e) => {
                            const val = e.target.value.trim();
                            if (val && val !== m.canonical_field) {
                              void applyPatch({
                                mappings: [{ mapping_id: m.id, canonical_field: val }],
                              });
                            }
                          }}
                          className="rounded-[6px] border border-[#E4E7EC] px-2 py-1 text-xs"
                        />
                        <select
                          value={m.data_type}
                          aria-label={`Data type for ${m.source_field}`}
                          disabled={saving}
                          onChange={(e) =>
                            void applyPatch({
                              mappings: [
                                {
                                  mapping_id: m.id,
                                  data_type: e.target.value as FieldDataType,
                                },
                              ],
                            })
                          }
                          className="rounded-[6px] border border-[#E4E7EC] px-2 py-1 text-xs bg-white"
                        >
                          {DATA_TYPES.map((t) => (
                            <option key={t} value={t}>
                              {t}
                            </option>
                          ))}
                        </select>
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              <div className="rounded-[12px] bg-[#FFFFFF] border border-[#E4E7EC] p-4 space-y-3">
                <h3 className="text-sm font-semibold text-[#17202A]">
                  Data quality warnings ({selectedDataset.quality_issues.length})
                </h3>
                {selectedDataset.quality_issues.length === 0 ? (
                  <p className="text-xs text-[#16845B]">No data quality issues detected.</p>
                ) : (
                  <ul className="space-y-2 max-h-64 overflow-y-auto pr-1">
                    {selectedDataset.quality_issues.map((issue) => (
                      <li
                        key={issue.id}
                        className={`rounded-[8px] border p-2.5 text-xs space-y-1.5 ${
                          highlightedIssueId === issue.id
                            ? "border-[#B7791F] bg-[#B7791F]/5"
                            : "border-[#E4E7EC]"
                        }`}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <button
                            type="button"
                            onClick={() => setHighlightedIssueId(issue.id)}
                            className="font-medium text-left text-[#17202A] hover:text-[#315EFB]"
                          >
                            {issue.source_location}
                          </button>
                          <span className="text-[11px] uppercase text-[#667085]">
                            {issue.resolution}
                          </span>
                        </div>
                        <p className="text-[#667085]">{issue.description}</p>
                        {issue.resolution === "open" && (
                          <div className="flex items-center gap-2 pt-1">
                            {issue.suggested_value && (
                              <button
                                type="button"
                                disabled={saving}
                                onClick={() =>
                                  void applyPatch({
                                    issue_resolutions: [
                                      { issue_id: issue.id, resolution: "accepted" },
                                    ],
                                  })
                                }
                                className="rounded bg-[#16845B] px-2 py-0.5 text-[11px] font-medium text-white"
                              >
                                Accept fix
                              </button>
                            )}
                            <button
                              type="button"
                              disabled={saving}
                              onClick={() =>
                                void applyPatch({
                                  issue_resolutions: [
                                    { issue_id: issue.id, resolution: "dismissed" },
                                  ],
                                })
                              }
                              className="rounded border border-[#E4E7EC] px-2 py-0.5 text-[11px] font-medium text-[#667085]"
                            >
                              Dismiss
                            </button>
                          </div>
                        )}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </>
          )}
        </aside>
      </div>
    </div>
  );
}
