<!-- page: primeiros-passos -->
# Getting started

Before recording your first vulnerability, it helps to know the ground: how to sign in, how the portal is laid out, how long a session lasts and what your role lets you do. This chapter covers those points. If you have been using the portal for a while, you can move on to the next chapter and come back here when you need to.

<!-- page: inicio -->
# Signing in and finding your way

The first time, sign in with the username and temporary password the administrator gave you. Before showing anything else, the portal asks for a new password, and the same happens whenever an administrator resets your password. Choose the new password on your **Profile**, which opens by itself at that moment, and the portal lets you through.

Once you are in, the screen has two fixed areas. On the left is the menu, with an icon for each area of the portal. The ☰ button at the top opens the menu with the names spelled out; with the menu closed, hover over an icon to see what it is. Some areas have more than one page: under **Reports**, for example, are *Create Report* and *Templates*, and you pick one by hovering over the icon.

In the top right corner is the button with your user. It holds what belongs to no area in particular: the portal's language, this documentation, your profile, the time left in your session and the button to sign out.

The menu only shows what your role lets you use. If an area someone mentioned doesn't appear for you, it isn't a mistake: you don't have access to it. [Roles and access](#papeis) explains what each role sees.

<!-- page: sessao -->
# The session

For security, a session in the portal doesn't last forever. It ends for one of two reasons: **1 hour** after signing in, however you use it, or earlier, after **15 minutes without activity**. Moving the mouse, typing or scrolling counts as activity, in any open tab of the portal.

Your user menu shows both limits side by side, as **Session mm:ss / mm:ss**. The first is the time until the session ends for inactivity, and the second, the time until the hour is up. The portal also warns you before each one. Two minutes before the inactivity limit, the question *"Are you still there?"* appears, and clicking **Stay signed in** starts the count again. Five minutes before the hour is up, the portal asks you to save whatever you are editing, because that limit can't be extended.

If the session ends while you have unsaved changes, nothing is lost straight away. The page stays open and the portal asks for your password again; once you are back in, save as usual. If you would rather abandon what you were doing, **Discard and leave** ends it without saving.

After five failed sign-in attempts within 15 minutes, the account is locked for a few minutes. If you forgot your password, ask an administrator to reset it.

<!-- page: perfil -->
# Your profile and your name

Your **Profile**, in your user menu, shows who you are to the portal: your username, your role and the names others know you by. It is also where you change your password and pick the **theme**: **Light**, **Dark** or **Same as system**, which follows your computer's light or dark mode. The theme applies to the browser you chose it in, like the language.

Your **username** is what you type to sign in. It may be an email address, an employee number or any other identifier your organisation uses. Only an administrator sets it, and it doesn't change afterwards.

Besides the username, you have two names, and each appears in a different place. Your **full name** goes into the documents that leave the portal, such as the list of operators in a report's PDF, so it should be your formal name. Your **display name** is how colleagues see you inside the portal: in a vulnerability's operators, in the notice of who is editing a report, as the owner of a template. If the display name is empty, the portal uses the full name; if both are empty, it uses the username.

To change a name, edit the field and click **Save**. Leaving a field blank and saving clears that name. In search and in filters such as `operator:`, both your name and your username find you.

<!-- page: papeis -->
# Roles and access

Everyone in the portal has a **role**, set by an administrator, and the role decides what they see and what they can change. Most of the team works with access to everything. The restricted roles exist for people who should only see part of the work, and two roles serve audiences outside the Red Team.

| Role | Sees | Can |
|---|---|---|
| **Administrator** | Everything | Everything, including **sending** vulnerabilities and reports (only they send) and managing users, API keys and the sharing of templates |
| **Editor (all)** | Everything | Create and change any vulnerability or report, up to having it ready to send |
| **Reader (all)** | Everything | Only look |
| **Auditor** | Everything, and the audit logs too | Only look |
| **Restricted editor** | What they created, what they are an operator of and what was shared with them | Create vulnerabilities and reports, change what they created or operate, delete only what they created |
| **Restricted reader** | What they created, what they are an operator of and what was shared with them | Only look |
| **Dashboards** | Only counts, never the vulnerabilities | Build dashboards and TV links |
| **Blue Team** | Only sent vulnerabilities, without internal notes, operators or reports | Accept each one, record the RV ID or accept the risk |

The restricted roles depend on two fields of each record. **Operators** are the people who work on the finding or the operation. **Shared with** is a list of people who may follow the record without working on it. For a Restricted reader to see a vulnerability, for example, add them to *Shared with*. A report's vulnerabilities follow the report's access: whoever sees the report sees all of them.

Blue Team and Dashboards accounts are different from the others. They don't enter the Red Team's areas, and each has its own part of this guide, which only they and administrators see.

<!-- page: notificacoes -->
# Notifications

The portal doesn't tell you everything that happens: each record's timeline already tells that story. It tells you when **you have something to do**. The bell in the top right corner, next to the button with your user, is your to-do list, and the number on it says how many you haven't seen yet.

Click the bell to see the list. At the top are the ones **to do**; below, the ones **recently done**, struck through and marked *Done*. Clicking a notification marks it as read and opens the work it asks for together with the rest of the same kind: a retest request opens Operations with the filter `status:retesting operator:` followed by your username, that is, every retest waiting for you, with the notification's vulnerability already open in the details panel; a batch opens its vulnerabilities still in draft or ready. The filter stays in the **Filter** box, where you can change or clear it. A notification already done opens the record. **Mark all as read** clears the number but resolves nothing: the to-do stays on the list until it is done.

Each line says only the fact, such as *Retest requested* or *Ready to send*, with the vulnerability's title right below and when it happened. To-dos of the same kind become a single line with the total, such as *3 retests requested*, which shows the first two titles and how many more there are; clicking it opens the list with all of them and marks them read.

## A to-do resolves itself

You don't have to dismiss a notification. When someone does what it asked for, it moves to *done*, for everyone who received it. If two operators get a vulnerability's retest request and one of them does it, the to-do leaves both lists. And nobody gets a to-do for what they just did: whoever requests a retest isn't told to retest.

## What reaches you

The Red Team's to-dos go to the vulnerability's operators, or, if it has none, to its report's operators, or to whoever created it. People who only follow a record, through *Shared with*, don't get to-dos.

The most common request is to **retest**: the Blue Team says the fix is ready, and the to-do lasts until someone passes or fails the retest. When a tool records findings through the API, they need a **review**: a vulnerability created as a draft asks you to review and complete it, and a whole run, grouped in a batch, becomes a single to-do with the number of vulnerabilities, resolved when none of them is a draft or ready any more. When an administrator **moves a vulnerability back** to draft or retesting, you get the reason and what to do again.

Since only administrators send, the sending to-dos are theirs: each vulnerability that becomes **ready**, completed by someone or created ready by a tool, or moved back to ready, asks an administrator to send it. Administrators are also told when **an email cannot be delivered**: it is a single line, *Email delivery failed*, that counts the failures in a row, shows the last email's subject and, on hover, the error; it goes away when an email is delivered again. A report whose sending failed keeps its notice and the button to try again on its own page.

To-dos done more than 30 days ago leave the list. A notification about a record that was deleted, or that you can no longer open, also disappears, so none leads to an empty page.
