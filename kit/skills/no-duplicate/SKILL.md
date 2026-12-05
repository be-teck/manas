---
name: no-duplicate
description: Use when starting, resuming or handing over any task: make sure exactly one live session owns it, never run the same work twice.
---

One task has one owner session. A second copy wastes money, gives the user two answers that disagree, and fights over the laptop and the local database.

**Before the first real step of any task:**
1. Read the "Live jobs" list in the session brief. If it is missing, run `ListAgents` and read `~/.claude/jobs/*/state.json` (name + state working/blocked) for the last 12 hours.
2. Match by meaning, not only by name: the same feature, ticket, file set, release, or build under another label counts. For example, "billing: invoice entry" and a "cleanup" job carrying invoice work are the same task.
3. If another live session owns it:
   - the user wants to talk to that owner: tell them which job it is, in one line, and stop.
   - The owner is stuck or gone, and the user asked you to take over: send it one message ("handing over X; stop touching X, its files, tests and ship tree"), wait for its reply, then continue from its state. Never rebuild what it built.
4. If nobody owns it, you are the owner. Keep the task name in the job name so the next session can see it.

**While working:**
- Decisions for the task are asked and answered only in the owner session. Never send the user to "answer in the other job".
- Run only one heavy local job at a time across all sessions: dev server, Docker/DB, browser smoke, full audit. Before starting one, check whether another session is running one. If so, queue behind it and ask that session to message you when it is done.
- Subagents and forks belong to your task. Never launch two agents for the same step, and stop any agent left over from a handover.

**When you hand over or finish:**
- Say in one line who owns what now. The old owner stops touching that work completely.
- Once your job is done, no loop, wakeup or background command may keep running for it.

Proof it held: at the end, the "Live jobs" list shows the task exactly once.
