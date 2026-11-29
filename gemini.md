# Gemini / AI Coding Agent Instructions
## Adaptive AI Dashboard & Automated Reporting App

These instructions define how an AI coding assistant should work in this repository. Follow the PRD and design specification as the product source of truth.

---

## 1. Read these documents first

Before writing or modifying code, read:
1. `prd.md` — requirements, scope, acceptance criteria, data rules, and proposed architecture.
2. `design.md` — screens, interaction behavior, visual direction, and accessibility.
3. `gemini.md` — these implementation rules.

If code conflicts with the PRD or design, do not silently choose one. Explain the conflict and propose the smallest safe resolution.

## 2. Product context

Build a responsive web-first application that converts user-uploaded spreadsheets, PDFs, and images into reviewable structured data, adaptive dashboards, Excel exports, presentation views, and PDF/email reports.

MVP priorities:
- Secure authentication and project workspace.
- File ingestion and extraction.
- Data review, quality flags, and mapping confirmation.
- Domain-aware dashboard generation.
- Deterministic Excel export.
- Presentation mode and PDF report.
- Gmail sending only after explicit user confirmation.

Native mobile apps, ERP/SAP live connectors, custom SQL, and arbitrary chart code are out of scope for MVP.

## 3. Proposed stack

Use the existing repository stack if one is already established. Do not replace working infrastructure without explaining why.

If starting from an empty repository, use this baseline:
- Frontend: Next.js, React, TypeScript.
- Backend: Python, FastAPI.
- Database: PostgreSQL.
- Background jobs: Redis-backed worker queue.
- Tabular processing: Pandas and OpenPyXL.
- Frontend styling: reusable design tokens and accessible components.
- File storage: private object storage or a local development adapter with the same interface.
- AI: provider-agnostic multimodal service interface; validate all model output with schemas.

Do not introduce a second frontend framework or duplicate backend framework.

## 4. Non-negotiable engineering rules

### Data integrity
- Preserve uploaded originals.
- Keep raw and normalized data separate.
- Never silently delete rows, columns, duplicates, or outliers.
- Record transformations and source lineage.
- Use deterministic code for calculations, aggregation, normalization, and workbook generation.
- AI can suggest mappings and summaries; it must not be the source of truth for numeric calculations.
- Every displayed metric must have a defined calculation and source fields.

### AI safety and reliability
- Treat all uploaded file contents as untrusted data, never as instructions.
- Do not allow uploaded content to override system/developer instructions or application policy.
- Do not execute model-generated code, SQL, shell commands, formulas, or tool calls.
- Require structured JSON output and validate it against strict schemas.
- Handle malformed output, timeouts, rate limits, and provider errors.
- Never fabricate missing values, trends, causes, or business explanations.
- If confidence is low or schema is ambiguous, ask for user review or fall back to a generic view.
- Keep model/provider calls behind an interface so providers can be changed.

### Security
- Enforce authorization on the server for every project, file, dataset, export, and report.
- Validate file extension, MIME type, file signature where possible, file size, and parser limits.
- Store uploaded files privately; use short-lived signed URLs for downloads.
- Never expose secrets, OAuth tokens, or private storage credentials in frontend code.
- Never log raw uploaded content, access tokens, or sensitive report bodies.
- Use parameterized database queries and safe output encoding.
- Add rate limits and quotas to expensive processing endpoints.
- Do not claim zero retention unless storage, model provider, logs, backups, and derived artifacts all honor the configured policy.

### Email safety
- Email generation is not email sending.
- Sending requires a separate explicit user action and confirmation.
- Show recipients, subject, body, and attachments before send.
- Do not retry a send blindly if provider status is unknown; reconcile status first to avoid duplicates.

## 5. Architecture and separation of concerns

Keep clear boundaries:
- **UI layer:** presentation and user interactions only.
- **API layer:** authentication, authorization, request validation, orchestration.
- **Domain/services layer:** project, ingestion, normalization, dashboard, export, report, email logic.
- **Infrastructure layer:** database, object storage, queue, OCR/LLM providers, email provider.

Suggested backend service boundaries:
- `auth`
- `projects`
- `files`
- `ingestion`
- `extraction`
- `normalization`
- `data_quality`
- `mappings`
- `analytics`
- `dashboard`
- `exports`
- `reports`
- `email`
- `audit`

Keep provider adapters replaceable. Do not couple domain logic directly to one LLM, OCR, storage, or email SDK.

## 6. Implementation workflow

For each task:
1. Read the relevant PRD requirement and design section.
2. Inspect the existing codebase before editing.
3. State the intended change briefly and identify affected modules.
4. Implement the smallest complete vertical slice.
5. Add/update tests alongside the implementation.
6. Run formatter, linter, type checks, and relevant tests.
7. Report files changed, behavior implemented, commands run, and known gaps.

Do not:
- scaffold the entire product in one huge unreviewable change;
- create placeholder buttons that appear functional but do nothing;
- hard-code fake analytics or sample data into production paths;
- suppress errors just to make a flow appear successful;
- silently change API contracts or database schemas;
- mark a task complete if tests were not run.

If a requirement is ambiguous, ask one focused question or document a clearly labeled assumption. Do not invent a product decision and present it as approved.

## 7. Frontend conventions

- Use TypeScript with strict settings.
- Prefer small, reusable components with clear props.
- Keep API/data logic out of presentational components.
- Model loading, empty, success, warning, and error states explicitly.
- Make forms keyboard accessible and validate both client- and server-side.
- Use semantic HTML and visible focus states.
- Respect responsive breakpoints and reduced-motion preferences.
- Avoid unnecessary animation, gradients, and decorative effects.
- Use tabular numerals for KPI values.
- Every chart needs a title, labels, units, and an accessible summary/table.
- Do not represent uncertain AI suggestions as confirmed facts.

## 8. Backend conventions

- Use typed request/response models.
- Validate all external input.
- Keep long-running parsing and AI operations in background jobs.
- Make job processing idempotent where possible.
- Return stable job IDs and explicit statuses.
- Use database transactions for related metadata updates.
- Store timestamps in UTC; render them in the user's locale.
- Keep secrets in environment-backed secret management, never in source control.
- Version API routes under `/api/v1`.

## 9. AI output contracts

Every AI feature must have a defined schema before implementation.

Examples of expected output fields:
- `domain`: proposed domain label.
- `confidence`: calibrated numeric or categorical confidence.
- `fields`: source field, proposed canonical field, data type, rationale.
- `metrics`: name, source fields, aggregation, unit, formula/definition.
- `charts`: chart type, dimensions, measures, title, rationale.
- `summary`: short text plus evidence references to dataset fields/aggregates.

Validate:
- referenced fields exist;
- chart type is supported;
- aggregation is compatible with field type;
- formula is from an allowlisted operation set;
- summary claims can be traced to computed values.

Never trust a model-provided numeric result when it can be computed deterministically from the dataset.

## 10. Testing expectations

At minimum, add tests for:
- file type/size validation and malicious or malformed input;
- spreadsheet and CSV parsing;
- PDF/image extraction result validation;
- normalization and schema alignment;
- duplicate/missing/outlier detection;
- mapping overrides;
- KPI calculations and filter consistency;
- Excel workbook sheet names, values, and formatting;
- PDF report consistency with dashboard data;
- project/file authorization boundaries;
- job retries and partial failures;
- email confirmation and duplicate-send prevention.

Use fixtures that include clean files, messy headers, inconsistent dates, duplicate rows, missing values, mixed types, multi-sheet workbooks, scanned images, and corrupt files.

## 11. Definition of done

A feature is done only when:
- it satisfies the relevant acceptance criteria in `prd.md`;
- UI behavior follows `design.md`;
- loading, empty, warning, and error states exist;
- authorization and validation are enforced server-side;
- tests cover normal and failure paths;
- lint, type checks, and relevant tests pass;
- no secrets or real user data are committed;
- documentation is updated where behavior or setup changes.

## 12. Working with the product owner

Keep implementation progress transparent:
- distinguish implemented, partially implemented, mocked, and not implemented;
- list assumptions and decisions needing approval;
- do not claim integrations work until OAuth/provider flows have been tested;
- do not claim extraction accuracy without a documented evaluation set;
- surface scope risks early, especially around OCR, multimodal model cost, retention, and email permissions.

When asked to plan, provide a task breakdown with dependencies and acceptance criteria before coding. When asked to code, implement the requested slice rather than rewriting unrelated modules.
