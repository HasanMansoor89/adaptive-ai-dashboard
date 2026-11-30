# Adaptive AI Dashboard & Automated Reporting App

A responsive web-first workspace that converts uploaded operational spreadsheets, PDFs, and table images into reviewable structured data, domain-aware deterministic dashboards, aligned multi-sheet Excel workbooks, full-screen presentations, PDF reports, and confirmed email dispatches.

Built strictly from:
- **[prd.md](prd.md)** — Product Requirements Document (requirements, scope, APIs, release plan, acceptance criteria)
- **[design.md](design.md)** — UX, layout, design tokens, responsive behavior, and WCAG 2.2 AA accessibility spec
- **[gemini.md](gemini.md)** — Non-negotiable engineering, data-integrity, AI-safety, security, and testing rules

---

## 1. What Is Being Made

**Core workflow:**
`Upload raw files → Validate & store original → Extract tables → Normalize & flag quality issues → Review & confirm mappings → Infer domain & generate dashboard → Present / Export .xlsx / Generate .pdf / Confirm & Send email`

**Target users:** Project Managers / Team Leads, Operations / Sector Managers, and Business Analysts who receive inconsistent spreadsheets, PDFs, and table screenshots and need verified dashboards and stakeholder reports without rebuilding data manually across tools.

**Core engineering principles:**
- **Raw originals stay immutable:** Uploaded files and raw extracted cells are stored separately from normalized tables and transformations.
- **Deterministic truth, AI assistance:** AI/OCR may propose domain templates, mappings, and unstructured table extractions (validated against strict Pydantic JSON schemas), while **all KPIs, aggregations, filters, and `.xlsx`/`.pdf` exports are computed deterministically**.
- **Human-in-the-loop safety:** Uncertain OCR extractions, quality anomalies, schema merges, and email sends require explicit user review and confirmation.

**Tech stack:**
- **Frontend:** Next.js 16 (App Router), React 19, TypeScript (strict), Tailwind CSS
- **Backend:** Python 3.14, FastAPI (`/api/v1`), SQLAlchemy, Pandas, OpenPyXL, `xlrd`, `pdfplumber`, `fpdf2`, Pillow, Cryptography (Fernet)
- **Persistence & Queue:** PostgreSQL-ready SQLAlchemy (`DATABASE_URL`, local SQLite default) + Redis-backed worker queue (`RedisJobQueueAdapter` + `app.worker`)

---

## 2. What Is Already Built (Implemented & Verified)

### Phase 0 — Foundation, Security & Queue Infrastructure
- **Authentication & Project Workspace (`FR-01`):** User registration, login, logout, password reset (`POST /api/v1/auth/forgot-password` & `/reset-password` with SHA-256 hashed 15-minute single-use tokens), session cookies + Bearer tokens (`PBKDF2-SHA256`), project CRUD/archiving/deletion with confirmation, and strict server-side ownership checks.
- **File Validation & Private Storage (`FR-02`):** Batch upload (up to 10 files/batch, 10 MB/file, 50 files/project, 30 uploads/min rate limit) validating extension, MIME type, magic bytes/signatures, zip-bomb/pixel-bomb limits, page/sheet limits, and encrypted-file rejection. Originals are stored privately with short-lived HMAC-signed download URLs and can be deleted cleanly with confirmation (`DELETE /api/v1/files/{fileId}`).
- **Redis Worker Queue:** `RedisJobQueueAdapter` (`RPUSH`/`BLPOP` on `aad:jobs`) with DB-backed `JobRecord` tracking, idempotency keys, `/api/v1/jobs/{jobId}` status polling, and standalone `app.worker` process (plus `LocalJobQueueAdapter` for isolated tests).
- **Audit Logging (`FR-11` backend):** Records auth, project, upload, extraction, mapping, dashboard, export, report, OAuth, and email events in `audit_events` without logging raw file data or secrets.

### Phase 1 — Multi-Format Ingestion, Normalization & Data Quality (`FR-02`, `FR-03`)
- **8 Supported Formats:**
  - `.csv` (delimiter sniffing, multi-encoding)
  - `.xlsx` (independent multi-sheet parsing preserving sheet names)
  - `.xls` (legacy BIFF8 multi-sheet + Excel date conversion via `xlrd`)
  - `.pdf` (deterministic bordered & borderless text-table extraction via `pdfplumber`; scanned-PDF fallback to `VisionExtractionAdapter`)
  - `.png`, `.jpg`, `.jpeg`, `.webp` (validated via Pillow; routed through `VisionExtractionAdapter` — honest `needs_review` state when OCR key is unconfigured)
- **Data Quality Engine:** Flags missing values, duplicate rows, inconsistent date formats, likely header anomalies, mixed column types, numeric outliers, and low-confidence OCR cells with source location (`file:sheet:row:column`).
- **Extraction Review UI:** Raw (read-only) vs. Normalized toggle, inline cell edits, column canonical name & data-type overrides, accept/dismiss issue actions, transformation log, and mapping confirmation.

### Phase 2 — Domain Inference & Adaptive Dashboard (`FR-04`, `FR-05`)
- **Provider-Agnostic AI Contract (`AIAdapter`):** `DeterministicAIAdapter` supporting `software_pm`, `sales`, `operations`, and `generic` fallback templates with strict `DomainProposalOutput` schema validation.
- **Deterministic Analytics Engine:** Computes `count`, `distinct_count`, `sum`, `avg`, `min`, `max` KPIs and `bar`, `line`, `pie`, `donut`, `burndown`, and `table` widgets from non-excluded normalized rows.
- **Dashboard UI:** Domain/confidence badge, template override, dimension & date-range filter bar, KPI formula/source inspection, accessible chart data-table toggles, chart-type switching, and widget removal.

### Phase 3 — Outputs (`FR-07`, `FR-08`, `FR-09`)
- **Aligned Excel Export (`.xlsx`):** Previews sheet structure and generates deterministic workbooks with `Master`, sanitized/deduplicated user-selected segmentation tabs, `Data Dictionary`, and `Processing Notes`; blocks merging incompatible unaligned schemas.
- **Presentation Mode:** Full-screen high-contrast slide deck (`ArrowLeft`/`ArrowRight`/`Escape`) driven by live filtered dashboard data with source-grounded speaker notes.
- **PDF Report Builder:** Customizable sections (`overview`, `kpis`, `charts`, `data_notes`), reporting period, editable summary, in-app preview, and downloadable `.pdf` output via signed URL.

### Phase 4 — Gmail OAuth & Reviewed Email Dispatch (`FR-10`, Code & Mock-Verified)
- **OAuth & Token Security:** Google OAuth 2.0 flow with CSRF `state`, least-privilege scopes (`gmail.send`, `userinfo.email`), Fernet-encrypted token storage (`OAuthConnection`), refresh, and disconnect/revoke.
- **Email Safety Gates:** Separate draft creation (`POST /projects/{id}/emails/draft`), mandatory `confirm_send=true` confirmation modal displaying sender, recipients, subject, body, and export attachments, duplicate-send prevention (`409`), and `unknown`-status reconciliation before retry.

---

## 3. What Remains to Be Done (Remaining Work & Configuration)

### A. External Credentials & Live Integration Activation
- [ ] **OCR / Multimodal Vision API Key:** Add `GEMINI_API_KEY` in `backend/.env` and test live table extraction on real scanned PDFs, screenshots, and whiteboard photos (currently verified with `httpx.MockTransport`; unconfigured key saves images safely as `needs_review`).
- [ ] **Google Cloud OAuth Credentials:** Create a Google Cloud OAuth 2.0 Web Client with redirect URI `http://localhost:8000/api/v1/integrations/gmail/callback`, add `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` to `backend/.env`, and run an end-to-end live Gmail send test.
- [ ] **Transactional SMTP for Password Reset Emails:** Configure `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL`, and `SMTP_USE_TLS` in `backend/.env` to deliver real password-reset links by email in production (local `development`/`test` mode surfaces a preview reset link on screen when SMTP is unset).
- [ ] **Optional LLM Adapter for Natural-Language Summaries:** Implement an `LLM` implementation of `AIAdapter` alongside `DeterministicAIAdapter` if richer narrative summaries are desired (keeping deterministic numeric calculations).

### B. Remaining `P1` / Post-MVP Product Features
- [ ] **Advanced Dashboard Customization (`FR-06`):** Drag-and-drop widget rearrangement, adding new custom widgets from validated fields, and natural-language AI edit proposals with diff preview & undo.
- [ ] **Project Activity UI (`FR-11` UI):** Expose the `audit_events` log in a dedicated `Activity` tab in the project header (backend logging is already active).
- [ ] **Mobile Review Polish (`FR-12`):** Add the mobile bottom-sheet review inspector and camera/file-capture QA on mobile viewports (`<768 px`).
- [ ] **Post-MVP Integrations (`P2`):** Microsoft Graph email adapter, Google Drive / OneDrive import, multi-user project sharing / team RBAC, and native mobile apps (explicitly out of MVP scope).

### C. Production Infrastructure & Release Gates ([prd.md §14 & §16](prd.md#L483-L518))
- [ ] **PostgreSQL & Migrations:** Provision PostgreSQL, set `DATABASE_URL`, and add Alembic migrations (currently using `Base.metadata.create_all` with local SQLite).
- [ ] **Private Cloud Object Storage:** Implement an S3 / GCS / MinIO adapter for `StorageAdapter` (replacing `LocalPrivateStorageAdapter` for deployment) and configure retention/deletion lifecycle jobs.
- [ ] **Golden Evaluation Corpus & Benchmarks:** Assemble consented messy spreadsheets, scanned PDFs, and photos to benchmark extraction accuracy (`>= 80%` structural target) and validate `<= 15s` processing up to 10 MB / 50k rows.
- [ ] **End-to-End Browser, Accessibility & Security QA:** Run Playwright/browser tests across desktop/tablet/mobile, verify WCAG 2.2 AA compliance, add malware scanning / HTTPS / production secrets manager, and sign off on open decisions in `prd.md §16`.

---

## 4. Repository Structure

```text
adaptive-ai-spec-files/
├── prd.md                         # Product Requirements Document
├── design.md                      # UX & visual design specification
├── gemini.md                      # AI coding & engineering constraints
├── README.md                      # Project overview, status, and runbook
├── backend/
│   ├── app/
│   │   ├── main.py                # FastAPI app + /healthz
│   │   ├── worker.py              # Redis BLPOP background worker
│   │   ├── core/                  # Config (pydantic-settings), PBKDF2, HMAC & Fernet security
│   │   ├── infra/                 # DB, LocalPrivateStorage, Redis/Local JobQueue, AI, Vision, Gmail, SMTP mailer
│   │   ├── models/                # SQLAlchemy ORM entities
│   │   ├── schemas/               # Pydantic v2 request/response contracts
│   │   ├── services/              # auth, projects, files, extraction, data_quality, datasets,
│   │   │                          # analytics, dashboard, exports, reports, email, audit
│   │   └── api/v1/                # Versioned REST endpoints under /api/v1
│   └── tests/                     # Pytest suite (33 tests)
└── frontend/
    └── src/
        ├── app/                   # Next.js App Router (/login, /reset-password, /, /projects/[projectId])
        ├── components/            # AppShell, ConfirmDeleteModal, FileDropzone, ExtractionReviewPanel,
        │                          # DashboardPanel, ChartCard, PresentationOverlay, ReportsExportsPanel, EmailReviewPanel
        └── lib/                   # Strict TypeScript models and typed API client
```

---

## 5. Local Setup & Verification

### Run Services Locally (Windows, without Docker)

```powershell
# Terminal 1: Start Redis (installed via winget taizod1024.redis-windows-fork)
redis-server --bind 127.0.0.1 --port 6379 --dir backend\.data\redis

# Terminal 2: Start FastAPI backend (http://127.0.0.1:8000)
cd backend
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000

# Terminal 3: Start Redis background worker
cd backend
.\.venv\Scripts\python.exe -m app.worker

# Terminal 4: Start Next.js frontend (http://localhost:3000)
cd frontend
npm run dev
```

### Run Automated Checks

```powershell
# Backend tests, lint, and strict typecheck
cd backend
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\python.exe -m ruff check app tests
.\.venv\Scripts\python.exe -m mypy app

# Frontend typecheck, lint, and production build
cd ..\frontend
npx tsc --noEmit
npm run lint
npm run build
```

Latest verified test baseline: **33 backend tests passed**, `ruff` clean, `mypy` clean (`50` source files), frontend `tsc`, `eslint`, and `next build` all passing.
