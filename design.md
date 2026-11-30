# Design Specification
## Adaptive AI Dashboard & Automated Reporting App

**Version:** 1.0  
**Status:** Proposed UX and visual direction  
**Product scope:** Responsive web application (PWA-friendly); native mobile deferred

---

## 1. Design principles

1. **Data first, AI second:** Show the data and its source before presenting AI conclusions.
2. **Trust through transparency:** Clearly distinguish extracted facts, deterministic calculations, and AI-generated suggestions.
3. **Review before action:** Users approve mappings, exports, and email dispatch.
4. **Progressive disclosure:** Keep the main dashboard simple; expose data lineage, formulas, and warnings on demand.
5. **Presentation quality without losing control:** The dashboard and presentation view share the same verified data.
6. **Professional, calm, information-dense:** Designed for managers reviewing operational information, not for a flashy AI demo.

## 2. Product information architecture

Primary navigation:
- **Workspace** — project list and recent activity.
- **Project** — overview, files, data review, dashboard, reports, exports.
- **Settings** — profile, connected email account, privacy/retention, usage.

Within a project, use a persistent project header and tabs:
1. Overview
2. Files & Data
3. Dashboard
4. Reports & Exports
5. Activity (can be hidden for MVP if audit UI is deferred)

Primary global action: **Upload data**.

## 3. Key screens and layouts

### 3.1 Sign-in
- Minimal sign-in page.
- Explain that uploaded data is private to the user's workspace.
- Avoid marketing claims about zero retention unless the deployment actually supports it.

### 3.2 Workspace / project list
- Left sidebar: product mark, Workspace, Settings, account.
- Main area: page title, short helper copy, **New project** button.
- Project cards/list rows: project name, last updated, file count, latest dashboard status.
- Empty state: explain the first step and provide **Create your first project**.

### 3.3 Create project
Fields:
- Project name (required)
- Description (optional)
- Reporting context (optional: Project Management, Sales, Operations, General)

Do not force users to select an industry before uploading. The system can infer a suggestion later.

### 3.4 Project overview / upload
- Project title and last updated timestamp.
- Large drop zone supporting click-to-browse and drag-and-drop.
- Supported formats listed beside the drop zone.
- Uploaded file list with filename, type, size, status, and actions.
- Batch upload should show independent status per file.
- Primary CTA: **Review extracted data** or **Generate dashboard**, depending on state.

### 3.5 Extraction review
This is a critical trust screen.

Layout:
- Top status strip: files processed, rows extracted, warnings, errors.
- Left panel: source files and sheets/pages.
- Main panel: spreadsheet-like data grid.
- Right panel: detected schema, proposed mappings, quality issues.

Interactions:
- Switch between Raw and Normalized views.
- Click a warning to highlight affected rows/columns.
- Accept or reject suggested mapping/cleanup.
- Edit column name and data type.
- Preview the impact of a proposed change.
- Clearly label low-confidence OCR cells.
- Show source location (file, sheet/page, row) where available.

Do not use a single generic “AI confidence” score to imply the whole dataset is accurate. Confidence should be attached to the relevant extraction or mapping.

### 3.6 Dashboard
Suggested desktop structure:

- **Header:** project name, reporting period, data freshness, filter controls.
- **Summary row:** 3–5 KPI cards.
- **Main area:** 2-column responsive chart grid.
- **Lower area:** breakdown table, data-quality notes, key observations.
- **Toolbar:** Edit dashboard, Presentation mode, Export Excel, Generate report.

Widget anatomy:
- Title
- Visualization
- Units / aggregation
- Optional short takeaway
- Source / definition affordance
- More menu: change chart, edit, remove, view data

Dashboard states:
- Loading: skeletons with clear processing status.
- Empty: explain which fields or data are needed.
- Warning: show incomplete data or uncertain mapping.
- Error: preserve previous successful dashboard and offer retry.

### 3.7 Presentation mode
- Full-screen dark or neutral canvas with high contrast.
- One main message per slide.
- Slide sequence: title/period, executive overview, KPIs, trends, breakdowns, risks/data notes.
- Large typography and chart labels; avoid tiny legends.
- Controls: previous, next, slide indicator, filter/drill-down, exit.
- Talking points appear as concise speaker notes or a collapsible side panel.
- Clearly display reporting period and “Data last updated” timestamp.
- Do not animate charts in ways that obscure values or slow navigation.

### 3.8 Export workbook
- Modal or dedicated stepper:
  1. Choose source dataset(s).
  2. Choose segmentation field(s).
  3. Preview sheet names and row counts.
  4. Generate workbook.
- Explain that `Master`, selected category tabs, `Data Dictionary`, and `Processing Notes` will be included.
- Show skipped rows and warnings before download.

### 3.9 Report builder
- Select reporting period.
- Choose sections: executive summary, KPI overview, charts, breakdowns, data notes.
- Preview report before download/email.
- Summary is editable.
- Clearly label AI-generated text and show the data it is based on.

### 3.10 Email review
- Recipient field, subject, editable body, attachments.
- Connected account identity visible.
- Clear final **Send email** action.
- Confirmation step should state recipients and attachments.
- After action, show sent/failed status; never show “sent” optimistically before provider response.

## 4. Visual direction

### Overall feel
A modern, understated analytics workspace: clean surfaces, crisp typography, restrained color, strong spacing, and chart colors chosen for legibility.

### Suggested design tokens
These are initial design proposals; validate with brand/product owner.

| Token | Proposed value | Usage |
|---|---|---|
| Background | `#F7F8FA` | App canvas |
| Surface | `#FFFFFF` | Cards, panels |
| Primary text | `#17202A` | Main text |
| Secondary text | `#667085` | Supporting labels |
| Border | `#E4E7EC` | Dividers and card borders |
| Primary action | `#667085` (hover: `#475467`) | Main CTA, links, focus rings, and active navigation |
| Success | `#16845B` | Completed states |
| Warning | `#B7791F` | Data warnings |
| Danger | `#C0392B` | Errors/destructive actions |
| Info | `#667085` | Informational states |

Do not rely on color alone; pair status colors with icons and labels.

### Typography
- Use a highly legible sans-serif family (e.g., Inter or system UI).
- Page title: 24–28 px desktop.
- Section title: 16–20 px.
- Body: 14–16 px.
- Data labels: 12–14 px; avoid below 12 px in primary workflows.
- Use tabular numerals for KPI values and tables.

### Shape and elevation
- Card radius: 10–12 px.
- Inputs/buttons: 8 px radius.
- Use subtle borders before shadows.
- Avoid excessive gradients, glass effects, and decorative motion.

## 5. Components

Core component inventory:
- AppShell / Sidebar / Topbar
- ProjectCard / ProjectHeader / ProjectTabs
- FileDropzone / FileRow / ProcessingStatus
- DataGrid / SourceReference / ConfidenceIndicator
- MappingEditor / DataTypeSelect / QualityIssue
- KpiCard / ChartCard / DataTable
- FilterBar / DateRangeFilter
- DashboardToolbar / WidgetMenu
- PresentationFrame / SlideControls / SpeakerNotes
- ExportStepper / WorkbookPreview
- ReportSectionPicker / ReportPreview
- EmailComposer / SendConfirmation
- EmptyState / ErrorState / Skeleton / Toast

All interactive controls need keyboard focus states and accessible labels.

## 6. Interaction and state behavior

### Upload and processing
- Upload can be canceled while still queued.
- Each file has its own progress and result.
- Retry is available for recoverable failures.
- Do not discard successfully processed files when another file fails.

### Data review
- Raw values are immutable in the UI.
- Normalized values are editable through explicit actions.
- Changes show a preview and can be undone.
- Warnings link to the exact affected data when possible.

### Dashboard
- Filter changes update all affected widgets consistently.
- Widget edits are reversible.
- Unsaved changes are indicated.
- Refreshing the page does not lose saved configuration.

### Presentation
- Keyboard: left/right arrows for previous/next; Escape to exit.
- Respect reduced-motion preference.
- Do not expose edit controls in the audience-facing presentation canvas unless the presenter opens controls.

### Email
- Review recipients and attachments in a distinct confirmation step.
- Disable repeated send while a send request is in progress.
- Distinguish sent, failed, and unknown status.

## 7. Responsive behavior

### Desktop (≥1200 px)
- Full sidebar.
- Two-column chart grid.
- Review screen uses source list + data grid + inspector panel.

### Tablet (768–1199 px)
- Collapsible sidebar.
- Two-column charts when space allows; otherwise one column.
- Inspector becomes a drawer.

### Mobile browser (<768 px)
- Compact top navigation.
- Single-column dashboard.
- Data grid uses horizontal scrolling and sticky key columns where feasible.
- Review inspector opens as a bottom sheet/drawer.
- Presentation mode uses one slide per viewport.
- Upload uses browser file/camera picker where supported.

Mobile browser support is not equivalent to a dedicated native app.

## 8. Accessibility requirements

- Target WCAG 2.2 AA for primary workflows.
- Full keyboard operation for navigation, review, dashboard editing, and presentation.
- Visible focus indicators.
- Semantic headings and labels.
- Sufficient text and chart contrast.
- Chart summaries or accompanying data tables.
- Do not communicate warnings only through color.
- Respect reduced-motion settings.
- Ensure data grid controls are usable with assistive technology; provide a simpler table fallback if necessary.

## 9. Content and microcopy

Use direct, plain language. Avoid anthropomorphic AI claims and unexplained technical jargon.

Preferred examples:
- “We found 3 tables in this file.”
- “12 rows need review.”
- “Suggested field: Project status.”
- “This chart uses the `Completed tasks` field, grouped by week.”
- “The date format is inconsistent. Review before applying.”
- “No suitable date field was found, so a trend chart was not created.”

Avoid:
- “Your AI-powered intelligence engine has unlocked insights.”
- “100% accurate.”
- “Fully automated” when user review is required.

## 10. Design acceptance checklist

- [ ] User can understand the next step from every project state.
- [ ] Every file has a clear processing status and actionable error.
- [ ] Extraction review shows source context and warnings.
- [ ] AI suggestions are visually distinguishable from confirmed data.
- [ ] Dashboard values show units, definitions, and reporting period.
- [ ] Presentation mode is legible at a distance.
- [ ] Excel export explains its sheet structure before generation.
- [ ] PDF report can be previewed before download/email.
- [ ] Email cannot be sent without explicit confirmation.
- [ ] Primary workflows are keyboard accessible and responsive.
