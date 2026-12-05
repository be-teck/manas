---
name: write-plan
description: Use when a decision is settled and the work needs steps: write a plan listing files touched, tests, how each step is proven, the model per step, and rollback.
---

Turn a settled decision or signed design into a plan another session could run without asking anything.

Read first: the decision note or `docs/design/<slug>.md`, and the actual files you expect to touch. Plans written from memory of the code name files that moved and functions that were renamed.

Save the plan to `~/.claude/plans/<slug>.md` (or the current job folder), never inside a repo. Shape:

**Header** (three lines): goal in one sentence; cost class S/M/L; what will not be done.

**Steps**, numbered, each small enough to finish and prove in one sitting:
- What changes, in one line.
- Files touched, by path, with the function or section. Say "new file" only when it truly cannot live elsewhere.
- Depends on: earlier step numbers, or "none" (independent steps can later run in parallel).
- Model: the cheapest that can do it. Mechanical edits, renames, extraction: small model. Ordinary feature code: mid model. Schema, money, auth, concurrency, anything subtle: top model.
- Proof: the exact command and the output that means pass, or the browser action and what must be seen. "Looks right" is not proof.
- Test: the failing test to write first, when behaviour changes (see `test-first`).

**Data and migrations**: any schema change gets its own step, written to run safely on live data, with the query that shows it worked and the one that undoes it. Strip comment lines before any SQL is split on semicolons.

**Rollback**: per risky step, how to undo it (revert which files, which migration down, which release to point back to).

**Release**: the steps only the user does (deploys, secrets, dashboards) listed separately for `/human-steps`. The changelog entry is written before any deploy.

**Risks**: one line each, with the step that guards it.

Rules while planning:
- One step, one concern. If a step needs "and", split it.
- Order by risk: the part most likely to kill the plan goes first, so a wrong assumption costs one step, not ten.
- Visual work: the hero at full quality is step one, shown to the user before plumbing.
- Every clock, cron and date is local time.
- Concurrent sessions may share one checkout: name the files so the runner commits only its own.

End with one line: the first step to run and its proof. Run it with `/run-plan` when the user says go.
