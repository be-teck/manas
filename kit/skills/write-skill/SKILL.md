---
name: write-skill
description: Use when you type /write-skill to write or revise a skill, agent file or the kit contract under the house rules, then scan it before anything loads it.
disable-model-invocation: true
---

A skill is a prompt that loads into every future session's choices, so it is written like code: small, exact, reviewed.

**Decide first.**
- Is this really a skill? A rule that must hold every turn belongs in the kit contract (the always-loaded rules file, a few lines). A rule that must be enforced belongs in a settings deny rule or a guard. A one-off belongs in a plan. A skill is for a repeatable method used now and then.
- Check that no existing skill already covers it; extend that one instead.
- Pick the name: short, a verb or noun phrase, never one of the built-in names (debug, verify, code-review, simplify, security-review, run, loop, batch, init).

**The house rules every skill follows.**
1. One file, `<name>/SKILL.md`, in the kit's skills folder; installed later by the kit. No scripts, hooks, servers, packages or tool configs beside it.
2. Written fresh in our own words. Never copy or paraphrase closely from any outside skill pack, including old backups.
3. Never instructs publishing: no issue, pull request or secret commands on hosted git, no pushes, no uploads, no links to fetch.
4. Secrets are the user's: never read, moved, printed or stored; the skill hands them a ready command instead.
5. Short: frontmatter description one line, starting "Use when", under 200 characters; body roughly 150 to 500 words.
6. Anything that reads a whole repo, spawns agents or acts outward is `disable-model-invocation: true`, so it runs only when you type it.
7. Names avoid the built-ins.
8. House rules baked in where they apply: local time, no whole-file formatting, one shared checkout across sessions, prove by doing the action in a browser, terse replies, cheapest model per step.
9. After writing: scan, list-check, lock.

**Writing the body.** Imperative voice. Concrete steps in the order they are done. Say what to produce, where it is saved, and what proves it worked. Name the traps a fresh session would fall into. No headings soup, no filler, no motivational lines, no vendor or tool names as author anywhere.

**Agent files** add frontmatter for model and tools; give the narrowest tool list that works. **Contract changes** stay within the contract's size budget; cut a line for every line added.

**Check before it loads.**
- Read it once as a session that knows nothing else. Every step must be doable from the text alone.
- Run `skillspector scan <skill folder> --no-llm` and read every high finding at its line; fix it or record why it is a false positive.
- Grep the file for URLs, push or publish commands, and vendor names.
- After install, a fresh session must list it, and nothing else new.
- Lock the file read-only and update the hash manifest, so no session edits it silently.

Reply with the path, the word count, the invocation mode and the scan result.
