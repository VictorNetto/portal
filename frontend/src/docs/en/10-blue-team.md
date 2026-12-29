<!-- page: blue-team -->
# The Blue Team in the portal

The Red Team finds vulnerabilities, and the Blue Team decides what to do with them. The portal is where the two meet. Each vulnerability the Red Team sends reaches you, and for each one you say what will happen. Either it will be fixed, and then you **accept** it and record the **RV ID** opened for the fix, or it won't, and you **accept it without fix**, explaining why. From then on, the portal follows the fix until a retest confirms the problem is gone.

## Signing in

The first time, use the temporary password the portal's administrator gave you; the portal asks for a new password before going on. Once you are in, the menu on the left has a section for each stage of the work, explained in [The sections and the vulnerabilities](#def-secoes). They sit in three entries: **Received**, one page with two tabs, *New* (in blue) and *Awaiting RV* (in amber), like the tabs in Operations; **In progress**, with *Being fixed* (in teal) and *Retesting* (in gold); and **Closed**, also with two tabs, *Fixed* (in green) and *Accepted without fix* (in slate). The ☰ button at the top shows the names; with the menu closed, hover over an icon. In the top right corner, the button with your user holds the language, this documentation, your profile, the session time and the button to sign out.

## What you see

You only see the vulnerabilities the Red Team has already sent. Drafts, the Red Team's internal notes, the operators' names and the content of reports are left out: what reaches you is what was delivered, with the evidence.

## Confidentiality and record

Vulnerabilities and evidence are **confidential**. Don't copy them to channels outside the organisation's authorised systems.

The portal keeps a record of who did what and when: sign-ins, vulnerabilities and attachments opened, acceptances, RV IDs recorded, retests requested, vulnerabilities marked as fixed, accepted without fix, and decisions undone. The Red Team and the auditors consult that record.

<!-- page: def-sessao -->
# The session

A session in the portal ends for one of two reasons: **1 hour** after signing in, or earlier, after **15 minutes without activity**. Your user menu shows both limits, as **Session mm:ss / mm:ss**. Two minutes before the inactivity limit, the portal asks *"Are you still there?"*, and **Stay signed in** starts the count again.

After five failed sign-in attempts within 15 minutes, the account is locked for a few minutes. If you forgot your password, ask the portal's administrator to reset it.

<!-- page: def-secoes -->
# The sections and the vulnerabilities

Each vulnerability sits in a section of the menu, according to the stage it is at, and each section stands for a decision waiting for you, or for none.

**New** holds the vulnerabilities the Red Team sent that nobody on the Blue Team has accepted yet. That is where the work starts: for each one, you decide between **accepting** it and **accepting it without fix**. Those accepted together form a **lote** and move to **Awaiting RV**, where the lote is exported to the tool that opens the RVs and waits until the RV IDs are recorded; there you can still accept it without fix, if you change your mind. With the RV ID recorded, the vulnerability goes to **In progress**, in the *Being fixed* tab, where it stays while it is fixed; there, when the fix is ready, you request the retest or mark it as fixed. While the Red Team retests it, it sits in the *Retesting* tab, for reference only. Those the retest confirmed are in **Fixed**, for reference only. And those the Blue Team decided not to fix are in **Accepted without fix**, from where the decision can be undone.

The lists show, for each vulnerability, the identifier, the state, the CVSS (red from 7, orange from 4 to 6.9), the originating report, when it was received and the RV ID, fifty vulnerabilities per page. *Awaiting RV* shows lotes instead of a single list, as [Accepting, exporting and recording the RV ID](#def-aceitar) explains. Click a row to open the vulnerability.

## A vulnerability's page

At the top of the page are the title, the state and the **internal ID**, such as `VULN-0042`, which identifies the vulnerability in any conversation with the Red Team. Just below, the **timeline** shows when it was received and each later stage, with the RV ID or the reason it was accepted without fix. Then come the general information (CWE, CVSS, CVSS vector and the originating report), the **Targets**, that is, the assets it was found on (IPs, domains, URLs), the **Description**, the **Finding details** and the **Mitigation / Solution**, with the evidence images in the text itself, and finally the **References** and the **Attachments**, which you save with **Download**.

The action buttons are in the top right corner and change with the stage. The path at the top, such as *New › title*, goes back to the section you opened the vulnerability from.

<!-- page: def-aceitar -->
# Accepting, exporting and recording the RV ID

Starting the fix takes three steps. **Accepting** tells the Red Team the vulnerabilities were received and will be dealt with, even before there is a ticket for them. **Exporting** takes the accepted ones to the tool where the RVs are opened. And **recording the RV ID** links each vulnerability to its ticket, and the fix begins.

## Accepting: a lote

In **New**, select the vulnerabilities that will be dealt with together, as many as needed, and use **Actions › Accept**. They form a **lote** and move together to *Awaiting RV*, with your name and the date of acceptance. Accepting a single vulnerability, with the **Accept** button on its page, makes a lote of one. If you accept three times, with 5, 1 and 152 vulnerabilities, *Awaiting RV* will have three lotes, with 5, 1 and 152.

## The lote in Awaiting RV

*Awaiting RV* shows one block per lote, newest first, with the total of vulnerabilities and the date they were accepted. Click a lote's header to see its vulnerabilities; with a filter on, lotes show open, only with the vulnerabilities that match, and lotes with none are hidden.

**Export** makes the file, in Excel (`.xlsx`) or CSV, with one row per vulnerability, for the tool that opens the RVs. The file's columns are the ones the admin set in the Blue Team integration; until they are set, exporting is not available. A lote is always exported whole, whatever the filter: you can't export part of a lote, nor put lotes together in one file. The file can be downloaded again whenever needed.

To take a vulnerability out of its lote, select it and use **Actions › Take out of the lote**: it goes back to *New*. **Cancel** does the same with the whole lote, and a file already exported from it no longer applies.


## Importing the RVs

Once the tool has opened the RVs, use **Import**, next to **Export**, and choose the file it gave back, in Excel (`.xlsx`) or CSV. The portal finds the key column and the RV ID column in the file by the headers the admin set, and compares each row's key with the one the export wrote for the lote's vulnerabilities. Each vulnerability found that is still waiting gets its RV and moves to *Being fixed*, exactly as if the ID had been typed in.

Rows that can't be applied are left out, and the portal shows a list with each one and the reason: the key is not a vulnerability of this lote, the RV ID already belongs to another vulnerability, the same ID appears for two vulnerabilities, and so on. The file's other rows are applied as usual. A row with no RV ID is not an error: the vulnerability keeps waiting in the lote. So you can import the same file again once the tool has opened the missing RVs; what was already recorded is recognized and doesn't change.

A file that can't be read, or that lacks the key or the RV ID column, is refused whole, and nothing changes.

## The RV ID

The RV ID can also be recorded by hand on the vulnerability: open it and enter the **RV ID**, or select several and use **Actions › Record RV**. It moves to *Being fixed*, under *In progress*, and the fix begins; the lote keeps those still waiting, and disappears once all have their RV ID. You have to accept before recording the RV ID.

Each vulnerability has its own RV ID. An ID already used on another vulnerability is refused, and the message says which vulnerability has it. Case and spaces don't count in the comparison: `RV-1` and ` rv-1 ` are the same ID.

The ID can't be changed once recorded. If you recorded a wrong ID, ask the Red Team to correct it: an administrator returns the vulnerability to *New*, and you accept it and record the right ID.

<!-- page: def-risco -->
# Accepting without fix

Not every vulnerability will be fixed. The system may be about to be retired, there may be a control that compensates for the flaw, or the business may decide to live with it. In those cases, instead of accepting, use **Accept without fix**, in *New* or in *Awaiting RV*; in a lote, the vulnerability leaves it.

The portal asks for a reason, at least five characters long, and it is required: it is the record of why that flaw still exists, and the Red Team sees it in the timeline. The vulnerability goes to **Accepted without fix**, and its path ends there, as if it had been fixed. A report counts as completed when all its vulnerabilities are fixed or accepted without fix.

If the decision changes, open the vulnerability in *Accepted without fix* and use **Undo accept without fix**. It goes back to *New*, even if it had been accepted, and is accepted again in a lote. The earlier reason isn't lost: it stays in the audit record.

<!-- page: def-lote -->
# Several vulnerabilities at once

A report usually brings many vulnerabilities, and dealing with them one by one would be slow. In the sections with actions (*New*, *Awaiting RV*, *Being fixed* and *Accepted without fix*), you can act on several at once.

To choose the vulnerabilities, tick the boxes to the left of the rows; the header box ticks the whole page. When the filter finds more vulnerabilities than fit on one page, ticking the whole page offers **Select all N**, which selects every one the filter finds, across all pages; **Clear selection** undoes it. There is also a shortcut for the most common case: clicking a report's name selects all of its vulnerabilities in the section, across every page and within the current filter, and a second click clears the selection. In *Awaiting RV*, the box on each lote's header selects its vulnerabilities. With the selection made, click **Actions** and choose; the menu only shows what the section allows.

**Accept**, in *New*, turns the whole selection into a single lote, as [Accepting, exporting and recording the RV ID](#def-aceitar) explains. The other actions only ask for a confirmation: **Take out of the lote**, **Request retest**, **Mark as fixed** and **Undo accept without fix**. Requesting a retest and marking as fixed only apply to vulnerabilities being fixed; those being retested are skipped. **Accept without fix** asks for a reason, which applies to all the selected ones.

**Record RV** is different, because each vulnerability has its own ID. The action opens a form with one line per vulnerability, with the internal ID, the title and a field for the RV ID. Fill in what you have; blank fields are left for later. IDs repeated in the form, or already used on another vulnerability, are pointed out on their line, and the lines recorded leave the form, so you see what is left.

At the end of any action, the portal says how many vulnerabilities were handled, how many were skipped because the action didn't apply to them and how many failed, with the reason for each failure.

<!-- page: def-filtros -->
# Filters

Each section has the **Filter** box at the top. Free text searches the vulnerability's identifier; to filter by something else, write a key, a colon and a value. Type `/` to see the available keys.

| Filter | Shows |
|---|---|
| `cvss:7` | Those with a CVSS of 7 or more |
| `report:Data` | Those from a report whose name contains the text; `report:none`, those that didn't come from a report |
| `target:10.0.0.5` | Those with a target (IP, domain, URL) that contains the text |

There is no status filter: each tab already holds the vulnerabilities of a single status.

Several terms combine, and all of them must hold at once. A `-` before the key excludes what matches. The value runs up to the first space, so for values with spaces, use quotes: `report:"Data Center Network"`. Each section starts with no filter.

## Dates

**More filters…**, at the end of the `/` menu, holds the date filters: `sent` (received), `accepted` (accepted), `fixing` (start of the fix), `retesting` (retest requested), `fixed` (fixed) and `risk` (risk accepted). The value says the period.

`sent:7d` means in the last seven days, today included, and in the same way `m` counts months and `y` counts years. A date on its own means that whole period: `fixed:10-2026` is October 2026, and a date can also be a day (`05-10-2026`), a year (`2026`), a semester (`26S1`) or a quarter (`26T3`). Two dots make a range, both ends included, as in `fixed:01-09-2026..30-09-2026`, and an empty end leaves it open, as in `sent:01-10-2026..`.

A `-` inverts the period: `-sent:15d` shows those received more than fifteen days ago, a good filter for the *New* section.

<!-- page: def-depois -->
# After the RV ID

With the RV ID recorded, the vulnerability stays in **Being fixed**, under *In progress*, while it is fixed. The team responsible works on the fix and, when it is ready, you open the vulnerability and choose one of two paths.

The normal path is **Request retest**, so the Red Team checks whether the fix works. If the retest passes, the Red Team moves the vulnerability to *Fixed*. If not, it goes back to being fixed, and you request a new retest once the team fixes it again.

When a retest isn't needed, **Mark as fixed** takes the vulnerability straight to *Fixed*, without the Red Team's check. That choice is recorded.

Each vulnerability's timeline shows when it was received, put in fixing and fixed. The retest has no step of its own: while it happens, the highlighted step is still *Fixing*.

<!-- page: def-notificacoes -->
# Notifications

The bell in the top right corner, next to the button with your user, is the team's to-do list: it tells you when there is something for the Blue Team to do, and the number on it says how many you haven't seen yet. Click it to see the list, with the ones to do at the top and the recently done ones below; clicking a notification marks it as read and opens the queue the work is in, already filtered: a report's new vulnerabilities open *New* with `report:` and the report's number; a failed retest opens *Being fixed*. A notification already done opens the vulnerability.

The team is told when **new vulnerabilities** arrive to be accepted, with or without fix: one to-do per report, with the number of vulnerabilities, or one per standalone vulnerability. It is also told when a **retest fails**, and the vulnerability must be fixed again; when an **accept without fix is undone**, and it must decide again; and when an administrator **moves a vulnerability back** to *New* or *In progress*, for example so that a wrong RV ID can be recorded again.

Since the team works together, every member gets the same to-dos, except whoever took the action, and a to-do resolves itself, for everyone, when someone on the team does what it asked for. A report's to-do is resolved when all its vulnerabilities have been accepted, with or without fix. To-dos done more than 30 days ago leave the list.
