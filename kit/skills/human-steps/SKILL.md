---
name: human-steps
description: Use when you type /human-steps to get a copy-paste checklist of the steps only they can do: logins, secrets, dashboards, approvals, deploys. Never handles a secret.
disable-model-invocation: true
---

Some steps are the user's alone: anything needing their login, a secret, their phone, a paid dashboard, a deploy, or a message sent in their name. Turn them into a checklist they can run without thinking, in the fewest taps.

**Collect.** From the current plan, design, handoff or session, list every step that is blocked on them. Drop anything you can do yourself; never hand them work that is yours.

**Order** by dependency, then by where they will be (all terminal steps together, all dashboard steps together, all phone steps together).

**Each step:**
- One line saying what and why ("Rotate the mail password; the old one appeared in a log").
- Where: the app, the dashboard page by its menu path, or the terminal and the exact folder.
- The exact command in a code block, ready to paste, with absolute paths. For secrets, the command reads the value from their keyboard or their own store and writes it straight to its destination, so it never appears in chat, a file you can read, shell history or a log. Example shape: a prompt-for-input command piped into the tool that stores it.
- What they should see when it worked, so they know without asking.
- What to send back, if anything ("reply done", or the non-secret output line). Never ask them to paste a secret, a token, a code or a password into chat.

**Rules.**
- You never read, open, print, move or store a credential, even if a file seems to offer it. If a step seems to need you to see one, redesign the step.
- Outward-facing actions (deploys, publishes, DNS changes, messages) are listed for them, never done from here without their go for that action.
- Times in local time. Mention cost if a step spends money.
- Check each command before handing it over: right host, right path, right flags, dry-run first where the tool has one. A wrong command they run is your bug.

**Format.** A numbered checklist, nothing before it but one line ("4 steps, about 5 minutes, all on the Mac"). Nothing after it but what you will do once they reply.

Save a copy beside the plan or in the job folder, so the list survives the session. When they report a step done, verify its effect yourself where you can (the service responds, the setting is on) before ticking it.
