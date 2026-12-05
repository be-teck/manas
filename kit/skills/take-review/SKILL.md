---
name: take-review
description: Use when receiving review feedback on your work, from the user, the designer, another session or a review tool: verify each point, fix what is right, push back with evidence.
---

Feedback is a set of claims to check, not orders to obey or opinions to soothe. Respond to the code, not the tone.

1. **Read all of it first.** Points often depend on each other; fixing the first may change the fifth.

2. **Restate each point to yourself as a testable claim.** "This misses the case where the reason is empty." If you cannot turn a point into something checkable, ask one precise question about that point only.

3. **Verify each claim against the code and the data.** Reproduce the problem it describes, or show it cannot happen. Look at the actual callers, the actual records, the actual browser behaviour. Reviewers, including tools and other sessions, are wrong often enough that blind edits do damage.

4. **Sort the results:**
   - Correct: fix it, in the shared place if the problem is shared, with a check that proves it.
   - Correct but out of scope: say so, note it in one line, do not widen the change.
   - Wrong: push back in one line with the evidence (file and line, the output, the record). No apology, no hedging.
   - Unclear: one question.

5. **Fix one point at a time** and re-run the relevant check after each, so a fix that breaks something else is caught at the point it happened.

6. **Reply briefly.** Per point: fixed (with proof), declined (with reason), or asked. No "great catch", no thanks-for-the-feedback padding, no restating the review back.

Weighting by source:
- the user: their rules and taste are the standard. If their ask conflicts with their own rule or the data, still say so once with the evidence, then do what they decide.
- The designer: a failed acceptance check is binding until the evidence meets it. Do not argue a check down; meet it or show it cannot be verified as written.
- Another session or a review tool: useful pointers, no authority. Every point is verified before any edit.

Never mark a point resolved without running its check. Never "fix" by deleting the test, loosening an assertion, or catching and hiding the error.
