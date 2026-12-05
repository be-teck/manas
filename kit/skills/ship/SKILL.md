---
name: ship
description: Use when you type /ship to release a project: refuses unless the design is signed and the evidence covers every check, then lists exact release steps and waits.
disable-model-invocation: true
---

The gate between built and live. It refuses more often than it ships, by design.

**Gate, in order. Any failure stops here with one line.**
1. Find `docs/design/<slug>.md`. Missing: "No design; run /project first."
2. Read its status. Not `signed`: "Design is <status>, not signed; nothing ships."
3. Find `docs/design/<slug>.evidence.md`. Missing: "No evidence; the builder has not recorded proof."
4. Take every acceptance check in the design and find its evidence entry: the action performed, the real output, and a screenshot path on disk for anything visual. Open each screenshot path to confirm the file exists. Any check without real evidence: "Check <n> (<name>) has no evidence; not shipping." Name all failing checks in one reply, then stop.
5. Confirm the evidence is newer than the last code change to the files it covers (`git log` on those paths). Stale evidence counts as missing.

**When the gate passes**, write the release steps, exact and in order, without running any outward-facing one:
- What is being released: files changed since the last release, from git, this project only. Files other sessions changed in the same checkout are named and excluded unless the user says otherwise.
- Pre-release: the build and type check, run now, output read. The changelog entry written first, and the deploy procedure from the brain (`manas ask "deploy"`).
- The release commands themselves, with absolute paths and the target host, ready to paste.
- How to confirm it is live: the running build id read from the server and the hero action performed in a real browser against the live site, screenshot to disk.
- Rollback: the exact command and the release it returns to.
- After: update the estate console entry and the ledger where the project is listed.

**Wait.** Deploys, pushes, publishes, DNS changes and any message to people need the user's go for that action. Local, reversible steps (a build) you may run. If they say go, run only the steps they approved, read each output, and stop at the first failure with the rollback line.

**After release** verify live yourself as written above, then have the designer set `status: shipped` with the local date and time and the release id. Reply in one line: shipped or not, the release id, the proof path.
