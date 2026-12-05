---
name: security-audit
description: Use when you type /security-audit for a static, read-only security review of one project, scoped and budgeted, with findings kept outside git and iCloud.
disable-model-invocation: true
---

Static review only: read code, config and history. Never send a request to a live system, never run an exploit, never read a secret's value.

**Set up.** Agree the scope in one line (project, folders, which classes below). State the budget: at most four subagents, each with one class and a disjoint file set; small model for inventory, top model for judging. Pick run directory `~/.claude/audits/<project>/run-<N>` (next free N). Read the previous run's findings and `manas ask "<project> security"` so fixed items are re-checked, not re-discovered.

**Attack classes.**
- Next.js: server actions and route handlers without an auth or role check; trusting client-sent ids or prices; data leaking via props or caches across users; open redirects; unsafe HTML rendering.
- Postgres: string-built SQL, raw query helpers, missing row ownership filters, migrations that grant too much, money and status updates without a transaction.
- WhatsApp and mail inbound: trusting the raw From, sender spoofing, bare digit replies that trigger actions, unsigned action links, message text reaching commands or queries.
- LLM tool use: inbound text, documents or web pages reaching a model that can call tools (prompt injection), tools that write or send without a human step, sensitive data routed to a provider outside the allowed list, model output used as code or SQL.
- Auth and session: cookie flags, session fixation, missing expiry, sudo or step-up gates bypassable, role checks done in the UI only, rate limits on login and codes.
- File upload: type checks by name only, path traversal, files served from the app origin, size limits, parsers run on untrusted files.
- SSRF: any fetch of a user-supplied or record-supplied address, proxies, preview and link-unfurl features, access to loopback or metadata addresses.
- Secrets in repo: committed env files, keys in history, tokens in logs or client bundles. Report file and commit only; never print the value.
- VPS and Caddy: ports bound to all interfaces, admin endpoints exposed, missing headers, directory listing, tunnels and their reach, service users with too much access.
- Supply chain: new or unpinned dependencies, install scripts, downloads piped into a shell, packages with known advisories, vendored code of unknown origin.

**Each finding:** class, file and line (or config path), the attack in one sentence as an attacker would do it, why it works, severity (critical, high, medium, low), confidence, and the fix in one or two lines. A finding without a reachable path is a note, not a finding.

**Write** `findings.md` and per-class notes into the run directory. Nothing goes into the repo, git, iCloud folders, chat transcripts beyond the summary, or any outside service. Never published, never filed as an issue.

**Reply** with one line (counts by severity), the critical and high items in a line each, and the run path. Fixes go through `write-plan` after the user picks them; secret rotation goes to `/human-steps`.
