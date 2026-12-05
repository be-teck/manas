---
name: root-cause
description: Use when something is broken, flaky, slow or wrong: reproduce it, isolate it, find the real cause, fix it once in shared code, and add a regression check.
---

No fix before a cause. A change that makes the symptom vanish without an explanation is a guess, and guesses come back.

1. **Reproduce.** Get the failure to happen on demand: the exact command, request, page and click, or input row. Write the repro down. If it will not reproduce, collect evidence instead (logs, timestamps in local time, the record's history) and say what is still unknown. Read the bug report's context first, and confirm whether you are looking at local seeded data or production before drawing any conclusion.

2. **Read what the system says.** Full error text, stack, server log lines around the time, network response bodies. Before quoting any log into chat or a note, redact tokens, cookies, session ids, phone numbers and keys.

3. **Isolate.** Shrink the gap between "works" and "fails": a known-good commit or release vs a bad one, one input vs another, one user vs another. Bisect rather than reason in circles. Change one thing at a time and record each result.

4. **Name the cause** in one sentence that explains every symptom, including the odd ones. If a symptom does not fit, the cause is not found yet. Check the usual suspects of this estate early: stale build or dev cache, two module copies holding separate state, timezone (anything not local time), a second session's uncommitted change in the shared checkout, path MTU on a hotspot, two smokes exhausting the local database at once.

5. **Fix once, in the shared place.** Put the fix where every caller benefits, not in the one screen that showed it. Then grep for the same pattern elsewhere and fix or list each sibling. Repair bad data the bug already wrote, or report it with the query that finds it; a fix that leaves history wrong is half a fix.

6. **Regression check.** Add a test or a probe that fails on the old code and passes on the new. Run it both ways if you can.

7. **Prove it** in the place it broke: same repro, now passing, in a real browser if it was a UI fault.

Report in this order: cause (one line), fix (files), proof (command and output, or screenshot path), siblings found, data repaired. If you had to stop before the cause, say so plainly and list the next experiment.

Three failed fix attempts means the model of the system is wrong. Stop editing, go back to step 3, and question the architecture before trying a fourth.
