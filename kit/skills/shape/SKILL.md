---
name: shape
description: Use when an idea, feature or fix is still fuzzy and about to be built: ask one question at a time, offer 2-3 options with a pick, then write a short decision note.
---

Shape the work before any code exists. The aim is a decision the user agrees with, reached with as few of their words as possible.

1. Brain first. Run `manas ask "<the idea in one line>"` and read the cited notes. Anything they already decided is settled; do not ask it again. Also read the code or data the idea touches, so questions are about real choices, not things you could look up.

2. Find the real decision. Most fuzzy asks hide one or two choices that change everything else (who uses it, where the data lives, what happens on failure, what it replaces). Everything else is detail the builder can settle.

3. Ask one question per message. Each question carries:
   - two or three concrete options, each with its cost in one line;
   - your recommendation and the reason, first;
   - what you will assume if they just says "go".
   Never send a list of questions. Never ask what the code, the data or the brain can answer.

4. Push back where their ask conflicts with their own rules, the data or plain logic: one line, the evidence, the better path. Then take their call.

5. Stop asking once the remaining unknowns would not change the design. Over-questioning is a cost too.

6. Write the decision note to `~/Manas/vault/decisions/<YYYY-MM-DD>-<slug>.md` (local date), never into a repo:
   - Decision, in one sentence.
   - Why, in two or three lines, quoting their words where they decided it.
   - Options rejected and why.
   - Non-goals.
   - Open items still on the user, if any.
   - Links to the notes it rests on as `[[slug]]`.

7. Hand off. Small, clear work goes straight to `write-plan`. A real project goes to `/project`, where the designer turns the note into a signed design.

Keep it cheap: no prototypes, no local servers, no browser companions while shaping. If a visual choice truly needs to be seen, describe the two looks in words and let the designer render the chosen one as the hero.
