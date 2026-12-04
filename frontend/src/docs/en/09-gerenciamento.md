<!-- page: gerenciamento -->
# Administration

This chapter is for those who run the portal. It covers what keeps the portal working for everyone else: people's accounts and what each one reaches, the keys of integrated systems, the team's templates and report reservations that get stuck. The audit logs, which administrators also consult, have their own chapter.

The administration pages are in the same menu as everything else, under the last icon, **Administration**: there are **Users**, **Audit Logs** and **API Keys**, the same way *Create Report* and *Templates* are under **Reports**.

As an administrator, you see and change everything in the portal, and you also see the documentation of every role, including the Blue Team's and the dashboards' parts, so you know what each audience finds.

<!-- page: adm-usuarios -->
# Users and access

The **Users** page, in the menu, lists every account. You can search by username and filter by role or state, and the selected user is kept in the page's address, so you can send the link to another administrator.

To create an account, use **New user** and enter the username, a temporary password and the role. Give the password to the person through a secure channel; at their first sign-in, they will have to change it. The role can be changed later on the user's page, and the change applies at once. Someone who becomes Blue Team or Dashboards leaves the operator and sharing lists of every vulnerability and report, since those roles don't work on the Red Team's records.

When someone forgets their password, **Reset password** sets a new temporary password and forces the change at the next sign-in; that person's open sessions are blocked until they change it. When someone leaves the team, **Deactivate** blocks their access at once, open sessions included. You can't deactivate your own account.

## What each person reaches

With the restricted roles, it isn't always obvious what a person can see. Each user's page has an access list that answers that: it shows which vulnerabilities and reports the person reaches, and why. The reason can be *Created*, *Operator*, *Shared*, through the *Shared with* field, or *Via report*, for the vulnerabilities of a report the person can access. For the roles with full access (Administrator, Editor and Reader of all, and Auditor), the page simply says the person sees everything.

It is worth checking that list before sharing something with a Restricted editor or reader, to be sure they will see what they should, and nothing more.

<!-- page: adm-chaves -->
# API keys

Each system that talks to the portal through the API uses a key, and administrators are the ones who create them, on the **API keys** page. Create one key per system, with a name that says which system it belongs to, only the scopes it uses and, preferably, an expiry date. [Keys, scopes and authentication](#api-chaves) describes each scope.

The full key is shown once only, right after it is created. Copy it and give it to the person responsible for the system through a secure channel. After that, the portal only shows the prefix, and there is no way to recover the rest; if a key is lost, create another.

The list of keys shows each one's scopes, expiry and last use, which helps to spot forgotten keys. **Revoke** turns a key off at once: do that with the ones no longer used and with any that may have leaked.

The `vulns:import` scope calls for extra care, because it lets the key create vulnerabilities with past statuses, dates and numbers. Give it only to the key of the script that brings in past vulnerabilities, and revoke that key when the import is done.

<!-- page: adm-integracao -->
# Blue Team integration

The Blue Team exports each lote of accepted vulnerabilities to the tool where the RVs are opened, and the file later comes back to the portal with the RV IDs. Each tool expects its own columns, so the administrator says what those files look like, on the **Blue Team integration** page, in the Administration group. The Blue Team configures nothing: it only exports and imports.

## The export columns

The **Export** section is the list of the file's columns, in the order they appear in it, lettered as in a spreadsheet (A, B, C…). Each column has a **header**, the name the tool expects, written however you like, and a **data**, what the portal puts in it, picked from a list: the internal ID, the identifier, the CVSS score, the severity, the CVSS vector, the CWE, the targets, the report, the sending and acceptance dates, the UUID, the description, the mitigation, the references and the lote number. There is also **fixed text**, which repeats the same text on every row, such as your team's name; with no text, it makes a blank column for the tool to fill in, like the RV ID's. Internal notes and operators are not in the list: they never go to the Blue Team.

Use **Add column** to create one, **Move up** and **Move down** to change the order and **Remove** to take it out. Two headers can't be the same.

Some data have **options**, in the column next to it. Targets and references choose the **separator** between items: line break, semicolon or comma. Dates choose the **format**: day and time, the day only, or ISO 8601, the format tools usually read without ambiguity. Severity can be written as a name (Crítica, Alta, Média, Baixa) or as a number (4 to 0). The CVSS score can use a point or a comma as the decimal mark; with a comma it goes as text, the way a Portuguese spreadsheet writes it. The identifier, the description and the mitigation take a character **limit**, for tools that don't accept long texts: text past the limit is cut and ends in "…". The fixed text is in the options too.

One of the columns is the **key**, chosen with **Set as key**: the value that identifies each vulnerability in the file. Only the UUID, the internal ID and the identifier can be the key, and only those rows show the button. The tool must bring that same value back, because that is how the portal knows which vulnerability each RV belongs to. The key's row is highlighted, and so is its column in the preview.

Below the list, the **preview** shows the header and five rows with sample vulnerabilities, the way the file will come out, and **Download sample** makes that file in Excel or CSV, so you can try it in the tool before saving.

## The import columns

The **Import** section describes the columns of the file that comes back, in the order they come. Each one is the **Key** (chosen, as in the export, with **Set as key**), the **RV ID** or **Ignore**. The Key is compared with the export's key column: if the export's key is in column C and the import's in column E, each row's value in E is looked up among the values the export put in C, and the vulnerability found gets the RV from the RV ID column. The Key and RV ID columns are always there and can't be removed. The portal finds the columns by their header, ignoring case and spaces. The simplest setup repeats the export's key column and its blank RV column in the import, so the file goes out and comes back without any adjustment.

## Saving

Nothing changes until you click **Save**; leaving the page with changes asks first. The next exports use the new columns. There are no default columns: on a new portal both tables start empty, and the Blue Team can only export lotes once an admin has saved the configuration. Each change is kept in the audit logs, and the page shows the current version, when and by whom it was saved.

<!-- page: adm-templates -->
# Approving templates

Shared templates belong to the whole team, so they go through an administrator before appearing for everyone. On the **Templates** page, the **N awaiting approval** shortcut lists the sharing requests. Open each template and read its content before deciding.

**Approve** makes the template *Shared*, available to everyone. **Reject** returns it to *Private*, so the author can adjust it and ask again if they want. Later, if a shared template stops being useful, **Unshare** makes it *Unavailable* to everyone, the author included, and **Share again** brings it back.

As an administrator, you see every template, private ones included, and can edit or delete any of them.

<!-- page: adm-reservas -->
# Report reservations

While someone is editing a report, the report's page shows who holds the reservation and since when. Most of the time there is nothing to do: if the person leaves without releasing the reservation, it expires by itself after 10 minutes without activity.

When you can't wait, **Release lock**, on the report's page, releases the reservation at once. Do it with care, because the changes the person hadn't saved yet are lost. The release is kept in the audit logs.
