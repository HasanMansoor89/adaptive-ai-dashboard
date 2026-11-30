"use client";

import {
  AlertTriangle,
  CheckCircle2,
  History,
  PanelRightClose,
  PanelRightOpen,
  Search,
  Table2,
} from "lucide-react";
import { useMemo, useState } from "react";
import { api, formatUtcToLocal } from "@/lib/api";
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
  const [inspectorTab, setInspectorTab] = useState<"mappings" | "warnings" | "history">("mappings");
  const [inspectorOpen, setInspectorOpen] = useState(true);

  if (datasets.length === 0) {
    return (
      <section className="surface-card p-8 text-center space-y-2">
        <div className="mx-auto h-10 w-10 rounded-full bg-[#F7F8FA] border border-[#E4E7EC] flex items-center justify-center text-[#667085]">
          <Table2 className="h-5 w-5" />
        </div>
        <h2 className="text-base font-semibold text-[#17202A]">No extracted tables yet</h2>
        <p className="text-sm text-[#667085]">
          Upload a spreadsheet, PDF, or table image in Files &amp; Data to inspect extracted tables
          and quality flags.
        </p>
      </section>
    );
  }

  return (
    <ExtractionReviewBody
      key={selectedDataset?.id ?? "loading"}
      datasets={datasets}
      selectedDataset={selectedDataset}
      loadingDetail={loadingDetail}
      viewMode={viewMode}
      inspectorTab={inspectorTab}
      inspectorOpen={inspectorOpen}
      onChangeViewMode={setViewMode}
      onChangeInspectorTab={setInspectorTab}
      onToggleInspector={() => setInspectorOpen((o) => !o)}
      onSelectDataset={onSelectDataset}
      onDatasetUpdated={onDatasetUpdated}
    />
  );
}

const PAGE_SIZE = 100;

interface ExtractionReviewBodyProps extends ExtractionReviewPanelProps {
  viewMode: "normalized" | "raw";
  inspectorTab: "mappings" | "warnings" | "history";
  inspectorOpen: boolean;
  onChangeViewMode: (mode: "normalized" | "raw") => void;
  onChangeInspectorTab: (tab: "mappings" | "warnings" | "history") => void;
  onToggleInspector: () => void;
}

function ExtractionReviewBody({
  datasets,
  selectedDataset,
  loadingDetail,
  viewMode,
  inspectorTab,
  inspectorOpen,
  onChangeViewMode,
  onChangeInspectorTab,
  onToggleInspector,
  onSelectDataset,
  onDatasetUpdated,
}: ExtractionReviewBodyProps) {
  const [rowSearch, setRowSearch] = useState("");
  const [warningsOnly, setWarningsOnly] = useState(false);
  const [rowLimit, setRowLimit] = useState(PAGE_SIZE);

  const [highlightedIssueId, setHighlightedIssueId] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [canonicalDrafts, setCanonicalDrafts] = useState<Record<string, string>>({});
  const [editingCell, setEditingCell] = useState<{
    rowIndex: number;
    columnKey: string;
    value: string;
  } | null>(null);

  const openIssues = useMemo(
    () => selectedDataset?.quality_issues.filter((q) => q.resolution === "open") ?? [],
    [selectedDataset]
  );

  const flaggedRowSet = useMemo(() => {
    const set = new Set<number>();
    for (const issue of openIssues) {
      if (issue.row_index !== null) set.add(issue.row_index);
    }
    return set;
  }, [openIssues]);

  const flaggedCellMap = useMemo(() => {
    const map = new Map<string, QualityIssue>();
    for (const issue of openIssues) {
      if (issue.row_index !== null && issue.column_name) {
        map.set(`${issue.row_index}:${issue.column_name}`, issue);
      }
    }
    return map;
  }, [openIssues]);

  const filteredRows = useMemo(() => {
    if (!selectedDataset) return [];
    const base =
      viewMode === "raw" ? selectedDataset.raw_rows : selectedDataset.normalized_rows;
    const q = rowSearch.trim().toLowerCase();
    return base.filter((row) => {
      const rowIndex = Number(row._row_index ?? 0);
      if (warningsOnly && !flaggedRowSet.has(rowIndex)) return false;
      if (!q) return true;
      return Object.entries(row).some(
        ([key, val]) => !key.startsWith("_") && val !== null && String(val).toLowerCase().includes(q)
      );
    });
  }, [selectedDataset, viewMode, rowSearch, warningsOnly, flaggedRowSet]);

  const visibleRows = useMemo(
    () => filteredRows.slice(0, rowLimit),
    [filteredRows, rowLimit]
  );

  const activeIssue: QualityIssue | undefined = selectedDataset?.quality_issues.find(
    (q) => q.id === highlightedIssueId
  );

  async function applyPatch(
    body: Parameters<typeof api.patchDatasetMappings>[1]
  ): Promise<boolean> {
    if (!selectedDataset) return false;
    setSaving(true);
    setActionError(null);
    try {
      const updated = await api.patchDatasetMappings(selectedDataset.id, body);
      onDatasetUpdated(updated);
      return true;
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to save changes.");
      return false;
    } finally {
      setSaving(false);
    }
  }

  async function commitCanonicalRename(mappingId: string, originalValue: string) {
    const draft = canonicalDrafts[mappingId];
    if (draft === undefined) return;
    const trimmed = draft.trim();
    const clearDraft = () => {
      setCanonicalDrafts((prev) => {
        const next = { ...prev };
        delete next[mappingId];
        return next;
      });
    };

    if (!trimmed || trimmed === originalValue) {
      clearDraft();
      return;
    }
    await applyPatch({
      mappings: [{ mapping_id: mappingId, canonical_field: trimmed }],
    });
    // Always clear the draft afterward so a rejected value restores the saved server value.
    clearDraft();
  }

  function handleDatasetButtonClick(datasetId: string) {
    setRowSearch("");
    setWarningsOnly(false);
    setEditingCell(null);
    setHighlightedIssueId(null);
    setRowLimit(PAGE_SIZE);
    setCanonicalDrafts({});
    setActionError(null);
    onSelectDataset(datasetId);
  }

  return (
    <div className="space-y-4">
      <div className="surface-card px-4 py-3 flex flex-col gap-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2">
            {datasets.map((ds) => {
              const active = ds.id === selectedDataset?.id;
              return (
                <button
                  key={ds.id}
                  type="button"
                  onClick={() => handleDatasetButtonClick(ds.id)}
                  className={`inline-flex items-center gap-2 rounded-[8px] border px-3 py-1.5 text-xs font-medium transition-colors ${
                    active
                      ? "border-[#315EFB] bg-[#315EFB]/10 text-[#315EFB]"
                      : "border-[#E4E7EC] bg-[#FFFFFF] text-[#17202A] hover:bg-[#F7F8FA]"
                  }`}
                >
                  <span className="truncate max-w-[200px]">{ds.name}</span>
                  <span className="tabular-nums text-[11px] text-[#667085]">
                    {ds.row_count}r
                  </span>
                  {ds.open_warnings_count > 0 && (
                    <span className="rounded-full bg-[#B7791F]/15 text-[#B7791F] px-1.5 py-0.5 text-[10px] tabular-nums">
                      {ds.open_warnings_count}
                    </span>
                  )}
                </button>
              );
            })}
          </div>

          {selectedDataset && (
            <div className="flex flex-wrap items-center gap-2">
              <span
                className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium border ${
                  selectedDataset.mappings_confirmed
                    ? "bg-[#16845B]/10 text-[#16845B] border-[#16845B]/25"
                    : "bg-[#B7791F]/10 text-[#B7791F] border-[#B7791F]/25"
                }`}
              >
                {selectedDataset.mappings_confirmed ? (
                  <>
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    <span>Mappings confirmed</span>
                  </>
                ) : (
                  <>
                    <AlertTriangle className="h-3.5 w-3.5" />
                    <span>Confirmation needed</span>
                  </>
                )}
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

              <button
                type="button"
                onClick={onToggleInspector}
                className="inline-flex items-center gap-1.5 rounded-[8px] border border-[#E4E7EC] px-2.5 py-1.5 text-xs font-medium text-[#667085] hover:text-[#17202A]"
                title={inspectorOpen ? "Hide inspector panel" : "Show inspector panel"}
              >
                {inspectorOpen ? (
                  <>
                    <PanelRightClose className="h-3.5 w-3.5" />
                    <span className="hidden sm:inline">Hide inspector</span>
                  </>
                ) : (
                  <>
                    <PanelRightOpen className="h-3.5 w-3.5" />
                    <span className="hidden sm:inline">Show inspector</span>
                  </>
                )}
              </button>
            </div>
          )}
        </div>
      </div>

      {actionError && (
        <p
          role="alert"
          className="rounded-[8px] border border-[#C0392B]/30 bg-[#C0392B]/10 px-4 py-2 text-sm text-[#C0392B]"
        >
          {actionError}
        </p>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
        <section
          className={`${inspectorOpen ? "lg:col-span-8" : "lg:col-span-12"} surface-card overflow-hidden`}
        >
          {loadingDetail || !selectedDataset ? (
            <div className="p-8 text-sm text-[#667085]">Loading extracted table...</div>
          ) : (
            <>
              <div className="px-4 py-3 border-b border-[#E4E7EC] flex flex-wrap items-center justify-between gap-3">
                <div className="flex flex-wrap items-center gap-2 flex-1 min-w-[200px]">
                  <div className="relative flex-1 max-w-xs">
                    <Search className="h-3.5 w-3.5 text-[#667085] absolute left-2.5 top-1/2 -translate-y-1/2" />
                    <input
                      type="search"
                      value={rowSearch}
                      onChange={(e) => setRowSearch(e.target.value)}
                      placeholder="Filter rows..."
                      aria-label="Filter rows in grid"
                      className="w-full rounded-[8px] border border-[#E4E7EC] bg-[#F7F8FA] pl-8 pr-2.5 py-1.5 text-xs"
                    />
                  </div>
                  <button
                    type="button"
                    onClick={() => setWarningsOnly((w) => !w)}
                    className={`inline-flex items-center gap-1.5 rounded-[8px] border px-2.5 py-1.5 text-xs font-medium ${
                      warningsOnly
                        ? "border-[#B7791F] bg-[#B7791F]/10 text-[#B7791F]"
                        : "border-[#E4E7EC] text-[#667085] hover:text-[#17202A]"
                    }`}
                  >
                    <AlertTriangle className="h-3.5 w-3.5" />
                    <span className="tabular-nums">Warnings ({openIssues.length})</span>
                  </button>
                </div>

                <div className="inline-flex rounded-[8px] bg-[#F7F8FA] p-0.5 border border-[#E4E7EC]">
                  <button
                    type="button"
                    onClick={() => onChangeViewMode("normalized")}
                    className={`px-2.5 py-1 rounded-[6px] text-xs font-medium ${
                      viewMode === "normalized" ? "bg-white text-[#17202A] shadow-xs" : "text-[#667085]"
                    }`}
                  >
                    Normalized
                  </button>
                  <button
                    type="button"
                    onClick={() => onChangeViewMode("raw")}
                    className={`px-2.5 py-1 rounded-[6px] text-xs font-medium ${
                      viewMode === "raw" ? "bg-white text-[#17202A] shadow-xs" : "text-[#667085]"
                    }`}
                  >
                    Raw (Read-only)
                  </button>
                </div>
              </div>

              <div className="overflow-x-auto max-h-[520px]">
                <table className="w-full text-left text-xs border-collapse">
                  <thead className="sticky top-0 z-10 bg-[#F7F8FA] border-b border-[#E4E7EC] text-[#667085]">
                    <tr>
                      <th className="sticky left-0 z-20 bg-[#F7F8FA] py-2.5 px-3 font-medium border-r border-[#E4E7EC]">
                        Row
                      </th>
                      {viewMode === "raw"
                        ? selectedDataset.raw_columns.map((col) => (
                            <th key={col} className="py-2.5 px-3 font-medium whitespace-nowrap">
                              {col}
                            </th>
                          ))
                        : selectedDataset.mappings.map((m) => (
                            <th key={m.id} className="py-2 px-3 font-medium whitespace-nowrap">
                              <div className="text-[#17202A]">{m.canonical_field}</div>
                              <div className="text-[10px] text-[#667085] font-normal">
                                {m.data_type}
                              </div>
                            </th>
                          ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E4E7EC]">
                    {visibleRows.length === 0 ? (
                      <tr>
                        <td
                          colSpan={selectedDataset.mappings.length + 1}
                          className="py-8 text-center text-[#667085]"
                        >
                          No rows match the current filter.
                        </td>
                      </tr>
                    ) : (
                      visibleRows.map((row, idx) => {
                        const rowIndex = Number(row._row_index ?? 0);
                        const isExcluded = Boolean(row._excluded);
                        const rowHighlighted = activeIssue?.row_index === rowIndex;
                        return (
                          <tr
                            key={rowIndex}
                            className={`${
                              isExcluded
                                ? "opacity-50 bg-[#F7F8FA]"
                                : idx % 2 === 1
                                  ? "bg-[#F7F8FA]/40"
                                  : "bg-white"
                            } ${rowHighlighted ? "!bg-[#B7791F]/15" : ""}`}
                          >
                            <td className="sticky left-0 bg-inherit py-2 px-3 tabular-nums text-[#667085] whitespace-nowrap border-r border-[#E4E7EC]">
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
                                  const cellIssue = flaggedCellMap.get(
                                    `${rowIndex}:${m.source_field}`
                                  );
                                  const cellSelected =
                                    activeIssue?.row_index === rowIndex &&
                                    activeIssue?.column_name === m.source_field;
                                  return (
                                    <td
                                      key={m.id}
                                      className={`py-2 px-3 whitespace-nowrap ${
                                        cellSelected
                                          ? "ring-2 ring-[#B7791F] bg-[#B7791F]/10"
                                          : cellIssue
                                            ? "bg-[#B7791F]/5"
                                            : ""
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
                                            }).then((ok) => {
                                              if (ok) setEditingCell(null);
                                            });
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
                                            className="w-24 rounded border border-[#315EFB] px-1.5 py-0.5 text-xs bg-white"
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
                                          className="inline-flex items-center gap-1 text-left hover:underline"
                                          title={
                                            cellIssue
                                              ? `${cellIssue.description} (click to edit)`
                                              : "Click to edit normalized cell"
                                          }
                                        >
                                          {cellVal === null || cellVal === undefined ? (
                                            <span className="text-[#B7791F]">—</span>
                                          ) : (
                                            <span>{String(cellVal)}</span>
                                          )}
                                          {cellIssue && (
                                            <AlertTriangle
                                              aria-hidden="true"
                                              className="h-3 w-3 text-[#B7791F]"
                                            />
                                          )}
                                        </button>
                                      )}
                                    </td>
                                  );
                                })}
                          </tr>
                        );
                      })
                    )}
                  </tbody>
                </table>
              </div>
              <div className="px-4 py-2 border-t border-[#E4E7EC] bg-[#F7F8FA] flex flex-wrap items-center justify-between gap-2 text-[11px] text-[#667085] tabular-nums">
                <div className="flex flex-wrap items-center gap-2">
                  <span>
                    Showing {visibleRows.length} of {filteredRows.length} matching row(s)
                    {filteredRows.length !== selectedDataset.row_count
                      ? ` (${selectedDataset.row_count} total)`
                      : ""}
                  </span>
                  {visibleRows.length < filteredRows.length && (
                    <div className="inline-flex items-center gap-1.5">
                      <button
                        type="button"
                        onClick={() => setRowLimit((n) => n + PAGE_SIZE)}
                        className="rounded border border-[#E4E7EC] bg-white px-2 py-0.5 text-[11px] font-medium text-[#315EFB] hover:border-[#315EFB]"
                      >
                        Load {Math.min(PAGE_SIZE, filteredRows.length - visibleRows.length)} more
                      </button>
                      <button
                        type="button"
                        onClick={() => setRowLimit(filteredRows.length)}
                        className="rounded border border-[#E4E7EC] bg-white px-2 py-0.5 text-[11px] font-medium text-[#17202A] hover:bg-[#F7F8FA]"
                      >
                        Show all ({filteredRows.length})
                      </button>
                    </div>
                  )}
                </div>
                <span>
                  {viewMode === "raw"
                    ? "Read-only original extracted cells"
                    : "Click any cell to edit normalized value"}
                </span>
              </div>
            </>
          )}
        </section>

        {inspectorOpen && selectedDataset && (
          <aside className="lg:col-span-4 surface-card overflow-hidden">
            <div className="grid grid-cols-3 border-b border-[#E4E7EC] bg-[#F7F8FA] text-xs font-medium">
              <button
                type="button"
                onClick={() => onChangeInspectorTab("mappings")}
                className={`py-2.5 px-2 text-center border-b-2 ${
                  inspectorTab === "mappings"
                    ? "border-[#315EFB] text-[#315EFB] bg-white"
                    : "border-transparent text-[#667085]"
                }`}
              >
                Schema ({selectedDataset.mappings.length})
              </button>
              <button
                type="button"
                onClick={() => onChangeInspectorTab("warnings")}
                className={`py-2.5 px-2 text-center border-b-2 ${
                  inspectorTab === "warnings"
                    ? "border-[#315EFB] text-[#315EFB] bg-white"
                    : "border-transparent text-[#667085]"
                }`}
              >
                Warnings ({openIssues.length})
              </button>
              <button
                type="button"
                onClick={() => onChangeInspectorTab("history")}
                className={`py-2.5 px-2 text-center border-b-2 ${
                  inspectorTab === "history"
                    ? "border-[#315EFB] text-[#315EFB] bg-white"
                    : "border-transparent text-[#667085]"
                }`}
              >
                History ({selectedDataset.transformations.length})
              </button>
            </div>

            <div className="p-4 max-h-[500px] overflow-y-auto space-y-2.5">
              {inspectorTab === "mappings" &&
                selectedDataset.mappings.map((m) => (
                  <div
                    key={m.id}
                    className="rounded-[8px] border border-[#E4E7EC] p-2.5 space-y-1.5"
                  >
                    <div className="flex items-center justify-between gap-2 text-xs">
                      <span className="font-medium text-[#17202A] truncate">
                        {m.source_field}
                      </span>
                      <span className="text-[#667085] tabular-nums text-[11px]">
                        {m.user_overridden
                          ? "Overridden"
                          : `${Math.round(m.confidence * 100)}% conf.`}
                      </span>
                    </div>
                    <div className="grid grid-cols-2 gap-2">
                      <input
                        type="text"
                        value={canonicalDrafts[m.id] ?? m.canonical_field}
                        disabled={saving}
                        aria-label={`Canonical field name for ${m.source_field}`}
                        onChange={(e) =>
                          setCanonicalDrafts((prev) => ({ ...prev, [m.id]: e.target.value }))
                        }
                        onBlur={() => void commitCanonicalRename(m.id, m.canonical_field)}
                        onKeyDown={(e) => {
                          if (e.key === "Enter") {
                            e.currentTarget.blur();
                          } else if (e.key === "Escape") {
                            setCanonicalDrafts((prev) => {
                              const next = { ...prev };
                              delete next[m.id];
                              return next;
                            });
                            e.currentTarget.blur();
                          }
                        }}
                        className="rounded-[6px] border border-[#E4E7EC] px-2 py-1 text-xs bg-white"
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

              {inspectorTab === "warnings" &&
                (selectedDataset.quality_issues.length === 0 ? (
                  <p className="text-xs text-[#16845B] py-4 text-center">
                    No data quality issues detected.
                  </p>
                ) : (
                  selectedDataset.quality_issues.map((issue) => (
                    <div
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
                          className="font-medium text-left text-[#17202A] hover:text-[#315EFB] truncate"
                        >
                          {issue.source_location}
                        </button>
                        <span className="text-[10px] uppercase font-medium text-[#667085] shrink-0">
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
                    </div>
                  ))
                ))}

              {inspectorTab === "history" && (
                <ul className="space-y-2">
                  {selectedDataset.transformations.map((t, idx) => (
                    <li
                      key={`${t.timestamp}-${idx}`}
                      className="rounded-[8px] border border-[#E4E7EC] p-2.5 text-xs space-y-1"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="inline-flex items-center gap-1 font-medium text-[#17202A]">
                          <History className="h-3 w-3 text-[#315EFB]" />
                          <span>{t.action}</span>
                        </span>
                        <span className="text-[10px] text-[#667085] tabular-nums">
                          {formatUtcToLocal(t.timestamp)}
                        </span>
                      </div>
                      <p className="text-[#667085]">{t.details}</p>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </aside>
        )}
      </div>
    </div>
  );
}
