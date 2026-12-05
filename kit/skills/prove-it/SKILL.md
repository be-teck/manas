---
name: prove-it
description: Use when about to say anything is done, fixed, working or shipped: run the check, read the output, and for UI do the real action in a browser and keep the evidence.
---

"Done" is a claim, and every claim needs evidence produced in this session. Until then, the honest word is "changed, not yet proven".

1. **Name the claim.** What exactly should now be true? "The task sheet opens on a phone and saves a comment", not "the fix works".

2. **Pick the proof that matches the claim.**
   - Logic: the test or command that exercises it, run fresh. Not a run from before the last edit.
   - Build: the build or type check finishing clean. This proves it compiles, nothing more.
   - Data: the query that shows the right rows now, with the count.
   - UI: perform the action the feature exists for, in a real browser, at the sizes that matter (desktop and a phone width). A 200 response or a page that renders is not a working feature.
   - Deploy: read what is actually running (the live build id and the page itself), never a session's word that it went out.

3. **Run it and read the output.** All of it. Exit codes, warnings, the line counts. If you did not see the result, you do not know it.

4. **Keep the evidence.** Commands with their real output, and screenshots saved to disk with the path written down. For browser checks use a headless browser that writes screenshots to a file. Never drive the user's own Chrome without telling them first. Run one smoke test at a time when they share a local database.

5. **Report the result, not the effort.** One line: proven or not. Then the evidence paths. If anything failed or was skipped, say which and why, plainly. Partial is fine when it is called partial.

Red flags that mean you are about to claim without proof:
- "should work", "looks right", "probably", "I believe".
- Trusting a subagent's "done" without reading its evidence.
- Proving a neighbour of the claim (it builds, so it works; the API returns, so the page is fine).
- Testing against local fixtures and calling production fixed.

When the proof cannot be run here (needs their login, their phone, the live server), say so, hand them the exact step through `/human-steps`, and leave the item open until they confirm.
