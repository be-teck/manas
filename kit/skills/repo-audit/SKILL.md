---
name: repo-audit
description: Use when you type /repo-audit to get a read-only ranked report on a repo: bugs, load risks, untested risky code, shallow modules, dead code and shortcut debt.
disable-model-invocation: true
---

Read the repo, change nothing, and hand back a short ranked list of what is most worth fixing.

**Scope first.** Ask nothing if the user named a folder or module; otherwise audit the whole repo but say so and give the cost class (a full read of a large repo is L). State which model reads which part: small model for inventory and grep work, top model for judging findings. At most three subagents, each with a disjoint set of folders and a written brief; read their raw notes yourself before ranking.

**Read-only means read-only.** No edits, no formatters, no installs, no migrations, no commits, no running anything that writes. Running the existing test suite or type check is allowed if it writes nothing outside its cache.

**Inventory.** Tree, entry points, routes, jobs and crons, schema, the biggest and most-changed files (`git log` stat), the test layout. Use `manas ask "<repo name>"` to pick up known traps and past audits so you do not re-report fixed items.

**Look for, in this order of weight:**
1. Bugs: wrong logic, unhandled errors, race conditions, timezone use that is not local time, money arithmetic in floats, records that can contradict each other.
2. Load and failure risks: queries in loops, unbounded reads, missing indexes on hot filters, work done per request that should be cached, jobs that can overlap, retries without limits.
3. Risky code with no test: money, auth, permissions, migrations, anything that sends messages.
4. Shallow modules: thin wrappers that only pass calls through, the same rule written in several places, interfaces wider than their callers need.
5. Dead code: unused exports, unreachable branches, flags that are always one value, files nothing imports.
6. Debt already marked: every `shortcut:` comment, with whether its stated limit is now close.

**Every finding** carries: file and line, what is wrong in one line, the evidence (the code, the query, the call chain), the impact, and a fix size (S/M/L). No finding without a location. Mark confidence where you are not sure; never pad the list.

**Rank** by impact times likelihood, then by cheapness of fix. The top five get a short paragraph each; the rest one line.

**Write** the report as Markdown to `~/.claude/audits/<project>/repo-<N>.md` (next free N), outside git and iCloud. Never into the repo, never published anywhere.

**Reply** with one line (how many findings, how many serious), the top three in a line each, and the report path. Fixes happen only when the user picks them, through `write-plan`.
