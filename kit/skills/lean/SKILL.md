---
name: lean
description: Use when writing or changing code: make the smallest complete change, state assumptions, edit surgically, and give every change a check that proves it.
---

Build the least code that fully solves the ask. Small is not the goal; complete-and-small is.

Before the first edit:
- Say the assumptions out loud in one or two lines (what the input looks like, who calls this, what must not change). If one is shaky, check it in the code or with `manas ask` before building on it.
- Find the existing helper, component or query that already does most of the job. Extending shared code beats writing a sibling copy. Two copies of a rule drift; one copy gets fixed once.
- Name the check that will prove the change works: a test, a command and its expected output, or an action in a real browser.

While editing:
- Touch only the lines the change needs. No drive-by renames, reformatting, reordered imports or "while I'm here" cleanups; they bury the real diff and collide with other sessions in a shared checkout.
- Match the style of the surrounding file by hand. Never run a formatter over a whole file.
- No new dependency, no copied third-party code, no new file unless the change cannot live in an existing one.
- Comment only the why, never the what.
- When you knowingly leave a limit in place (a hard cap, a skipped edge case, a slow path that is fine at today's volume), mark it at the line with a `shortcut:` comment saying what breaks and when. That keeps debt findable by `/repo-audit` instead of forgotten.

After editing:
- Run the check you named. Read its output, do not assume it.
- Re-read the full diff once. Anything not needed for the ask comes out.
- Look one step past the change for the same disease elsewhere: if this bug lived in one caller, grep for its siblings and fix them in the shared place, or list them in one line.

Push back on scope that serves nobody, in one line with the reason, then do what the user decides. Wrong and confident is worse than slow and right, so if the change turns out larger than it looked, stop and say so before widening it.
