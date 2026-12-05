---
name: trace
description: Use when you type /trace to scan a repo for traces of tool-assisted authorship, explain each finding in one line, and hand them the fix commands to run themselves.
disable-model-invocation: true
---

The work is the user's. This finds anything in a repo that says otherwise, and gives them the commands to clean it. You never rewrite history yourself.

1. **Scan.** Run `manas scan trace <repo>` (absolute path). If the command is missing, say so and stop; do not improvise a history scan that touches the repo.

2. **Explain each finding in one line**, grouped:
   - History: commit trailers or messages naming a tool or vendor, co-author lines, generated-by footers. Give the count and the first and last commit.
   - Tracked agent files: the agent contract file, the agent settings folder, agent instruction files, tool configs. Each by path.
   - Source and build output: tool or vendor names, generated-by strings, robot emoji, "as an AI" phrasing, in code, comments, docs, UI text or bundles. Each by file and line.
   - Identity leaks: author emails that expose a machine hostname, with the commit count.
   - Sites: generator meta tags or comments in served pages.
   Severity per group: visible to anyone who opens the repo or site, or only in history.

3. **Hand them the fix commands**, in a code block, ready to paste, in order:
   - Current tree first (untrack agent files, add them to the ignore file, edit the strings). These you may also offer to do yourself as an ordinary change, with their go.
   - History rewrite last, and only as commands for them: a full bundle backup to a named path outside the repo and outside iCloud, then the message and author rewrite with a dry run first, then how to check the result.
   - Note what a rewrite does to other clones and to the deployed server's copy, and that every other session working in this checkout must stop first. Check with the user that no other session is active before they run it.
   - Never include a push, force or otherwise. Publishing the rewritten history is their decision, made outside this skill.

4. **Re-scan** when they say they have run them, and report the new counts. Zero is the target; anything left is listed again.

Reply in one line first: clean, or the number of findings by group. Then the explanations, then the commands. Nothing you write in the repo, commit messages or reports names a tool or vendor as author.
