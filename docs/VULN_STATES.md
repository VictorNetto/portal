# Vulnerability states and who acts

A vulnerability moves through seven states, from draft to fixed or risk accepted. This page lists
each state, the actions available in it, and who can perform each action. The rules come from the
code (`backend/app/services/vulnerability.py`, `blue_team.py`, `report_dispatch.py`, `access.py`);
the full spec is [SPEC §2, §4, §9, §10.2](specs/SPEC.md).

## Who is who

| Group | Roles | In short |
|---|---|---|
| **Red team writers** | Administrador, Editor (todos), Editor restrito | Write and complete vulnerabilities and run retests. A restricted editor only acts on what it created, operates, or what belongs to a report it operates. |
| **Admins** | Administrador | Everything writers do, and also the only role that **sends** (a vulnerability or a report) and the only one that **corrects** a status. |
| **Blue Team** | Blue Team | Sees only sent vulnerabilities. Accepts them or accepts the risk, records the RV ID and closes the fix. |
| **Integrations** | API keys | `vulns:write` creates and edits drafts and ready vulns, `rv:write` records RV IDs and `vulns:import` brings in past vulns with their history. A key never sends. |
| Read-only | Leitor (todos), Leitor restrito, Auditor, Dashboards | See (all, or their share); never act on a vulnerability. |

## The states

| State | Code | Meaning | Content editable? |
|---|---|---|---|
| Rascunho | `draft` | Being written; may be incomplete | Yes (writers; inside a report, only the holder of the report's lock) |
| Pronta | `ready` | Complete, waiting to be sent: alone (numbered `VULN-xxxx`), or with its report (numbered when the report is sent) | Yes (writers; inside a report, only the holder of the report's lock) |
| Enviada | `sent` | Released to the Blue Team; waiting for it to accept it (or accept the risk), then for an RV ID | No: only internal notes and operators |
| Em correção | `fixing` | The Blue Team recorded the RV ID and the fix is in progress | No (notes and operators) |
| Em reteste | `retesting` | The fix is ready; the red team checks it | No (notes and operators) |
| Corrigida | `fixed` | Closed: the fix was confirmed (or the Blue Team closed it without a retest) | No (notes and operators) |
| Aceita sem correção | `risk_accepted` | Closed: the Blue Team decided not to fix it, with a reason | No (notes and operators) |

*Accepted* is not a state. It is a mark on a sent vulnerability (`accepted_at`, `accepted_by`):
the Blue Team took it and an RV ID is pending. On the Blue Team's pages, a sent vulnerability
appears in **Novas** before acceptance and in **Aguardando RV** after it, inside its **lote**: the
vulns accepted together, which are exported together (whole) for the tool that opens the RVs.
Taking a vuln out of its lote, or cancelling the lote, returns it to Novas.

```mermaid
stateDiagram-v2
    [*] --> draft
    draft --> ready: Concluir (writers; in a report, under its lock)
    ready --> sent: Enviar (admins; a report's vulns go with the report, all ready)
    sent --> sent: Aceitar, into a lote (Blue Team)
    sent --> fixing: RV ID (Blue Team, after accepting; or an rv:write key)
    sent --> risk_accepted: Aceitar sem correção (Blue Team)
    risk_accepted --> sent: Desfazer, back to Novas (Blue Team)
    fixing --> retesting: Solicitar reteste (Blue Team or writers)
    fixing --> fixed: Marcar como corrigida (Blue Team)
    retesting --> fixed: Aprovar reteste (writers)
    retesting --> fixing: Reprovar reteste (writers)
    fixed --> [*]
    risk_accepted --> [*]
```

## Actions, state by state

| From | Action | To | Who | Notes |
|---|---|---|---|---|
| — | Create | `draft` | Writers; `vulns:write` key (`draft` or `ready`) | Inside a draft report, only the holder of the report's lock |
| `draft` | Edit, attach evidence | `draft` | Writers | Standalone: optimistic version check. In a report: under the lock. |
| `draft` (standalone) | **Concluir** | `ready` | Writers | Needs identifier, description and finding detail; assigns `VULN-xxxx` |
| `draft`, `ready` | Edit through the API | same | `vulns:write` key | Standalone only, not inside a draft report |
| `ready` | Edit, attach evidence | `ready` | Writers | In a report: under the lock |
| `ready` (standalone) | **Enviar** | `sent` | **Admins only** | From the page, the Hub's *Ações* menu or the batch actions. If email delivery fails, it stays `ready`. |
| `draft` (in a report) | **Concluir** | `ready` (in the report) | Writers holding the report's lock | Same required fields; numbered when the report is sent |
| `draft`, `ready` (standalone) | **Vincular** to a draft report | same status, in the report | Writers holding the report's lock | Keeps its number |
| `draft`, `ready` (in a report) | **Desvincular** | same status, standalone | Writers holding the report's lock | A ready one without a number gets it then |
| `ready` (in a report) | **Enviar** the report | `sent` (with every vuln of the report) | **Admins only** | Only when the report has vulns and all are ready (otherwise *Enviar* is disabled with the reason); not while someone else is editing it; numbers assigned by severity; a failed delivery leaves the report frozen until *Tentar novamente* |
| `sent` (Novas) | **Aceitar** | `sent` (accepted, in a lote) | Blue Team | Any number at once, across pages: they form one lote. From the vuln's page, a lote of one. Required before the RV ID |
| `sent` (in a lote) | **Exportar** | same | Blue Team | The whole lote, as XLSX or CSV, for the RV tool; can be downloaded again |
| `sent` (in a lote) | **Tirar do lote** / **Cancelar** (the lote) | `sent` (Novas) | Blue Team | Acceptance cleared |
| `sent` | **Registrar RV** | `fixing` | Blue Team (after accepting); `rv:write` key (accepts as well) | The RV ID is unique and never changes afterwards (except by an admin correction) |
| `sent` | **Aceitar sem correção** | `risk_accepted` | Blue Team | Reason of at least 5 characters; allowed before or after accepting (it leaves its lote) |
| `risk_accepted` | **Desfazer** | `sent` (Novas) | Blue Team | Clears the reason and any acceptance; the team decides again |
| `fixing` | **Solicitar reteste** | `retesting` | Blue Team; writers | |
| `fixing` | **Marcar como corrigida** | `fixed` | Blue Team | Closes without a retest |
| `retesting` | **Aprovar reteste** | `fixed` | Writers | |
| `retesting` | **Reprovar reteste** | `fixing` | Writers | The Blue Team has to fix it again |
| any state after `ready` | **Ajustar status** (correction) | an earlier state: `ready`, `sent`, `fixing` or `retesting` | **Admins only** | Reason of at least 5 characters, audited. Clears the dates of the undone stages; before `fixing` it removes the RV ID; to `sent` or before it removes the acceptance. Never back to `draft`. Back to `sent`, the vuln returns to Novas (acceptance and lote cleared). |
| any | Internal notes, operators, *Compartilhado com* | same | Writers | In any state, except in a report that is being sent |
| any | *No documento* (sections in the exports) | same | Writers | Not content: saved at once, no new version |
| `draft`, `ready` | Delete | — | Admins and Editor (todos); a restricted editor only what it created | Inside a draft report, under the lock. Once sent, a vulnerability is never deleted (like a sent report) |

A vulnerability **inside a draft report** is written and completed (*Concluir*) under the
report's lock and is sent with the report, never alone; the report can be sent only when every
one of its vulnerabilities is ready. Once the report is sent, each
of its vulnerabilities follows the table above independently.

## Who is notified

Each step that leaves work for someone creates a to-do in their bell (SPEC §20). The to-do clears
itself when anyone does the work.

| After | To-do | For |
|---|---|---|
| `draft` → `ready` of a standalone vuln (a person, or a tool creating it ready) | Pronta para envio | Admins |
| A tool creates a draft | Rascunho para concluir (or one line per batch) | Its operators |
| `ready` → `sent` (alone or in a report) | Nova vulnerabilidade / Relatório: N novas | Blue Team |
| `fixing` → `retesting` | Reteste solicitado | Its operators (else the report's, else the creator) |
| `retesting` → `fixing` | Reteste reprovado | Blue Team |
| `risk_accepted` → `sent` | Aceite sem correção desfeito | Blue Team (except whoever undid it) |
| Correction | Devolvida para *status* | Admins if it lands in `ready`, the red team for `retesting`, the Blue Team for `sent` or `fixing` |
| An email cannot be delivered | Falha no envio de e-mail | Admins |
