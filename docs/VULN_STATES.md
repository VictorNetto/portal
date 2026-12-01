# Vulnerability states and who acts

A vulnerability moves through seven states, from draft to fixed or risk accepted. This page lists
each state, the actions available in it, and who can perform each action. The rules come from the
code (`backend/app/services/vulnerability.py`, `defense.py`, `report_dispatch.py`, `access.py`);
the full spec is [SPEC §2, §4, §9, §10.2](specs/SPEC.md).

## Who is who

| Group | Roles | In short |
|---|---|---|
| **Red team writers** | Administrador, Editor (todos), Editor restrito | Write and complete vulnerabilities and run retests. A restricted editor only acts on what it created, operates, or what belongs to a report it operates. |
| **Admins** | Administrador | Everything writers do, and also the only role that **sends** (a vulnerability or a report) and the only one that **corrects** a status. |
| **Defense team** | Defesa | Sees only sent vulnerabilities. Accepts them or accepts the risk, records the RVS ID and closes the fix. |
| **Integrations** | API keys | `vulns:write` creates and edits drafts and ready vulns, `rvs:write` records RVS IDs and `vulns:import` brings in past vulns with their history. A key never sends. |
| Read-only | Leitor (todos), Leitor restrito, Auditor, Dashboards | See (all, or their share); never act on a vulnerability. |

## The states

| State | Code | Meaning | Content editable? |
|---|---|---|---|
| Rascunho | `draft` | Being written; may be incomplete | Yes (writers; inside a report, only the holder of the report's lock) |
| Pronta | `ready` | Complete, numbered `VULN-xxxx`, waiting to be sent | Yes (writers) |
| Enviada | `sent` | Released to the defense team; waiting for it to accept it (or accept the risk), then for an RVS ID | No: only internal notes and operators |
| Em correção | `fixing` | The defense team recorded the RVS ID and the fix is in progress | No (notes and operators) |
| Em reteste | `retesting` | The fix is ready; the red team checks it | No (notes and operators) |
| Corrigida | `fixed` | Closed: the fix was confirmed (or the defense team closed it without a retest) | No (notes and operators) |
| Risco assumido | `risk_accepted` | Closed: the defense team decided not to fix it, with a reason | No (notes and operators) |

*Accepted* is not a state. It is a mark on a sent vulnerability (`accepted_at`, `accepted_by`):
the defense team took it and an RVS ID is pending. On the defense team's pages, a sent vulnerability
appears in **Novas** before acceptance and in **Aguardando RVS** after it.

```mermaid
stateDiagram-v2
    [*] --> draft
    draft --> ready: Concluir (writers)
    ready --> sent: Enviar (admins)
    sent --> sent: Aceitar (defense)
    sent --> fixing: RVS ID (defense, after accepting; or an rvs:write key)
    sent --> risk_accepted: Assumir risco (defense)
    risk_accepted --> sent: Desfazer (defense)
    fixing --> retesting: Solicitar reteste (defense or writers)
    fixing --> fixed: Marcar como corrigida (defense)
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
| `draft` | **Concluir** | `ready` | Writers | Needs identifier, description and finding detail; assigns `VULN-xxxx` |
| `draft`, `ready` | Edit through the API | same | `vulns:write` key | Standalone only, not inside a draft report |
| `ready` | Edit, attach evidence | `ready` | Writers | |
| `ready` | **Enviar** | `sent` | **Admins only** | From the page, the Hub's *Ações* menu or the batch actions. If email delivery fails, it stays `ready`. |
| `draft` (in a report) | **Enviar** the report | `sent` (with every vuln of the report) | **Admins only** | Not while someone else is editing the report; a failed delivery leaves the report frozen until *Tentar novamente* |
| `sent` | **Aceitar** | `sent` (accepted) | Defense | Required before the RVS ID |
| `sent` | **Registrar RVS** | `fixing` | Defense (after accepting); `rvs:write` key (accepts as well) | The RVS ID is unique and never changes afterwards (except by an admin correction) |
| `sent` | **Assumir risco** | `risk_accepted` | Defense | Reason of at least 5 characters; allowed before or after accepting |
| `risk_accepted` | **Desfazer** | `sent` | Defense | Clears the reason; the team decides again |
| `fixing` | **Solicitar reteste** | `retesting` | Defense; writers | |
| `fixing` | **Marcar como corrigida** | `fixed` | Defense | Closes without a retest |
| `retesting` | **Aprovar reteste** | `fixed` | Writers | |
| `retesting` | **Reprovar reteste** | `fixing` | Writers | The defense team has to fix it again |
| any state after `ready` | **Ajustar status** (correction) | an earlier state: `ready`, `sent`, `fixing` or `retesting` | **Admins only** | Reason of at least 5 characters, audited. Clears the dates of the undone stages; before `fixing` it removes the RVS ID; before `sent` it removes the acceptance. Never back to `draft`. |
| any | Internal notes, operators, *Compartilhado com* | same | Writers | In any state, except in a report that is being sent |
| any | *No documento* (sections in the exports) | same | Writers | Not content: saved at once, no new version |
| any | Delete | — | Admins and Editor (todos); a restricted editor only what it created | Inside a draft report, under the lock |

A vulnerability **inside a draft report** has no life of its own. It is written and completed
under the report's lock and is sent with the report, never alone. Once the report is sent, each
of its vulnerabilities follows the table above independently.

## Who is notified

Each step that leaves work for someone creates a to-do in their bell (SPEC §20). The to-do clears
itself when anyone does the work.

| After | To-do | For |
|---|---|---|
| `draft` → `ready` (a person, or a tool creating it ready) | Pronta para envio | Admins |
| A tool creates a draft | Rascunho para concluir (or one line per batch) | Its operators |
| `ready` → `sent` (alone or in a report) | Nova vulnerabilidade / Relatório: N novas | Defense |
| `fixing` → `retesting` | Reteste solicitado | Its operators (else the report's, else the creator) |
| `retesting` → `fixing` | Reteste reprovado | Defense |
| `risk_accepted` → `sent` | Risco assumido desfeito | Defense (except whoever undid it) |
| Correction | Devolvida para *status* | Admins if it lands in `ready`, the red team for `retesting`, defense for `sent` or `fixing` |
| An email cannot be delivered | Falha no envio de e-mail | Admins |
