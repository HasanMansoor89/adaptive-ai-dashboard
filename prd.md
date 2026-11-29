# Product Requirements Document (PRD)
## Adaptive AI Dashboard & Automated Reporting App

**Version:** 1.0  
**Status:** Completed working specification — proposed decisions require product-owner sign-off  
**Product lead / author in source draft:** Umair Hassan  
**Last updated:** 29 November 2026

---

## 1. Executive summary

Adaptive AI Dashboard is a data-to-insight workspace for project managers, team leads, and operations managers. Users upload spreadsheets, PDFs, screenshots, and photographs of tables or whiteboards. The application extracts and standardizes the data, identifies likely business context and useful metrics, and generates an editable dashboard. Users can then present the dashboard, export a cleaned multi-sheet Excel workbook, and create a PDF report. Email delivery is available after the user reviews and approves the message and recipients.

The product's central promise is:

> Upload raw operational data and receive a domain-aware dashboard, presentation-ready view, clean Excel workbook, and reviewable report without manually rebuilding the same information across multiple tools.

The application must be useful even when AI is uncertain: extracted data, inferred mappings, generated insights, and proposed charts must be reviewable and correctable before they are treated as authoritative.

## 2. Product vision and problem

### 2.1 Problem

Project managers and operational leads regularly receive inconsistent Excel/CSV files, screenshots, PDFs, and informal status updates. They spend time:
- correcting headers, dates, formats, and inconsistent labels;
- combining data from different teams or reporting periods;
- transcribing information from images;
- configuring charts and KPIs;
- rebuilding the same results in presentation slides and email reports.

This fragmented workflow creates delays, repeated effort, and avoidable reporting errors.

### 2.2 Product vision

Provide one workflow from raw files to a verified, explainable, presentation-ready report. AI should reduce setup effort, while deterministic data processing and user review protect accuracy.

### 2.3 Value proposition

**Drop raw data in → review extracted and aligned data → get a tailored dashboard → present, export, and report.**

## 3. Goals, success measures, and non-goals

### 3.1 MVP goals

1. **Multi-format ingestion:** Accept Excel, CSV, PDF, and common image formats.
2. **Adaptive analysis:** Infer likely domain, data types, dimensions, metrics, and useful chart types.
3. **Reliable data preparation:** Normalize compatible schemas, flag anomalies, and export combined and segmented workbooks.
4. **Presentation mode:** Turn dashboard sections into a full-screen narrative presentation.
5. **Report generation:** Generate a PDF/summary and provide a reviewed email workflow.
6. **User control:** Let users inspect, correct, and override AI-generated mappings, charts, and narrative.

### 3.2 Proposed measurable outcomes

These are launch targets, not claims about current performance. Establish baselines during testing.

| Measure | Proposed MVP target |
|---|---:|
| Successful ingestion of supported, valid files | ≥ 95% |
| Standard spreadsheet processing (up to 10 MB / 50,000 rows combined) | ≤ 15 seconds, excluding long-running OCR/LLM calls |
| Image/PDF extraction | Show progress; return result or actionable failure, no fixed 15-second guarantee |
| AI-generated dashboard requiring no structural correction | ≥ 80% on agreed evaluation set |
| Exported workbook opens in Excel/LibreOffice without repair | 100% on release test set |
| User can identify source for each extracted value | 100% of extracted cells/records retain provenance where technically available |
| Email sent without explicit user confirmation | 0 |

### 3.3 Non-goals for MVP

- Live, two-way ERP/SAP integrations or direct database query builders.
- Replacing a full enterprise BI platform.
- Arbitrary custom SQL or user-authored chart code.
- Fully autonomous business decisions or unsupervised sending of reports.
- Guaranteed interpretation of every handwriting style, low-quality photograph, or malformed file.
- Advanced team collaboration, approval chains, and enterprise role hierarchy (future scope).
- Native iOS and Android apps simultaneously.

## 4. Scope and proposed product decisions

The source draft leaves several launch decisions open. The following defaults make this specification implementable; the product owner should approve or change them before implementation.

| Open decision in draft | Proposed MVP decision | Rationale / note |
|---|---|---|
| Platform pair | Responsive web application first; installable PWA behavior where supported. Native mobile app deferred to a later release. | Keeps the first release focused on ingestion, analysis, exports, and presentation. This is a deliberate scope adjustment from the draft's web + mobile target. |
| Initial verticals | Software / IT project management first; Sales and Operations as secondary templates. | These map naturally to common tabular fields and reporting workflows. |
| Email provider | Gmail OAuth first. Keep an adapter boundary for Microsoft Graph later. | Avoid building multiple provider integrations at MVP launch. |
| Pricing and quotas | Configurable limits by plan; begin with conservative per-file, per-project, and monthly AI-processing limits. Do not hard-code commercial prices in the app. | Protects variable OCR/LLM costs until usage is measured. |
| Storage / retention | Private object storage with configurable retention; default deletion of temporary processing artifacts after 30 days, subject to user-visible policy and legal review. | The source requests a zero-retention option; this requires a provider and architecture that can actually honor it. |
| AI provider | Provider-agnostic interface; select one multimodal model for initial deployment after an extraction benchmark. | Avoids locking product logic to one model. |

**Important:** The web-first decision means native mobile capture is not part of MVP acceptance. On mobile browsers, users may upload or capture images using supported browser file-input behavior. A dedicated companion app can follow after validating demand.

## 5. Users and personas

### Primary: Project Manager / Team Lead
- Manages multiple workstreams.
- Receives status updates in inconsistent spreadsheets and screenshots.
- Needs weekly progress views, risks, blockers, and stakeholder reports.
- Values fast setup, traceability, and presentation mode.

### Secondary: Operations / Sector Manager
- Oversees operational activity across teams, regions, or departments.
- Needs domain-relevant KPIs without configuring a BI tool from scratch.
- Values consistent reporting and the ability to compare categories or periods.

### Additional user: Business Analyst
- Reviews source data, fixes mappings, and validates calculations.
- Needs transparent transformations, export quality, and control over metrics.

## 6. Core user journeys

### Journey A — Create a project and ingest files
1. User signs in and creates a project (name and optional description).
2. User uploads one or more supported files.
3. App validates file type, size, and safety.
4. App extracts workbook sheets, CSV rows, PDF tables/text, and image tables.
5. App displays processing status and per-file results.
6. User reviews extracted tables, warnings, and suggested column mappings.
7. User confirms or corrects mappings before dashboard generation.

**Success:** User can see what was extracted, what was changed, and what requires attention.

### Journey B — Generate and refine dashboard
1. App infers likely domain, reporting purpose, dimensions, measures, and date fields.
2. App proposes KPI cards, charts, filters, and a concise summary.
3. User reviews confidence indicators and source references.
4. User can accept, dismiss, edit, or regenerate individual widgets.
5. App saves the dashboard configuration to the project.

**Success:** A useful initial dashboard is generated without hiding uncertainty or preventing manual correction.

### Journey C — Clean and export Excel
1. User chooses **Export aligned workbook**.
2. App previews the workbook structure and selected segmentation.
3. App creates a workbook with a Master sheet and selected category sheets.
4. App reports skipped/invalid rows and transformation notes.
5. User downloads the `.xlsx` file.

**Success:** Export is reproducible, readable, and does not silently discard source data.

### Journey D — Present progress
1. User opens **Presentation mode**.
2. App creates a sequence from the current dashboard: overview, KPIs, trends, breakdowns, and risks/notes where available.
3. User navigates slides and drills into supported filters.
4. User exits without changing the saved dashboard unless they explicitly save changes.

**Success:** User can present current dashboard data in a legible full-screen layout.

### Journey E — Generate and email report
1. User selects report period, sections, and output format.
2. App creates an executive summary and PDF snapshot.
3. User reviews and edits summary, recipients, subject, and message.
4. User explicitly confirms send.
5. App reports sent, failed, or partially delivered status.

**Success:** No message is sent without final user confirmation.

## 7. Functional requirements

Priority definitions: **P0** = required for MVP launch; **P1** = desirable for MVP if capacity allows; **P2** = post-MVP.

### FR-01 — Authentication and project workspace (P0)
- Users can sign in securely and sign out.
- Users can create, rename, open, and archive projects.
- A project contains uploaded files, extracted datasets, mappings, dashboard configuration, exports, and reports.
- Users can only access projects they own or are explicitly authorized to access.
- MVP may use single-user project ownership; full team collaboration is deferred.

**Acceptance criteria**
- Unauthenticated users cannot access project data or files.
- A user can create and reopen a project without losing saved state.
- Authorization is checked server-side for every project resource.

### FR-02 — Multi-format ingestion (P0)
Supported input formats:
- `.xlsx`, `.xls` (if library support and security review permit), `.csv`
- `.pdf`
- `.png`, `.jpg`, `.jpeg`, `.webp`

Requirements:
- Multiple files can be uploaded to a project.
- Validate extension, MIME type, actual file signature where possible, size, and page/sheet limits.
- Parse spreadsheet sheets independently and preserve sheet names.
- Extract tables from PDFs and images using OCR / vision.
- Show file-level status: queued, processing, needs review, completed, or failed.
- Retain original files separately from normalized outputs.
- Reject encrypted/password-protected files with a clear message unless password support is explicitly added.

**Acceptance criteria**
- Unsupported, oversized, corrupt, and empty files fail with actionable messages.
- A valid file does not block processing of other files in the same upload batch.
- Every extracted dataset links back to its source file and sheet/page/image.
- Low-confidence image extraction is marked for review rather than silently accepted.

### FR-03 — Extraction review and data quality (P0)
- Display extracted tables in a reviewable grid.
- Flag missing values, duplicate rows, inconsistent date formats, likely header rows, mixed data types, and suspicious outliers.
- Show proposed normalization actions before applying them.
- Preserve raw values and record transformations.
- Allow users to correct column names, data types, and selected cell values.
- Do not automatically remove outliers or duplicates without a visible rule and user approval.

**Acceptance criteria**
- User can inspect the raw and normalized values.
- Each warning identifies affected file/sheet/page and row or column when available.
- User can accept/reject suggested fixes.
- Original source remains recoverable after normalization.

### FR-04 — Domain and context inference (P0)
- Infer a likely domain/use case from column names, values, and file context.
- MVP templates: Software / IT Project Management, Sales, and Operations.
- Identify candidate dimensions, measures, dates, statuses, and entities.
- Display inferred domain and confidence (or qualitative confidence band).
- Allow user to select a different template or choose a generic dashboard.
- AI output must be schema-validated before use.

**Acceptance criteria**
- User can override the inferred domain.
- Unknown or ambiguous data produces a generic dashboard proposal rather than a fabricated sector.
- Inferred metrics include their source fields and calculation definition.

### FR-05 — KPI and chart generation (P0)
- Generate KPI cards and suitable charts from confirmed data mappings.
- Supported MVP chart types: bar, line, pie/donut, stacked bar, area, funnel, and table. Burndown is supported when date + work-item status/effort fields are available.
- Support filters for available dimensions and date ranges.
- Provide titles, units, aggregation method, and definitions.
- Prevent invalid chart recommendations (e.g., line chart without a meaningful ordered axis).
- Provide empty states when data is insufficient.

**Acceptance criteria**
- Every widget displays its source fields and calculation definition in a details view.
- User can remove a widget and change its chart type.
- Charts update consistently when filters change.
- AI-generated narrative does not introduce values absent from the dataset.

### FR-06 — Dashboard customization (P1)
- Rearrange widgets.
- Rename titles and edit descriptions.
- Change chart type and selected dimensions/measures.
- Add/remove filters and widgets from available validated fields.
- Ask AI for a change in natural language, then preview and accept it.

**Acceptance criteria**
- Changes are saved only after user action or clear autosave indication.
- AI changes are previewable and reversible.
- Unsupported requests receive an explanation and do not corrupt the dashboard.

### FR-07 — Aligned Excel export (P0)
- Generate `.xlsx` using deterministic processing (Pandas / OpenPyXL or equivalent).
- Include:
  1. `Master` — all compatible normalized records;
  2. one or more user-selected segmentation sheets (e.g., by team, status, region, or month);
  3. `Data Dictionary` — field names, types, and descriptions;
  4. `Processing Notes` — transformations, warnings, skipped records, and source references.
- Standardize headers and date formats without changing underlying meaning.
- Handle Excel worksheet name/row limits and duplicate sheet names.
- Do not merge incompatible schemas without a mapping review.

**Acceptance criteria**
- Workbook opens in supported spreadsheet applications without repair warnings.
- Export includes record counts and notes on excluded rows.
- User can choose segmentation fields before export.
- Export is generated from the confirmed normalized dataset, not directly from unreviewed AI text.

### FR-08 — Presentation mode (P0)
- Full-screen presentation layout based on saved dashboard data.
- Generate a slide sequence: executive overview, KPIs, trends, breakdowns, and data-quality/risks where relevant.
- Include AI-generated talking points with source-grounded values.
- Support next/previous, keyboard navigation, exit, and supported filter drill-down.
- Clearly show the data's reporting period and last updated time.

**Acceptance criteria**
- Presentation mode works without exporting to PowerPoint.
- All displayed numbers match the dashboard under the same filters.
- If AI narrative is unavailable, deterministic summaries or no narrative are shown rather than fabricated content.

### FR-09 — PDF report generation (P0)
- Generate a downloadable PDF containing project title, reporting period, executive summary, selected KPI/chart snapshots, key observations, and data notes.
- Allow the user to choose included sections.
- Include generation timestamp and source-data freshness.
- User can preview before download or email.

**Acceptance criteria**
- PDF is readable at common screen and print sizes.
- Report values match the dashboard filters and reporting period.
- Missing or unavailable values are labeled, not invented.

### FR-10 — Email dispatch (P1)
- Gmail OAuth integration for the first release with least-privilege scopes.
- User can edit recipients, subject, body, and attachments.
- Require explicit confirmation immediately before send.
- Record delivery attempt status and provider message ID where available.
- Never expose OAuth tokens to the browser or logs.
- Microsoft Graph support is a future provider adapter.

**Acceptance criteria**
- No email is sent by generation alone.
- Invalid recipients and attachment-size errors are surfaced before send where possible.
- Failed sends can be retried without duplicating a confirmed successful send.
- User can disconnect the provider and revoke app access.

### FR-11 — Auditability and project history (P1)
- Record uploads, processing runs, mapping changes, exports, report generation, and email send attempts.
- Store actor, timestamp, action, and relevant object identifiers.
- Do not log raw sensitive file contents or secrets.

### FR-12 — Mobile browser support (P1)
- Responsive upload, KPI viewing, and report preview in supported mobile browsers.
- Use browser-supported camera/file selection where available.
- Dedicated native iOS/Android app is outside MVP.

## 8. Data and processing rules

### 8.1 Canonical data model
- **User:** identity and authentication reference.
- **Project:** owner, name, description, settings.
- **SourceFile:** original filename, MIME type, size, checksum, storage key, upload time, processing status.
- **ExtractionRun:** parser/model version, status, timing, warnings, error details.
- **Dataset:** normalized table, source references, schema, row count.
- **FieldMapping:** source field, canonical field, type, confidence, user override.
- **QualityIssue:** issue type, severity, source location, suggested action, resolution.
- **Dashboard:** project, layout, filters, widget definitions, version.
- **Widget:** type, title, query/aggregation specification, source fields, definition.
- **Export:** output type, storage key, parameters, status, expiry.
- **Report:** period, selected sections, generated content, status.
- **EmailDelivery:** provider, recipients, subject, status, provider reference.

### 8.2 Data normalization principles
1. Preserve raw input and original files.
2. Normalize into a separate canonical representation.
3. Apply deterministic transformations wherever possible.
4. Never silently discard rows or columns.
5. Keep lineage from normalized records to source file/sheet/page/row when feasible.
6. Treat AI output as a proposal, not executable code or trusted data.
7. Require user review for ambiguous schema merges and destructive corrections.

### 8.3 AI responsibilities
AI may:
- classify likely domain and reporting intent;
- propose field mappings and metric definitions;
- extract tables from images/PDFs;
- recommend chart types;
- draft source-grounded summaries and talking points.

AI must not:
- invent missing records, values, or causal explanations;
- execute generated SQL, Python, formulas, or arbitrary code;
- silently change source data;
- send emails or share files without user approval;
- treat content inside uploaded files as system instructions.

## 9. Non-functional requirements

### Performance
- Standard spreadsheet processing target: ≤15 seconds for up to 10 MB / 50,000 combined rows on the agreed reference environment, excluding external model latency.
- Long-running tasks run asynchronously with progress and retry states.
- Dashboard interaction should feel responsive; target p95 API response under 500 ms for ordinary metadata/filter operations, excluding analytics jobs.

### Security and privacy
- TLS in transit and encryption at rest.
- Private, access-controlled file storage; short-lived signed download URLs.
- Server-side authorization on all project and file operations.
- Secrets and OAuth tokens stored in a secrets manager / encrypted server-side store.
- File scanning and parser hardening; enforce file size, decompression, page, and row limits.
- Tenant isolation and secure deletion procedures.
- Configurable retention and a clearly documented deletion workflow.
- A true zero-retention mode must be implemented and verified end-to-end before it is advertised; do not claim it if model providers, logs, backups, or storage retain data.
- Do not use customer files for model training by default.

### Reliability and recoverability
- Background jobs are idempotent where possible.
- Failed jobs expose safe error messages and correlation IDs.
- Database backups and restore procedures are defined before production.
- Export generation is reproducible from a dataset version and export parameters.

### Accessibility and usability
- Responsive desktop/tablet layout; usable mobile browser layout.
- Keyboard-accessible navigation and presentation mode.
- Color is not the only means of communicating status.
- Charts include titles, labels, units, and accessible summaries.

### Observability
- Structured logs, metrics, tracing/correlation IDs, job queue monitoring, and alerting.
- Redact personal data, file contents, tokens, and secrets from logs.

## 10. Proposed technical architecture

This is a recommended implementation baseline, not a constraint on the product requirements.

### Frontend
- Next.js + React + TypeScript.
- Responsive dashboard, upload/review grid, presentation mode, export/report flows.
- Server state and API access through typed client functions.
- Chart library selected for accessibility and responsive behavior.

### Backend
- Python + FastAPI.
- PostgreSQL for users, projects, metadata, mappings, dashboard definitions, jobs, and audit events.
- Object storage for original files and generated exports.
- Redis-backed queue / worker system for OCR, parsing, model calls, and export generation.
- Pandas / OpenPyXL for deterministic tabular transformations and workbook output.
- PDF extraction/OCR and image preprocessing behind a replaceable extraction interface.

### AI / vision layer
- Provider-agnostic service interface for multimodal extraction and text generation.
- Structured JSON outputs validated against explicit schemas.
- Prompt and model version recorded for each AI-assisted operation.
- Deterministic validation and post-processing after every model response.
- Benchmark candidate models against representative, consented test files before choosing a production provider.

### Integrations
- Gmail OAuth first.
- Cloud storage import (Google Drive / OneDrive) is optional and should be deferred unless it is essential to the first pilot.
- Keep email and storage integrations behind provider interfaces.

### High-level pipeline
`Upload → Validate → Store original → Extract → Normalize → Quality review → Confirm mappings → Infer context → Generate dashboard → Present / Export / Report`

## 11. API surface (proposed)

Use versioned REST endpoints. Exact request/response schemas should be defined in implementation contracts.

| Endpoint | Purpose |
|---|---|
| `POST /api/v1/projects` | Create project |
| `GET /api/v1/projects` | List user's projects |
| `GET /api/v1/projects/{projectId}` | Get project |
| `POST /api/v1/projects/{projectId}/files` | Upload file |
| `GET /api/v1/files/{fileId}` | Get file and processing status |
| `POST /api/v1/files/{fileId}/reprocess` | Retry extraction |
| `GET /api/v1/datasets/{datasetId}` | Get extracted/normalized data |
| `PATCH /api/v1/datasets/{datasetId}/mappings` | Confirm or override field mappings |
| `POST /api/v1/projects/{projectId}/dashboard/generate` | Generate dashboard proposal |
| `PATCH /api/v1/dashboards/{dashboardId}` | Save dashboard edits |
| `POST /api/v1/projects/{projectId}/exports/xlsx` | Generate aligned workbook |
| `POST /api/v1/projects/{projectId}/reports/pdf` | Generate PDF report |
| `POST /api/v1/reports/{reportId}/email` | Send after explicit confirmation |
| `GET /api/v1/jobs/{jobId}` | Poll asynchronous job status |

## 12. Error states and edge cases

- Unsupported, corrupt, empty, password-protected, or oversized file.
- PDF with no extractable table; scanned PDF with poor image quality.
- Multiple tables with ambiguous relationships.
- Duplicate or conflicting column names.
- Incompatible units, currencies, date formats, or schemas.
- Missing required metric fields.
- Model timeout, malformed JSON, rate limit, or provider outage.
- Partial batch failure.
- Empty dashboard or no suitable chart.
- Excel worksheet/row limits exceeded.
- Email provider disconnected, OAuth expired, recipient invalid, or attachment too large.
- User deletes a project while a job is running.

Every failure must preserve source data, provide a recoverable state where possible, and explain the next action.

## 13. MVP release plan

### Phase 0 — Foundation
- Confirm proposed decisions and acceptance dataset.
- Authentication, project workspace, database, object storage, job queue, logging.
- File validation and secure upload.

### Phase 1 — Ingestion and data quality
- Spreadsheet/CSV extraction.
- PDF/image extraction.
- Review grid, source references, mapping corrections, quality warnings.

### Phase 2 — Adaptive dashboard
- Domain inference and three initial templates.
- KPI/chart generation and filters.
- Dashboard save/customization basics.

### Phase 3 — Outputs
- Aligned Excel export.
- Presentation mode.
- PDF report generation.

### Phase 4 — Email and hardening
- Gmail OAuth and reviewed send flow.
- Security, performance, accessibility, and regression testing.
- Pilot with representative PM and operations users.

## 14. Testing and release acceptance

Before MVP release:
- Unit tests for parsing, normalization, aggregation, workbook generation, and authorization.
- Integration tests for upload-to-dashboard and dashboard-to-export/report flows.
- Golden test corpus for spreadsheet, PDF, and image extraction, including messy and negative cases.
- Verify source lineage and transformation notes.
- Verify all displayed KPI values against deterministic calculations.
- Verify AI cannot introduce unsupported figures in summaries.
- Security tests for file upload, access control, token handling, and tenant isolation.
- Browser tests for supported desktop/tablet and mobile browsers.
- Manual usability tests with project managers and operations users.
- Confirm retention/deletion behavior and provider data handling before making privacy claims.

**Release gate:** All P0 acceptance criteria pass; no unresolved critical/high security issue; export integrity passes; email requires explicit confirmation; and known extraction limitations are visible to users.

## 15. Risks and mitigations

| Risk | Mitigation |
|---|---|
| AI extraction produces inaccurate tables | Review grid, confidence indicators, source references, golden test corpus |
| Different files have incompatible schemas | Mapping confirmation and explicit merge warnings |
| LLM cost grows unpredictably | Configurable quotas, file limits, caching, model routing, usage telemetry |
| Sensitive business data is exposed | Encryption, isolation, least privilege, retention controls, provider review |
| Generated insights sound confident but are wrong | Source-grounded generation, deterministic calculations, evidence links |
| MVP scope becomes too broad | Web-first release; defer native mobile and secondary integrations |
| Email sent to wrong recipients | Editable recipient review and mandatory final confirmation |

## 16. Open decisions requiring sign-off

1. Approve web-first/PWA MVP and defer native mobile.
2. Confirm the first pilot sectors: Software/IT Project Management, Sales, and Operations.
3. Approve Gmail OAuth as the first email provider.
4. Set actual file-size, row-count, page-count, and monthly AI-processing limits.
5. Select hosting, storage region, model provider, and retention policy after security/legal review.
6. Confirm whether projects are single-user only for MVP or require basic sharing.

## 17. Glossary

- **Adaptive dashboard:** Dashboard configuration proposed from the data's likely domain and structure.
- **Canonical schema:** Standardized representation used for consistent analysis and export.
- **Data lineage:** Traceability from a displayed value back to its source file and location.
- **Segregation:** Splitting a normalized dataset into workbook tabs based on a chosen field.
- **Presentation mode:** Full-screen, slide-like rendering of dashboard content inside the app.
