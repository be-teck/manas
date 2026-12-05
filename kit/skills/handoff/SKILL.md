---
name: handoff
description: Use when you type /handoff to compact this session into a handoff note: state, files, decisions, open items and the exact next step, so a fresh session continues cold.
disable-model-invocation: true
---

Write a note a fresh session can pick up with zero questions to the user. It replaces the transcript, so it must carry everything that matters and nothing that does not.

**Where.** The current job folder if there is one (`~/.claude/jobs/<id>/handoff.md`), otherwise `~/Manas/vault/sessions/<YYYY-MM-DD>-<slug>.md` with the local date. Never inside a repo; agent notes are never committed or deployed.

**Gather before writing.**
- `git status` and `git diff --stat` for every repo touched. Separate this session's files from files other sessions changed in the same checkout.
- What was proven, with the evidence paths; what was changed but not proven.
- Anything running in the background, any server started, any temp file left behind.

**Shape** (keep it under a page):
1. Goal: one sentence, in the user's terms.
2. State: done and proven / changed not proven / not started. One line per item.
3. Files: path and what changed, this session only.
4. Decisions taken, with the user's words quoted where they decided, and `[[slug]]` links to notes they rest on.
5. Dead ends: what was tried and why it failed, so nobody repeats it.
6. Open items on the user: logins, secrets, approvals, deploys. Point to `/human-steps` output if made.
7. Next step: the single exact action to take first, with its proof command.
8. Cautions: traps hit this session (shared checkout, local vs production data, a flaky probe).

**Rules.**
- Facts only, each one checked now, not recalled. Re-run the quick checks rather than copying old results.
- No secrets, tokens, cookies or personal numbers in the note. Redact log lines before quoting.
- Use absolute paths and local times.
- If something durable was learned (a rule, a trap, a decision that will matter next month), offer to save it as a memory or brain note too; the handoff itself is for the next session, not forever.

**Reply** with one line and the note's path. Optionally hand the user the resume line for the next session: the folder to `cd` into and what to paste first.
