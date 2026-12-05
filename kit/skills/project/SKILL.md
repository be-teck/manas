---
name: project
description: Use when you type /project to start any project: the cost line and best-work line first, then designer, signed design, builder and designer review.
disable-model-invocation: true
---

Every project runs one way: designer, signed design, builder, designer review. Nothing skips a stage.

**Open with exactly two lines, before any work.**
1. Cost: size S, M or L; the model per step (extraction and mechanical work on the cheapest, design and review on the top model, building on a strong one); and what will not be done to stay lean. No agent fan-outs or research sweeps unless the task truly needs them.
2. Best work: what the user will see that they have never seen before. Concrete: what moves, what it shows, why it is new. Ordinary is a failure.

**Brain first.** Run `manas ask "<project>"` and read what they already decided, past attempts and known traps. Never ask them something the brain answers.

**Design.** Launch the `designer` agent with the ask, the brain notes and any decision note from `shape`. It writes `docs/design/<slug>.md` with goal, non-goals, the hero, interfaces naming the code to reuse, cost, acceptance checks that are verified by doing, and `status: draft`. Read it yourself. Cut scope that serves nobody. Show the user the goal, the hero and the checks in a few lines and get their go. The designer then sets `status: signed` with the local time. Agent design files stay out of commits if the repo is not their design home; ask once where design docs live for a new repo.

**Build.** Launch the `builder` agent only on a signed design. Hero first at full quality; for visual work the user sees the hero (a screenshot on disk, from a headless browser) before any plumbing is built. The builder writes `docs/design/<slug>.evidence.md`: per check, the action performed, the real output, a screenshot path. It never marks anything done.

**Review.** Launch the `designer` agent again to read the evidence against every check. A missing or weak check is named exactly and goes back to the builder. Loop until every check is met; then the designer signs the evidence with the local time.

**House rules throughout.** One shared checkout across sessions: the builder commits only its own files, if commits are wanted at all. Never reformat whole files. No new dependencies or outside code. Nothing names a tool or vendor. Secrets go to `/human-steps`.

**Hand-off.** Report in one line: stage reached, checks met out of total, evidence path. Release happens only through `/ship`, never from here.
