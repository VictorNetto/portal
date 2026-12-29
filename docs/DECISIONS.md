# Design Decisions Log

Resolved edge-case decisions for the Red Team Operations Platform MVP. Each entry records the question, the decision, and why. The specs in `docs/specs/` are the normative source; this file explains the reasoning behind choices that were otherwise ambiguous.

Status legend: ✅ decided · ⏳ open

---

## D1 — Deleting a draft report with linked vulns ✅

**Question:** `vulnerabilities.report_id` was `ON DELETE RESTRICT`, and a report vuln can never become standalone — so a draft report with vulns couldn't be deleted. What is the delete flow?

**Decision:** A report vuln has no independent existence until its parent report dispatches, so:
- Deleting a **`draft`** report **cascade-deletes its draft vulns**. `report_id` FK becomes `ON DELETE CASCADE`.
- Deletion is **blocked at the app layer for any non-`draft` report** — once dispatched, the report and its (now independent) vulns are immutable and cannot be deleted.
- Standalone vulns are never touched by report deletion (they have no `report_id`).

**Why:** Draft report vulns are not yet "real" findings; they only exist inside the report. Cascade is safe for drafts; the app-layer guard prevents cascade from ever reaching live, dispatched records.

---

## D2 — Dispatch atomicity (DB + render + MinIO + email) ✅

**Question:** §9 dispatch spans Postgres, artifact rendering, MinIO, and email — these cannot be truly atomic. What happens if delivery fails after the DB transition?

**Decision:** Introduce a transient **`dispatching`** status (added to both `vuln_status` and `report_status`). Two phases:
1. **DB transaction:** flip report + linked vulns to `dispatching`, assign `VULN-xxxx` internal IDs, commit. Fast, atomic, all in Postgres.
2. **Render + dispatch:** build PDF/Excel/DOCX, call the dispatcher. On success → flip to `dispatched`, set `dispatched_at`. On failure → **stay in `dispatching`** with the error recorded; the operator retries.

While a report is `dispatching` it is **locked from editing**. Nothing ever reads as `dispatched` unless delivery actually succeeded.

**Why:** A half-sent state must never masquerade as a completed dispatch. A retryable transient state is more honest than a rollback that would have to un-assign already-issued internal IDs.

---

## D3 — `identifier` required-ness ✅

**Question:** `vulnerabilities.identifier` was `NOT NULL`, but scanner imports and quick drafts often have no CVE/name yet.

**Decision:** `identifier` is **nullable while `draft` / `saved_local`**, and **required as a dispatch precondition** enforced at the app layer (standalone: at `send`/`saved_local`→`dispatched`; report vuln: at parent report dispatch). DB column is nullable.

**Why:** Forcing an identifier at creation breaks API imports and rapid drafting. The meaningful gate is dispatch, not creation.

**Later:** *Concluir* (draft → ready) requires `identifier` and `description`. `finding_detail` was required too, and became optional at the user's request: a short finding may be fully told by its description. `mitigation` stays optional.

---

## D4 — Stuck / abandoned locks ✅

**Question:** The 10-minute idle release handles normal churn, but what about a lock held by an operator who left (closed laptop)? No override path existed.

**Decision:** Keep the 10-minute idle release. Add an explicit **force-release available to `admin` only** for now. The UI shows who holds a lock and since when. Force-release is **audited** (dedicated `lock_override` audit action).

**Future:** May widen force-release to `writer-all` if the team finds admin-only too restrictive — this is a single permission-check change and does not touch the lock mechanism.

**Why:** Admin-only is the safe default and trivially widened later. The 10-min window still covers the common case automatically.

---

## D5 — Concurrent edits to standalone vulns ✅

**Question:** Standalone vulns have no lock by design, so two operators editing one = silent last-write-wins (lost edits).

**Decision:** **Optimistic concurrency** via a dedicated `version` integer column on `vulnerabilities`. The client submits the `version` it last read; the server rejects a stale write with **HTTP 409 Conflict** and the client re-fetches. `version` increments on every successful write.

**Why:** No locks to manage, no lost writes, cheap to implement. A dedicated integer avoids timestamp-granularity/clock issues that `updated_at`-based checks suffer.

---

## D6 — Correcting mistaken transitions ✅

**Question:** The lifecycle is forward-only (except the retest loop), and RV ID is immutable once set. What about human mistakes — an accidental dispatch, a wrong RV ID?

**Decision:** Provide an **`admin` correction path**: admins can reset a record's status and clear an incorrectly entered RV ID. **Every correction is written to the audit log** (via a `correction` / `status_change` entry capturing from→to and the admin actor).

**Why:** Real-world use produces mistakes; requiring manual DB surgery is brittle and dangerous. Scoping corrections to admin + full audit keeps it controlled.

---

## D7 — API-key hashing ✅

**Question:** §10.1 specified bcrypt for API keys. bcrypt is deliberately slow (good for human passwords, bad for machine keys verified on every request).

**Decision:** Hash API keys with **plain SHA-256**, and **enforce high entropy at generation** — keys are 32+ bytes from a CSPRNG (`secrets.token_urlsafe(32)` or similar). Lookup is an indexed query on the stored hash. User passwords remain on **bcrypt** (unchanged — they are low-entropy and need slow hashing).

**Why:** A fast hash is safe here *because* the key is unguessable random input; there is nothing to brute-force, so bcrypt's slowness buys nothing and would add latency to every authenticated API call. Salting/peppering is unnecessary for the same reason (rejected HMAC-with-server-secret: marginal benefit, adds a secret to manage and rotate).

**Spec impact:** §10.1 and the `api_keys.key_hash` note (§15.4) change bcrypt → SHA-256.

---

## D8 — Audit logging of read events ✅

**Question:** §10.3 logs every read. With list views and polling this is high volume and risks drowning the audit log in noise.

**Decision:** **Keep per-read audit logging.** The portal holds confidential red-team findings; a record of *who accessed which vulnerability/report and when* is a deliberate security control, not incidental noise.

**Operational note:** watch `audit_logs` growth. The table is append-only with a `bigserial` PK and indexed on `(entity_type, entity_id)` and `(created_at)` (§15.11–12). If volume becomes a problem post-MVP, address it with **retention/archival or partitioning** — not by dropping read capture. List-view reads should log the *query/listing* access, not one row per item returned, to keep volume proportional to user actions.

**Why:** Confidentiality and traceability outweigh table-size concerns, which are solvable operationally without sacrificing the security signal.

---

## D9 — Attachment storage: pluggable backend, local volume by default ✅

**Context:** the spec calls for MinIO, but every route to the image is closed from the dev network: Docker Hub (`minio/minio`) is blocked by the org proxy, GHCR denies, Quay returns 401, and `dl.min.io` no longer serves binaries.

**Decision:** storage sits behind a small interface (`app/storage.py`: `put` / `open` / `delete`) with two backends, selected by `STORAGE_BACKEND`:
- `local` (default) — files on the `attachments-data` Docker volume. Needs only official images.
- `s3` — any S3-compatible server via the `minio` SDK (`MINIO_*` settings). Verified against a `moto` S3 server; not yet against a real MinIO.

Files are never exposed directly: the API proxies every read, so authentication and per-read audit logging (D8) always apply. Uploads are validated by extension allowlist + magic bytes (client Content-Type ignored); SVG is excluded; 50 MB cap; attachments follow the vuln's content-field lock (draft / saved_local only).

**Why:** unblocks attachments now without changing any endpoint; production can pick `s3` (MinIO or an equivalent such as SeaweedFS/Garage) later with a config change.

**Open:** the local volume must be included in backups when this backend is used in production (`docs/DEPLOYMENT.md`).

---

## D10 — Restricted roles and per-record access ✅

**Context:** with many users, most should not see (or touch) every record. Two roles were added next to the original ones, and the original two were renamed `writer_all → write_all`, `reader_all → read_all` (migration `f4d6e8a0b2c3` renames the enum values in place, so existing users and API keys keep their access).

| Role | Sees | Changes |
|---|---|---|
| `admin` | everything | everything |
| `write_all` | everything | everything |
| `read_all` | everything | nothing |
| `auditor` | everything | nothing (plus the audit log) |
| `write_restricted` | records it **created**, **operates**, or was **shared** | creates its own; edits records it created or operates; deletes only what it created |
| `read_restricted` | records it created/operates, or was **shared** with | nothing |

**How it works**
- Per-record lists: `viewers` ("Shared with") on every vulnerability and report, set by anyone who can edit that record. No groups yet — access is granted user by user.
- A report's vulnerabilities follow the report: whoever reads/edits the report reads/edits them (under the report lock, as before).
- Enforcement is in one module (`backend/app/access.py`), used by every service: lists are filtered in SQL; single-record reads, exports (single and batch), attachments and the lifecycle actions check the record.
- A record the user may not read answers **404, never 403**, so its existence is not revealed. A readable record the user may not change answers 403.
- The UI mirrors the same rules (`frontend/src/access.js`) so it only offers what will work; the server never trusts it.
- The creator always keeps access, so removing yourself as operator cannot strand a record.
- Ingest: operators named in a payload may also be `write_restricted` users.

**Consequences / open points**
- Restricted writers can list user names (needed to pick operators); restricted readers cannot.
- Dispatch, RV acknowledgment and the post-acknowledgment transitions follow "may edit this record". Tighten them in the constraints catalogue if needed.
- Not covered by this decision: groups/teams, sharing requests, read-only sharing for `write_*` roles.

---

## D11 — Report templates (first version) ✅

**What a template is:** the text of a report's sections — Sumário Executivo, Introdução and the
Seções Adicionais (titles, order, content). Nothing else (no client, dates, people, vulnerabilities).

**How it works**
- *Saving:* "Salvar como Template" on the report editor opens a modal (name; admins also get
  "Disponível para todos os usuários"). It saves what is on screen, unsaved edits included.
  Anyone who can create reports may save one.
- *Using:* the "Criar Relatório" card has a Template chip, "Nenhum" by default; clicking it lists the
  templates the user can use (mine, for all users, and — admins only — other users').
  "Nenhum" keeps the standard starting text (the executive-summary outline).
- *Copied, not linked:* the report receives a copy; later changes to the template never reach it.
  The report remembers which template it came from (`reports.template_id`, set to NULL if the
  template is ever deleted).
- *Sharing is reviewed* (replaces the earlier "admin shares directly"):

  | State | Who sees / uses it | Owner may | Admin may |
  |---|---|---|---|
  | `private` | its owner | edit, delete, **request** sharing | edit, delete |
  | `pending` | its owner (frozen) | **withdraw** the request | **approve** / **reject** (→ private) |
  | `shared` | everyone | nothing — recreate it to change it | edit, delete, **unshare** |
  | `unshared` | nobody (owner included; admins see it, cannot use it) | — | delete, **reshare** |

  Only the owner requests; only an admin approves — admins' own templates go through the same two
  steps, and nothing can be shared at creation. The owner is warned before requesting that an approved
  template leaves their control. `POST /report-templates/{id}/sharing {action}`; every step is
  audited, and the template records when it was requested and who decided, when.
- *Admins* see every template (with an "N aguardando aprovação" queue on the Templates page) and may
  edit or delete any of them. A template a user may not see answers 404 and cannot start a report (422).
- *Editing* carries a `version` (409 on a stale one). Deleting never touches reports created from it.
  Readers and auditors have no access to templates at all (403).

**Not yet:** duplicate, and create from scratch on the page. See `BACKLOG.md`.


## D12 — Session limits and portal dialogs ✅

**Decision:** a session lasts at most **1 hour** from login and ends sooner after **15 minutes without
activity**. Both limits are enforced by the server, not only on screen.

- Every token carries the session start (`sst`). `/auth/refresh` returns a new pair but keeps the
  start, so renewing never pushes the 1 h end. The refresh token lives 15 min (capped at the end);
  the access token 5 min. An idle browser therefore cannot renew after 15 min, whatever it does.
- The browser renews at most once a minute and only after real activity (mouse, keys, scroll),
  shared across tabs through `localStorage`. Background calls (lock heartbeat) do not count as
  activity.
- On screen (`SessionGuard`): 2 min before the idle end, "Você ainda está aí?" with a countdown;
  5 min before the 1 h end, "save your work". When the session ends with **unsaved edits**, the page
  stays and a modal asks for the password again; signing in starts a new session and the edits can
  be saved. "Descartar e sair" leaves without further questions. With nothing unsaved, the user goes
  to the login page with the reason.
- Settings: `SESSION_MAX_MINUTES`, `SESSION_IDLE_MINUTES`, `ACCESS_TOKEN_TTL_MINUTES`.

**Dialogs:** `window.confirm`/`prompt` are replaced by one portal modal (`AppDialog`,
`confirmDialog()`/`promptDialog()` in `dialog.js`). Only the browser's own "leave this site?" on tab
close stays native: browsers allow nothing else there.

## D13 — Integration API with scoped keys ✅

**Decision:** other systems integrate through `/api/v1`, authenticated by API keys that carry
**scopes** (`vulns:read`, `vulns:write`, `rv:write`, `reports:read`, `exports`) instead of a user
role. An admin picks the scopes and an optional expiry per key.

- Keys read every record their scope allows (per-user access is for people). They never reach the
  UI endpoints.
- Records are addressed by UUID or number; lists are keyset-paginated by `updated_at` with
  `updated_since`, which is enough to sync without a change feed for now.
- Responses use their own schemas (no internal notes, viewers or locks) so integrations don't follow
  UI changes. Writes and exports are audited with the key as the actor.
- Migration: existing keys whose role could create vulnerabilities got `vulns:write`; the others
  had no ability and got no scope.
- The first machine endpoint, `POST /ingest/vulnerabilities`, was removed: `POST /v1/vulnerabilities`
  does the same, and nothing outside used the old path yet.
- **Out for now:** dispatch through the API (it emails people; stays a human decision), deletes and
  admin actions. **Later:** de-duplication (`external_id`), updates/lifecycle, batch, evidence
  upload, webhooks.

## D14 — Six statuses for vulnerabilities, two for reports ✅

**Decision:** the old names confused people ("Enviar" sent nothing, "Salva" vs a saved draft,
"Corrigida" vs "Corrigir status"), so the lifecycle was reworked. **This supersedes the status names
used in D1–D13 and the specs.**

| Vulnerability | Code | Action to move on |
|---|---|---|
| Rascunho | `draft` | Concluir (`POST .../complete`), assigns `VULN-xxxx` |
| Pronta | `ready` | Enviar (`POST .../send`) |
| Enviada | `sent` | Registrar RV (`POST .../rv`) |
| Em correção | `fixing` | Solicitar reteste (`transition` to `retesting`) |
| Em reteste | `retesting` | Aprovar reteste (to `fixed`) or Reprovar reteste (back to `fixing`) |
| Corrigida | `fixed` | none |

Old to new: `saved_local` → `ready`, `dispatched` → `sent`, `acknowledged` and `waiting_fix` → `fixing`,
`pending_retest` → `retesting`. Reports: `draft`, `sent`. *Corrigir status* is now **Ajustar status**.

- **`dispatching` is gone as a status.** D2's guarantee stays, as the `reports.sending` flag: from phase
  1 until delivery the report is frozen; a failed delivery shows Rascunho + *Falha no envio* +
  **Tentar novamente**, and retrying never re-issues numbers. Its vulnerabilities stay `draft`.
- **No other endings** (risk accepted, false positive): the Red Team does not run general vulnerability
  management, so `fixed` is the only final state.
- **Report progress is calculated**, never stored: `fixed_count` of `vuln_count`; **Concluído** when
  all are fixed. Only `draft` and `sent` exist as statuses.
- Internal names stay: the `dispatcher` module, `report_dispatch.py` and `DISPATCH_*` settings are the
  delivery channel, not a status.
- Past audit entries keep the words used at the time.

## D15 — Records are shown by their identifier ✅

**Decision:** the identifier leads everywhere; the number is a labelled secondary value.

| Name on screen | Field | Set by | When |
|---|---|---|---|
| Identificador | `identifier` (vuln), `name` (report) | the author | on creation; editable while content is open |
| ID interno | `internal_id` (`VULN-xxxx`, `OP-xxxx`) | the portal | vuln: Concluir, or Enviar for a report's vuln; report: Enviar |
| RV | `rv_id` | the Blue Team | after sending; vulnerabilities only |

The UUID `id` is the database key; it stays out of the screens and appears in URLs and the API.

- Reports now get `OP-xxxx` on send, like a vuln that stops being a draft, so a draft has none.
  Existing drafts lost theirs; a retry keeps the number of the first try. Draft exports are named
  after the report.
- The API field stays `name` for reports.

---

## D16 — Login limits and revocable sessions

- **Limit:** 5 failed logins per account and 30 per IP within 15 minutes answer 429. A success
  clears the account's failures. The count comes from the audit log, so it needs no extra store
  and holds across workers.
- **Failed logins are audited** (`login_failed`). It is the only entry that may have no actor,
  because the name typed may not be an account.
- **Sessions live on the server** (`auth_sessions`) and tokens carry their id. Signing out ends the
  session, and so does a change of password: the user's own change ends their other sessions, an
  admin reset ends all of them. A refresh token works once; two tabs may race for 30 seconds, and a
  later reuse means a copy exists, which ends the session.
- **Sending:** the package is built before the report is frozen, so content that cannot be rendered
  is refused and stays an editable draft. Only a delivery failure leaves a report frozen for retry.

---

## D17 — Blue Team accounts

- **Role `blue_team`:** an account of the Blue Team. It sees only vulnerabilities that were sent
  (sent, fixing, retesting, fixed), and only what the red team sends: no internal notes, operators,
  sharing, creator, or report beyond its name. Report files are not shown, only the vuln's own.
- **Its own API:** `/blue-team/*`. The rest of the API refuses a Blue Team account outright
  (`get_current_user`), so no red-team route can leak to it by a missed role check.
- **Two steps:** *accept* the sent vuln (`accepted_at`, `accepted_by`, audited as `accept`), then
  record the RV ID, which moves it to fixing as before. The red team, and API keys with `rv:write`,
  can still record the RV without an acceptance.
- **Not a status:** acceptance is a field, so D14 is unchanged. An admin correction back before
  *sent* clears it.
- A Blue Team account cannot be an operator or be shared with.
- **RV implies acceptance:** an RV ID recorded without an acceptance (red team, API key) sets
  `accepted_at` at the same moment. Existing records were backfilled with `fixing_at`. The
  timeline has no *Aceita* step: *Em correção* or *Risco assumido* already says the vuln was taken.
- **Risk accepted (`risk_accepted`):** instead of fixing, the Blue Team may assume the risk of a
  sent vuln, accepted or not, with a reason (5+ characters). It ends the flow like *fixed*: a report
  is done when every vuln is fixed or risk-accepted (`closed_count`). An admin correction back to
  *sent* undoes the decision and its reason.
- **The Blue Team's rail** has one page per section, each with its icon: Novas, Aguardando RV,
  Em andamento, Corrigidas, Risco assumido (`frontend/src/blueTeamSections.js`). There is no "all"
  page. Each page works like the Hub: the filter bar with its own keys (status, cvss, id, report),
  pagination, and a batch menu with what the section allows: Novas — Aceitar, Assumir risco;
  Aguardando RV — Registrar RV (a form with one field per vuln), Assumir risco; Em andamento —
  Solicitar reteste, Marcar como corrigida; Risco assumido — Desfazer. Corrigidas has no actions
  and no selection. Where
  there are actions, a report name selects that report's vulns (a second click clears them). A
  vulnerability page keeps the section it was opened from lit, and its breadcrumb leads back there.
- **Filter values end at the first space;** a value with spaces is quoted: `report:"Rede do Data
  Center"`. Applies to every key and to free text, in the Hub and the Blue Team list.
- **Only the Blue Team records RV IDs** (from its pages, or a Blue Team tool through the
  integration API with an `rv:write` key). The red team's *Fila RV* page and its endpoints
  (`GET /rv-queue`, `POST /vulnerabilities/{id}/rv`) are gone; the red team sees the RV on each
  vuln's timeline, finds those waiting with the Hub filter `status:sent`, and an admin correction
  still removes a wrong RV.
- **Timeline steps (later change):** the vuln timeline shows *Criada*, *Enviada*, *Em correção*,
  *Corrigida* (or *Aceita sem correção*); *Pronta* and *Em reteste* have no step, and a record in
  one of them highlights the last step reached. The steps spread over the full width (vulns and
  reports alike). The dates `ready_at` and `retesting_at` are still kept and exported.
- **The Blue Team ends the fix:** on a vuln in *Em correção* it uses *Solicitar reteste*
  (→ *Em reteste*) or *Marcar como corrigida* (→ *Corrigida* with no retest; audited with
  `retest: skipped`). The retest's outcome (approve /
  fail) stays with the red team, which can also still request a retest.

## D18 — Dashboards with a chart query language

Decided 2026-11-13. Spec and examples: `docs/specs/DASHBOARDS.md`.

- **One line per chart:** `<measure> [by …] [over …] [where <Hub filter>] [top N] [as …] [title "…"]`,
  parsed and computed in the API (`services/dashboard_query.py`, `services/dashboard_engine.py`).
  Results are aggregates only: no identifier, description or host ever leaves a chart.
- **Role `dashboard`:** builds dashboards and TV links and reaches nothing else (like `blue_team`, it is
  refused by `get_current_user`; `/dashboards` uses `get_dashboard_user`). Admins have the same
  access. Every dashboard is shared by those accounts; counts cover every finding.
- **Explicit statuses, no `status:open`:** the user prefers to write `status:sent,fixing,retesting`.
  `status:a,b` (either) now also works in the Hub, so the two filters stay one language.
- **Variables:** a dashboard's `$name = value` pairs, replaced as text before parsing (titles
  included; values are not expanded again). Errors inside a value point at the `$name`. Viewers may
  change values for their own view; saving changes them for everyone. They replace the `{period}`
  placeholder of the draft.
- **A chart that can't run is not saved;** in the editor, each query previews as it is typed.
- **Screens and intervals** (2026-11-14): a dashboard is a list of screens (title optional, up to
  10, 24 charts in all). The portal pages through them (*Anterior* / *Próxima*, ← →, `?tela=N`); a
  TV loops over them. Each dashboard sets `refresh_seconds` (30 s – 1 h; page and TV) and
  `rotate_seconds` (5 s – 10 min; TV). The user may want another way to browse screens later.
- **TV links:** read-only, no sign-in, token shown once and kept as a SHA-256 hash, revocable,
  audited, last use recorded. Only the groupings status, severity and source; checked at creation
  and at every refresh (a chart that fails shows as *unavailable*, without saying why). The board
  computes with its creator's access and stops when that account is deactivated or loses the role.
  The TV receives titles and numbers, never the queries or the variables.
- **Not now:** SLA deadlines (the user has none yet), report blocks with frozen numbers, comparisons
  with the previous period, backlog over time.
- **No user-written Python on the server.** Proposed by the user as a way to edit the final chart.
  Running submitted code in the API would give whoever writes it the API's database access (every
  finding, every user), bypassing the role and the TV rules; sandboxing Python reliably is not
  practical. The query language stays the only input; if charts need more control, the next step is
  more clauses (or a declarative chart spec), not code.
