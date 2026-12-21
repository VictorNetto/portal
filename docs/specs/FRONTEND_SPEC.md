# Red Team Operations Platform — Frontend Specification (MVP Draft)

> **Status names:** this document predates **D14** (`docs/DECISIONS.md`). Read `saved_local` as `ready`,
> `dispatched` as `sent`, `acknowledged`/`waiting_fix` as `fixing`, `pending_retest` as `retesting`;
> `dispatching` is no longer a status (now the `reports.sending` flag).

## Overview

Frontend specification for the Red Team Operations Platform MVP, aligned with the system specification. The frontend is a Vue SPA with Tailwind CSS and an API-driven shell. This document defines the current visual language, routes, pages, components, interaction rules, state rules, and API calls for the currently prototyped screens.

**Frontend stack:** Vue SPA · Tailwind CSS · REST API integration · JWT-authenticated requests.

**Current scope:** authenticated shell, Operations Hub, vulnerability/report list switching, row actions, batch actions, bottom details panel, register vulnerability page, and reusable Markdown Editor component.

---

## 0. Terminology

- **Operations Hub** — first page shown after login; main workspace for vulnerabilities and reports.
- **Collapsed menu** — default left navigation rail with icons only.
- **Expanded menu** — transient overlay state of the same left navigation component.
- **Bottom details panel** — docked preview panel opened from a list row click or row `Visualizar` action.
- **Batch actions** — actions applied to one or more selected list rows.
- **Row actions** — actions opened from the three-dots button in the `Ações` column for a single row.
- **Markdown Editor** — standardized multiline Markdown input with edition and visualization modes.
- **Edition mode** — Markdown Editor mode where the user edits raw Markdown text.
- **Visualization mode** — Markdown Editor mode where Markdown is rendered as read-only preview.

---

## 1. Scope

This frontend draft covers:
- application shell;
- console-like visual system;
- authenticated SPA routes;
- Operations Hub page;
- vulnerabilities / reports list switching;
- left navigation behavior;
- fixed-width list columns;
- checkbox selection and select-all behavior;
- batch actions;
- row-level three-dots actions;
- pagination;
- bottom details panel behavior;
- register vulnerability page;
- Markdown Editor component;
- minimal API contract required by these screens.

This draft does **not** yet define:
- full report creation UI;
- full vulnerability detail page;
- full report detail page;
- report editor;
- RV queue page;
- audit log page;
- user management page;
- API key management page;
- responsive/mobile rules.

---

## 2. Application Shell

### 2.1 Global Regions

The authenticated SPA uses these persistent regions:
1. **Top header** — fixed, full width.
2. **Left navigation rail** — fixed below the header.
3. **Main content area** — fills remaining space.
4. **Transient overlays** — expanded menu, dropdowns, action menus, bottom details panel.

### 2.2 Top Header

The top header is persistent on all authenticated routes.

**Contents:**
- hamburger button;
- shield/system icon;
- system brand;
- language selector;
- notification bell, with the unread count (SPEC §20); hidden for dashboard accounts. Each line:
  the fact, the record's title(s), the time; same-kind notices about vulns grouped into one
  counted line (SPEC §20, Grouping). A pending
  notice opens its work list, filtered (`/hub?entity=vulnerabilities&q=…&open=<id>`, or a
  Blue Team section with `?q=`). `?q=` and `?open=` are instructions, not state: the Hub and the
  Blue Team sections take them (also while already open) into the filter box and the details
  panel, then drop them from the URL, so the URL never shows a filter the box no longer has and
  the same link applies again next time;
- current user menu.

**Brand text:**
- PT-BR: `Portal Red Team`
- EN: `Red Team Portal`

**Visual rule:**
- header uses an opaque background color;
- header shall not use transparency or backdrop blur.

### 2.3 Left Navigation

The left navigation starts immediately below the header and extends to the bottom edge of the viewport.

#### Collapsed state
- default state;
- icon-only rail;
- fixed width;
- no text labels visible;
- delayed tooltip on hover;
- no left margin;
- no bottom margin;
- explicit visual separation from page content through a subtle right separator and side shadow.

#### Expanded state
- same component widened horizontally;
- icon positions do not move between collapsed and expanded states;
- labels are revealed to the right of the fixed icon rail;
- overlays all page content instead of resizing or pushing content;
- usable over the central panel and bottom details panel;
- soft shadow indicates elevation;
- closes when user clicks elsewhere in the page.

#### Navigation items
One rail for every role, filtered by what the role may use (`AppShell.vue`):
- Operações / Operations Hub
- Registrar Vulnerabilidade / Register Vulnerability
- Relatórios / Reports (group): Criar Relatório, Templates
- Dashboards (admin)
- Logs de Auditoria / Audit Logs (auditor)
- Administração / Administration (admin; group, last entry): Usuários, Logs de Auditoria,
  Chaves de API, Integração Blue Team (the export/import column tables, lettered A, B, C… with
  Subir / Descer / Remover text buttons, a live preview of five sample rows and sample files;
  leaving with unsaved changes asks first). A group behaves like Relatórios: a flyout beside the icon on the collapsed
  rail, indented entries when expanded. There is no
  separate admin rail.

The Blue Team (D17) and dashboard accounts (D18) have their own short rails. The Blue Team's has
three entries, each a page with the Hub's tabs: **Recebidas** (*Novas | Aguardando RV*), **Em
andamento** (*Em correção | Em reteste*) and **Encerradas** (*Corrigidas | Aceitas sem correção*).
Each tab keeps its own route (`/blue-team/new`, `/awaiting-rv`, `/fixing`, `/retesting`, `/fixed`,
`/risk-accepted`; the old `/blue-team/in-progress` redirects to `/fixing`) and its own accent, set
through `data-entity` like the Hub's reports: `bt-new` blue, `bt-wait` amber, `bt-fixing` teal,
`bt-retest` gold, the default green for Corrigidas, `bt-closed` slate (light and dark tokens in
style.css). A vuln opened from a tab keeps its color. Em reteste has no actions (the outcome is
the red team's).

The Hub's Relatórios tab has its own filter keys (`REPORT_FILTER_KEYS`: status draft/sent, cvss =
highest of its vulns, operator, client, created/updated/sent dates) and help text; the vulns tab
keeps `FILTER_KEYS`.

Blue Team sections (`BlueTeamInboxView`) work like the Hub's list, with these differences (SPEC §17):
- each tab is one status: no status column or status filter key; the date keys are only those a
  vuln in that tab can have; besides *Recebida em*, a column with the date it entered the tab
  (Em correção desde, Reteste pedido em, Corrigida em, Aceita em), and *ID do RV* only in Em
  correção, Em reteste and Corrigidas;
- when the header checkbox selects a whole page and the filter matches more, a bar offers
  *Selecionar todas as N* (every match, across pages) and then *Limpar seleção*;
- *Aguardando RV* shows **lotes** instead of one list, 20 per page, newest first: a header per lote
  (checkbox for its members, the vuln count, the accept date, **Exportar** with Excel/CSV,
  **Cancelar**), collapsed until clicked. The lote's number and export record are kept by the API
  but not shown; with
  a filter on, lotes open showing only matching members and lotes with none are hidden. An open
  lote lists up to 100 members, then *Mostrar todas (N)*. *Aceitar* in *Novas* is one request for
  the whole selection and reports how many were accepted.

---

## 3. Visual System

### 3.1 Theme

Two themes, **Claro** (light, the default) and **Escuro** (dark), plus **Sistema**, which
follows the operating system's light or dark mode and switches with it. Each user picks one on
**Perfil → Tema**; the choice is kept in that browser (`localStorage`, like the language) and
applied before the first render (`frontend/src/theme.js`), as `data-theme="light|dark"` on
`<html>`.

Every colour is a token on `:root` (`style.css`); the dark theme redefines the same tokens under
`[data-theme="dark"]` (and `[data-theme="dark"][data-entity="reports"]` for the reports accent).
Components use tokens only, never literal colours, so both themes stay complete: surfaces, lines,
text, the accents, status pills (translucent tints on dark), severity, danger, shadows, the
scrollbar and the modal backdrop. In-app charts use the dark chart palette in the dark theme (the
same one the TV board always uses, `dashboards.js`); the TV board stays dark in any theme.

The rules below were the first (console-like) design brief; the tokens are the reference now.

### 3.2 Color Principles

#### Base surfaces
- app background: very dark graphite / green-black;
- panels: slightly lighter dark surface;
- header and left rail: darkest surface tier;
- overlays: dark surface with shadow.

#### Accent colors
- primary accent: terminal green;
- secondary accent: muted cyan;
- warning: amber/orange;
- danger/high severity: restrained red-orange;
- success/resolved: muted green;
- neutral text: off-white / pale gray-green.

#### Unified value color rule
These fields use one shared accent color everywhere:
- identifier;
- operators;
- source.

They must not use separate colors.

### 3.3 Borders and Separators

- all borders are thin;
- left menu has an explicit but subtle separation from the page content;
- expanded sidebar uses shadow as primary elevation cue;
- panels use subtle contrast, not heavy outlines;
- bottom details panel uses subtle top shadow only;
- unnecessary separator lines are avoided.

### 3.4 Typography

- monospaced or monospaced-inspired text is preferred for operational content;
- fonts remain thin and compact;
- headings use medium emphasis;
- labels use low-to-medium emphasis;
- values use medium emphasis.

### 3.5 Spacing

- compact toolbar spacing;
- compact table rows;
- moderate panel padding;
- no excessive vertical whitespace;
- column separation may use whitespace instead of separators.

### 3.6 Radius

- subtle rounded corners for panels, buttons, inputs, pills, menus, and editor surfaces;
- no large rounded-card visual style.

### 3.7 Transitions

- menu expand/collapse: 150–220 ms;
- hover states: 120–180 ms;
- table row highlight: 120–180 ms;
- bottom panel open/close: 160–220 ms;
- no spring or bouncy motion.

### 3.8 Scrollbars

Scrollbars use the same console-like style as the rest of the page:
- thin scrollbar width;
- dark track;
- green-accent thumb;
- rounded thumb;
- hover state slightly increases accent intensity.

### 3.9 Messages

Feedback after an action (saved, sent, a batch result, an error) is a **temporary message**
(`components/FlashMsg.vue`, `v-model` = the text): accent colours for a confirmation, danger
colours for an error, a close button (×) at its right, and a thin bar along its bottom that empties
as its time runs out. It goes by itself after **6 s** (confirmation) or **15 s** (error, time to
read it); the countdown pauses while the pointer is over it, and a new message restarts it. No
message stays on the page for good. Live form validation (a field marked invalid while it is) is
not a message and stays until fixed.

---

## 4. SPA Routes

### 4.1 Authenticated Routes

```text
/                         -> redirect to /hub after login
/hub                      -> Operations Hub
/vulnerabilities/new      -> Register Vulnerability page
/reports/new              -> Create Report page
/vulnerabilities/:id      -> Vulnerability details page
/reports/:id              -> Report details page
/vulnerabilities/:id/edit -> Edit Vulnerability page or create page in edit mode
/reports/:id/edit         -> Edit Report page
/docs/:page               -> User guide, one page at a time (§18)
```

### 4.2 Route Rules

- successful login redirects to `/hub`;
- `Registrar Vulnerabilidade` navigates to `/vulnerabilities/new`;
- `Criar Relatório` navigates to `/reports/new`;
- `Detalhar` in the bottom panel navigates to the selected item detail route;
- row-level `Editar` navigates to the selected item edit route;
- list mode switching may be state-only for MVP.

### 4.3 Recommended Query State

```text
/hub?entity=vulnerabilities
/hub?entity=reports
```

Filter state may later be encoded in the query string.

---

## 5. Operations Hub Page

### 5.1 Purpose

`/hub` is the first page after login and the main operational workspace for switching between vulnerabilities and reports.

### 5.2 Main Regions

- page title;
- entity switcher;
- contextual toolbar;
- create button;
- central list panel;
- pagination controls;
- optional bottom details panel.

### 5.3 Page Title

**PT-BR:** `Central Operacional`

### 5.4 Entity Switcher

Text buttons at the top-left of the central workspace:
- `Vulnerabilidades`
- `Relatórios`

Rules:
- buttons are visually close together;
- active item is highlighted;
- switching changes the central list, current create button label, pagination dataset, and contextual behavior.

### 5.5 Contextual Toolbar

Controls shown to the right of the entity switcher:
- `Filtros`;
- batch `Ações`, visible only when one or more rows are selected;
- contextual create button.

Create button labels:
- `Registrar Vulnerabilidade`
- `Criar Relatório`

Visual rule:
- create button has fixed width so switching between vulnerability and report modes does not shift the toolbar.

### 5.6 Vulnerabilities List

Columns:
- selection checkbox;
- Identificador;
- Status;
- CVSS;
- Operadores;
- Fonte;
- Ações.

The internal ID is not displayed in this current UI iteration.

### 5.7 Reports List

The reports list follows the same structural behavior and same fixed column widths as the vulnerabilities list.

Minimum columns:
- selection checkbox;
- report name or identifier;
- status;
- risk/severity placeholder or equivalent field;
- operators;
- source/client/origin;
- actions.

### 5.8 Fixed Column Widths

The list table uses fixed column widths. Switching between vulnerabilities and reports must not resize columns or shift layout.

Rules:
- table layout is fixed;
- long values are truncated with ellipsis;
- identifier, operators, and source/client columns preserve their widths between modes.

### 5.9 Row Click Zones

#### Checkbox zone
- toggles checkbox selection only;
- does not open the bottom details panel.

#### Row body zone
- opens the bottom details panel for the clicked item.

#### Three-dots zone
- opens the single-row action menu;
- does not open the bottom details panel unless the user chooses `Visualizar`.

### 5.10 Selection State

- checkbox selection and preview state are independent;
- selected rows receive a subtle selected-state background;
- previewed row receives a subtle preview-state background;
- selecting checkboxes does not open the bottom panel.

### 5.11 Select All

The checkbox in the table header selects or deselects all visible rows on the current page.

Rules:
- when all visible rows are selected, the header checkbox is checked;
- when some visible rows are selected, the header checkbox is indeterminate;
- selection persists when moving between pages in the current entity mode;
- switching between `Vulnerabilidades` and `Relatórios` clears current selection.

### 5.12 Pagination

The list includes pagination controls below the table.

Controls:
- current range label, e.g. `Mostrando 1-5 de 12`;
- page size selector;
- previous button;
- numbered page buttons: the first, the last and two on each side of the current page, with `…`
  for the gaps (`1 … 4 5 [6] 7 8 … 101`), so a list with hundreds of pages stays on one line (the
  same `PageButtons` component in the Hub, the Blue Team pages and the audit log);
- next button.

Rules:
- page size changes reset to page 1;
- previous/next buttons are disabled at boundaries;
- pagination does not resize the central list columns.

---

## 6. Actions

### 6.1 Batch Actions

Batch `Ações` appears only when one or more rows are selected.

Current batch actions:
- `Exportar PDF (ZIP)`, and `Exportar Excel` for vulnerabilities;
- `Enviar` (administrators only): on vulnerabilities sends the ready ones; on reports, the drafts
  with vulnerabilities that nobody else is editing; the rest of the selection is skipped, not failed;
- `Excluir`.

Rules:
- batch actions apply to selected rows only;
- `Visualizar` and `Editar` are not batch actions;
- `Excluir` must require confirmation before destructive execution.

### 6.2 Row Actions

Each row has a vertical three-dots button in the `Ações` column.

The row action menu contains:
- `Visualizar`;
- `Abrir`;
- `Exportar`;
- `Enviar`, for administrators only (only they send): on a standalone vulnerability that is
  `ready`, and on a draft report with vulnerabilities that nobody else is editing;
- `Excluir`.

Rules:
- row actions apply only to the row that owns the clicked three-dots button;
- `Visualizar` opens the bottom details panel for that row;
- `Abrir` opens the record's page;
- `Exportar` exports that single item (PDF);
- `Enviar` asks for confirmation, then sends that single item;
- `Excluir` requires confirmation before destructive execution.

### 6.3 Row Action Menu Placement

The row action menu is positioned dynamically near the pointer.

Rules:
- menu appears side-by-side with the mouse cursor where possible;
- menu opens to the right of the cursor unless there is not enough viewport space;
- if there is not enough room on the right, menu opens to the left;
- menu is vertically centered around the pointer as much as possible;
- menu is clamped inside the viewport;
- clicking outside the menu closes it;
- clicking another three-dots button closes any open row menu and opens the new row menu.

---

## 7. Bottom Details Panel

### 7.1 Purpose

Docked preview surface for the currently clicked or visualized list item.

### 7.2 Open Behavior

The panel opens when:
- user clicks a row outside the checkbox and row action areas;
- user chooses `Visualizar` from a row action menu.

### 7.3 Position and Size

- docked to the bottom edge of the viewport;
- as tall as its content (roomy spacing: 22px padding, a spaced header and timeline), up to 69%
  of the viewport, then it scrolls; the same for vulnerabilities and reports;
- vulnerabilities show no targets here (they are on the vulnerability's page);
- starts immediately after the collapsed left menu rail;
- extends to the right edge;
- overlays the main list panel;
- does not resize, shrink, or reflow the main list panel.

If the left menu is expanded, it overlays the bottom details panel as well.

### 7.4 Top Area

The panel uses a single uniform background. There is no separate header color and no horizontal separator line.

Top-area contents:
- left: selected item identifier value;
- right: `Detalhar` button with eye icon;
- far right: close `X` button.

### 7.5 Content Layout

Three columns separated by whitespace only.

#### Column 1 — Activity
Shows lifecycle activity and status transitions.

Examples:
- Criado
- Salvo Localmente
- Despachado
- Reconhecido
- Aguardando Correção

Each entry may show timestamp, actor, and supplemental note.

#### Column 2 — Core details
Shows:
- Status;
- CVSS;
- Descrição.

#### Column 3 — Origin / ownership
Shows:
- Fonte;
- Operadores;
- Lote, when the vuln came in an integration-API batch (a click filters the list by `batch:<id>`).

### 7.6 Closing Rules

The panel closes when:
- user clicks `X`;
- route changes;
- optionally user presses `Esc`.

### 7.7 Navigation Rule

`Detalhar` opens the full detail route for the selected item.

---

## 8. Register Vulnerability Page

### 8.1 Route

```text
/vulnerabilities/new
```

### 8.2 Entry Point

Opened when the user clicks `Registrar Vulnerabilidade` from the Operations Hub toolbar or left navigation.

### 8.3 Shell Behavior

The app shell remains unchanged:
- same top header;
- same collapsed left rail by default;
- same console-like theme;
- central panel changes from list mode to form mode.

### 8.4 Page Header

Recommended structure:
- breadcrumb: `Central Operacional > Vulnerabilidades > Registrar Vulnerabilidade`;
- page title: `Registrar Vulnerabilidade`;
- helper text;
- top-right page actions.

On an existing vuln the line under the title shows the status, the internal ID, the version and,
when they apply, **Lote `BATCH-0001`** (a link to the Hub filtered by `batch:BATCH-0001`; the Hub
also takes `?q=` to open with a filter) and **Importada em …** (brought in through the
integration API with its history, `vulns:import`).

### 8.5 Page Actions

- `Cancelar`
- `Enviar`
- `Salvar rascunho`

### 8.6 Form Structure

#### Section: Informações Gerais
Fields:
- Identificador;
- CWE;
- Data de criação (a date, today by default, no future days; editable in draft and ready, never after the completion date; read-only afterwards);
- CVSS;
- Fonte;
- Operador.

#### Section: Descrição
Uses the Markdown Editor component.

#### Section: Detalhes do Achado
Uses the Markdown Editor component.

#### Section: Mitigação / Solução
Uses the Markdown Editor component.

#### Section: Alvos
- the assets the finding was found on (IP, range, domain, URL, application), free text;
- monospaced input rows that come and go by themselves, like Referências;
- pasting several lines into a row fills one row per line (blank lines dropped);
- top of the right column, above Anexos; has the *No documento* toggle;
- read-only (sent and after, read-only roles, the Blue Team view): a monospaced list.

#### Section: Referências
- URL input rows that come and go by themselves (no add/remove buttons): there is always one
  blank row at the end, and typing in it opens the next; rows left blank are dropped when the
  focus leaves the list (not while one is being retyped);
- a filled row has *Limpar* at the right end of its input, as the filter box does; it takes the
  row out;
- does not use the Markdown Editor.

#### Section: Anexos
- drag-and-drop upload area;
- file picker behavior;
- empty-state list;
- supports image and non-image files.

#### Section: Notas Internas
Uses the Markdown Editor component.

### 8.7 Layout

The current desktop layout uses:
- top full-width general information panel;
- main left column for narrative Markdown fields and references;
- right column for targets, attachments and internal notes.

### 8.8 Validation

- required fields validate on interaction or submit attempt;
- CVSS validates numeric range;
- save draft permits incomplete records;
- send requires mandatory dispatch-ready fields;
- submit buttons show loading state while request is pending.

---

## 9. Create Report Page

### 9.1 Route

```text
/reports/new
```

### 9.2 Current Scope

This route is defined as the target for `Criar Relatório`, but the detailed page design is deferred.

### 9.3 Requirement

The page must follow the same shell, visual language, route conventions, and component patterns used in the register vulnerability page.

---

## 10. Markdown Editor Component

### 10.1 Purpose

The Markdown Editor is the standard multiline text component for fields that store Markdown content.

### 10.2 Usage Locations

Current vulnerability creation usage:
- Descrição;
- Detalhes do Achado;
- Mitigação / Solução;
- Notas Internas.

Future usage:
- report narrative sections;
- report internal notes;
- other Markdown-based fields.

### 10.2.1 Rendering safety

`markdown.js` HTML-escapes all input first; only the tags it generates reach the page. Links
accept only `http(s)://`, `mailto:` and `#`. Images are shown only for the portal's own
attachments (`/api/attachments/<id>/content`, fetched with the user's token); an image pointing
to another site becomes a plain link, so opening a finding never tells an outside server who read
it (the production CSP, `img-src 'self'`, would block it anyway). Documents (PDF/Word) embed only
the record's own attachments.

### 10.3 Modes

#### Edition mode
- activated by pencil icon;
- shows editable textarea/code-editor surface;
- line numbers are visible;
- Markdown formatting buttons are enabled.

#### Visualization mode
- activated by eye icon;
- swaps the textarea for a rendered Markdown preview;
- line numbers are hidden;
- Markdown formatting buttons are disabled;
- content is read-only.

### 10.4 Header / Toolbar

The editor header is a single integrated toolbar.

#### Mode group
The left side contains two grouped buttons:
- pencil icon;
- eye icon.

The active mode button uses the primary green accent.

#### Separator
After the mode group, add spacing and a subtle `|` separator.

#### Markdown buttons
After the separator, show:
- bold;
- italic;
- heading;
- bullet list;
- numbered list;
- code;
- link;
- image;
- quote.

Markdown buttons are disabled in visualization mode.

### 10.5 Editable Surface

Rules:
- fixed width inherited from parent layout;
- user cannot manually resize;
- no resize handle;
- height changes only through text insertion/removal;
- compact line height;
- left gutter with muted line numbers;
- line numbers represent logical lines only;
- visual wrap does not create a new line number.

### 10.6 Logical Line Counting

A logical line is created only by a newline character.

A long logical line that visually wraps at the right border remains one logical line. The wrapped continuation aligns to the text area, not to the line-number gutter.

### 10.7 Dynamic Height Rule

Let:

```text
n = number of logical text lines
```

For `n = 0` to `10`:

```text
visible_lines = n + 2
```

For `n >= 11`:

```text
visible_lines = 12
```

If content exceeds the visible area, a vertical scrollbar appears.

Examples:

```text
0 logical lines  -> 2 visible lines
1 logical line   -> 3 visible lines
5 logical lines  -> 7 visible lines
10 logical lines -> 12 visible lines
11+ lines        -> 12 visible lines + scrollbar as needed
```

### 10.8 Preview Surface

Visualization mode renders Markdown in a read-only preview surface.

Minimum supported render features:
- headings;
- paragraphs;
- bullet lists;
- numbered lists;
- inline code;
- code blocks;
- links;
- images;
- blockquotes.

### 10.9 Visual Rules

- toolbar and body are visually part of one component;
- surface background is uniform and dark;
- borders are thin;
- line-number gutter is muted;
- active mode uses green accent;
- disabled buttons are muted but recognizable;
- component remains compact and avoids excessive empty space.

---

## 11. API Calls

### 11.1 General Rules

- authenticated calls use bearer JWT tokens;
- API failures show inline errors where possible;
- toolbar refresh re-fetches the current dataset;
- preview panel calls are decoupled from list calls.

### 11.2 Vulnerabilities List

```http
GET /api/v1/vulnerabilities?view=hub&status=...&operator_id=...&source=...&page=...&page_size=...
```

Minimum response fields:
- id;
- identifier;
- status;
- cvss_score;
- operators[];
- source;
- selectable/actionable flags.

### 11.3 Reports List

```http
GET /api/v1/reports?view=hub&status=...&operator_id=...&page=...&page_size=...
```

Minimum response fields:
- id;
- name;
- status;
- operators[];
- client_name;
- start_date;
- end_date.

### 11.4 Vulnerability Preview

```http
GET /api/v1/vulnerabilities/{id}
```

Minimum preview fields:
- id;
- identifier;
- status;
- cvss_score;
- description;
- source;
- operators[];
- lifecycle timestamps;
- rv_id when applicable.

Optional future endpoint:

```http
GET /api/v1/vulnerabilities/{id}/preview
```

### 11.5 Report Preview

```http
GET /api/v1/reports/{id}
```

Optional future endpoint:

```http
GET /api/v1/reports/{id}/preview
```

### 11.6 Register Vulnerability

```http
POST /api/v1/vulnerabilities
Content-Type: application/json
```

Minimum request body:
- identifier;
- cwe;
- cvss_score;
- source;
- operator_ids[];
- description;
- finding_detail;
- mitigation;
- references[];
- targets[];
- internal_notes;
- status = `draft` or `saved_local`.

### 11.7 Create Report

```http
POST /api/v1/reports
Content-Type: application/json
```

### 11.8 Attachment Upload

Recommended MVP contract:

```http
POST /api/v1/uploads
```

Alternative presigned pattern:

```http
POST /api/v1/uploads/presign
POST file directly to returned URL
POST /api/v1/attachments/commit
```

Attachment binding rule:
1. save draft;
2. receive entity ID;
3. upload files;
4. associate files to entity.

### 11.9 Action Endpoints

```http
POST /api/v1/vulnerabilities/{id}/dispatch
POST /api/v1/reports/{id}/dispatch
GET  /api/v1/vulnerabilities/{id}/export?format=pdf|docx
GET  /api/v1/reports/{id}/export?format=pdf|docx
DELETE /api/v1/vulnerabilities/{id}
DELETE /api/v1/reports/{id}
```

Batch forms of export, dispatch, and delete may be added later.

---

## 12. Frontend State Rules

### 12.1 Hub State

Local SPA state:
- active entity tab;
- filters;
- selected checkboxes;
- active preview item;
- bottom panel open/closed;
- pagination;
- row action menu open/closed;
- batch action menu open/closed.

### 12.2 Navigation State

- left menu collapsed by default;
- expanded menu is transient;
- outside click collapses expanded menu.

### 12.3 List / Preview Independence

- checkbox selection does not open preview;
- row preview does not select checkbox;
- action menu does not open preview unless `Visualizar` is selected.

### 12.4 Form Draft State

- create pages keep unsaved local state;
- route-leave warning is recommended for dirty forms;
- submit buttons lock during request;
- attachment upload may be disabled until first draft save returns an entity ID.

### 12.5 Markdown Editor State

Each Markdown Editor instance maintains:
- current mode (`edition` or `visualization`);
- current raw Markdown value;
- current logical line count;
- current visible line count;
- scroll position, when content exceeds 12 visible lines.

---

## 13. Internationalization

### 13.1 Supported Languages

- PT-BR
- EN

### 13.2 Current Visual Draft Language

The current visual drafts are PT-BR-first.

Header brand localization:
- PT-BR: `Portal Red Team`
- EN: `Red Team Portal`

---

## 14. Accessibility and UX Notes

- icon-only controls require accessible labels;
- collapsed sidebar icons require tooltips and keyboard labels;
- Markdown toolbar buttons require accessible names;
- row action menus must be keyboard reachable in the implementation phase;
- row menus must close on outside click;
- destructive actions must require confirmation;
- line numbers must not be read as editable content;
- visualization mode must expose rendered content semantically;
- disabled toolbar actions must be visually and programmatically disabled;
- contrast must remain strong in the dark theme;
- status pills must remain readable.

---

## 15. Deferred Items

Deferred from this draft:
- full report creation page;
- full vulnerability detail page;
- full report detail page;
- report lock UI;
- RV queue page;
- audit logs page;
- user management page;
- API key page;
- responsive/mobile rules;
- full design-token sheet.

---

## 16. Change Log — Latest Prototype Update

### Added

- Opaque top header requirement.
- Console-style scrollbar requirements.
- Explicit sidebar/page separation requirement.
- Left navigation entries for `Registrar Vulnerabilidade` and `Criar Relatório`.
- Fixed-width create button rule to avoid toolbar shift.
- Fixed-width table column rules.
- Pagination requirements.
- Select-all behavior for the list header checkbox.
- Batch `Ações` visibility rule: only visible when one or more rows are selected.
- Batch actions: `Exportar`, `Disparar`, `Excluir`.
- Row-level three-dots action menu with: `Editar`, `Visualizar`, `Exportar`, `Disparar`, `Excluir`.
- Row action menu dynamic placement rules near the mouse cursor.
- Row action outside-click close rule.
- Details panel overlay rule: the main list does not resize when the panel is open.

### Removed / Changed

- Removed standalone `Exportar` toolbar button.
- Removed `Editar` and `Visualizar` from batch actions.
- Changed `Operador` column to `Operadores`.
- Changed sidebar `Vulnerabilidades` / `Relatórios` entries to `Criar Vulnerabilidade` (now `Registrar Vulnerabilidade`) / `Criar Relatório`.
- Changed row action menu from static below-button positioning to dynamic side-by-side pointer positioning.
- Changed header from translucent to opaque.

---

## 17. Summary

The current frontend MVP draft consists of:
- persistent authenticated shell;
- console-like visual system;
- Operations Hub for vulnerabilities and reports;
- transient overlay left menu;
- paginated fixed-width lists;
- independent checkbox selection and preview behavior;
- separate batch and row action models;
- row action menu with dynamic pointer-based placement;
- bottom details panel from row clicks or `Visualizar`;
- register vulnerability page;
- reusable Markdown Editor with edition and visualization modes;
- route and API expectations for the current UI scope.

## 18. Documentation Page (`/docs/:page`)

The user guide is read like a book (modelled on *The Rust Programming Language*), not as one
scrolling page:

- **Sidebar:** the guide's title, a search box, then the numbered chapters (`1.`, `2.` …) with
  their sections (`2.1`, `2.2` …); the page being read is highlighted. An unnumbered
  *Introdução* opens the book.
- **Reader:** one page at a time, at a reading width (~740 px): an eyebrow (*Capítulo 2*, or the
  chapter's number and title on a section), the title, and the text. A chapter's opening page ends
  with *Neste capítulo*, the list of its sections.
- **Pager:** *Anterior* / *Próximo* at the bottom, with the target's number and title; the ← and
  → keys turn the page too (not while typing in a field).
- **Search:** every word typed must appear in a page's title or text (case and accents ignored);
  the results, with a snippet, replace the page until one is opened or the box is cleared.
- **Links between pages** are written `[text](#page-id)` and open in place. `/docs` opens the
  first page; an unknown id, or one the role may not read, goes to the first page; the old
  one-page anchors (`/docs#rv`) land on the page that now holds them.
- **Roles:** a chapter or page about something the role can't use is left out, and the numbering
  follows what is left. The Blue Team and dashboard roles see only their own chapter (admins see
  every chapter).
- **Writing style:** prose first. Lists and tables only where the content is a real enumeration
  (filter keys, roles, API fields and parameters); the renderer supports `| a | b |` tables for the
  guide only (report documents have none).

The text lives in `frontend/src/docs/pt/*.md` and `frontend/src/docs/en/*.md`, one file per
chapter; a page starts at `<!-- page: <id> -->` and its first `# ` line is its title.
`frontend/src/docs/index.js` sets the chapter order, the pages of each and who sees what.
