export type ReportingContext = "project_management" | "sales" | "operations" | "general";

export interface User {
  id: string;
  email: string;
  full_name: string;
  created_at: string;
}

export interface AuthResponse {
  user: User;
  access_token: string;
  token_type: string;
}

export interface ForgotPasswordResponse {
  message: string;
  delivery_mode: "smtp" | "dev_preview";
  dev_reset_url: string | null;
}

export interface Project {
  id: string;
  owner_id: string;
  name: string;
  description: string | null;
  reporting_context: ReportingContext | null;
  is_archived: boolean;
  file_count: number;
  created_at: string;
  updated_at: string;
}

export interface SourceFile {
  id: string;
  project_id: string;
  original_filename: string;
  extension: string;
  mime_type: string;
  size_bytes: number;
  checksum_sha256: string;
  status: string;
  error_message: string | null;
  created_at: string;
  download_url: string | null;
}

export interface BatchFileResult {
  original_filename: string;
  accepted: boolean;
  file: SourceFile | null;
  job_id: string | null;
  error: string | null;
}

export interface BatchUploadResponse {
  project_id: string;
  results: BatchFileResult[];
}

export type FieldDataType = "string" | "number" | "date" | "boolean" | "status" | "identifier";

export interface FieldMapping {
  id: string;
  source_field: string;
  canonical_field: string;
  data_type: FieldDataType;
  confidence: number;
  user_overridden: boolean;
  rationale: string;
}

export interface QualityIssue {
  id: string;
  issue_type: string;
  severity: "info" | "warning" | "error";
  row_index: number | null;
  column_name: string | null;
  source_location: string;
  description: string;
  suggested_action: string;
  suggested_value: string | null;
  resolution: "open" | "accepted" | "dismissed";
  resolved_at: string | null;
}

export interface DatasetSummary {
  id: string;
  project_id: string;
  source_file_id: string;
  source_filename: string;
  name: string;
  sheet_name: string;
  row_count: number;
  mappings_confirmed: boolean;
  open_warnings_count: number;
  mappings?: FieldMapping[];
  created_at: string;
  updated_at: string;
}

export interface DatasetDetail {
  id: string;
  project_id: string;
  source_file_id: string;
  source_filename: string;
  name: string;
  sheet_name: string;
  row_count: number;
  raw_columns: string[];
  raw_rows: Array<Record<string, unknown>>;
  normalized_rows: Array<Record<string, unknown>>;
  transformations: Array<{
    timestamp: string;
    actor: string;
    action: string;
    details: string;
  }>;
  mappings_confirmed: boolean;
  mappings: FieldMapping[];
  quality_issues: QualityIssue[];
  created_at: string;
  updated_at: string;
}

export type DomainName = "software_pm" | "sales" | "operations" | "generic";
export type ChartType =
  | "bar"
  | "line"
  | "pie"
  | "donut"
  | "stacked_bar"
  | "area"
  | "funnel"
  | "table"
  | "burndown";

export interface KpiResult {
  id: string;
  name: string;
  value: number | null;
  formatted_value: string;
  unit: string;
  aggregation: string;
  source_fields: string[];
  definition: string;
  row_count_used: number;
}

export interface ChartPoint {
  label: string;
  value: number;
  breakdown?: Record<string, number>;
}

export interface ChartResult {
  id: string;
  chart_type: ChartType;
  title: string;
  dimension: string | null;
  measure: string | null;
  aggregation: string;
  unit: string;
  source_fields: string[];
  definition: string;
  series: ChartPoint[];
  series_keys?: string[];
  table_columns: string[];
  table_rows: Array<Record<string, unknown>>;
  accessible_summary: string;
  empty_reason: string | null;
}

export interface FilterFacet {
  field: string;
  data_type: string;
  values: string[];
  min_date: string | null;
  max_date: string | null;
}

export interface DashboardQuery {
  dimension_filters: Record<string, string>;
  date_field: string | null;
  date_from: string | null;
  date_to: string | null;
}

export interface DashboardView {
  id: string;
  project_id: string;
  title: string;
  domain: string;
  domain_confidence: number;
  ai_provider: string;
  model_version: string;
  dataset_ids: string[];
  mappings_confirmed: boolean;
  warnings: string[];
  active_row_count: number;
  total_row_count: number;
  kpis: KpiResult[];
  charts: ChartResult[];
  facets: FilterFacet[];
  applied_filters: DashboardQuery;
  summary_text: string;
  summary_evidence: Array<{
    metric_name: string;
    source_fields: string[];
    computed_value: string;
  }>;
  version: number;
  created_at: string;
  updated_at: string;
}

export interface SheetPreviewItem {
  sheet_name: string;
  row_count: number;
  description: string;
}

export interface ExcelExportPreview {
  sheets: SheetPreviewItem[];
  total_active_rows: number;
  excluded_rows: number;
  warnings: string[];
}

export type ReportSection = "overview" | "kpis" | "charts" | "data_notes";

export interface ExportRecord {
  id: string;
  project_id: string;
  output_type: string;
  filename: string;
  status: string;
  parameters: Record<string, unknown>;
  download_url: string;
  created_at: string;
}

export interface GmailIntegrationStatus {
  configured: boolean;
  connected: boolean;
  connected_email: string | null;
  scopes: string[];
  redirect_uri: string;
}

export interface EmailDelivery {
  id: string;
  project_id: string;
  provider: string;
  connected_email: string;
  recipients: string[];
  subject: string;
  body: string;
  attachment_ids: string[];
  status: "draft" | "sending" | "sent" | "failed" | "unknown";
  provider_message_id: string | null;
  error_message: string | null;
  confirmed_at: string | null;
  sent_at: string | null;
  created_at: string;
  updated_at: string;
}
