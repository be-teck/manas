---
name: run-plan
description: Use when you type /run-plan to execute a written plan step by step, with a review gate between steps and parallel agents only for truly independent steps.
disable-model-invocation: true
---

Execute a plan from `write-plan` (or a signed design's steps) exactly, proving each step before the next.

**Before step one**
- Read the whole plan and the files it names. If a step is ambiguous, wrong about the code, or missing its proof, stop and say which step and why in one line. Do not improvise around a broken plan.
- Run `git status` and note every file already modified. In a shared checkout those belong to other sessions: never stage, revert, stash or reformat them.
- Say the cost line: number of steps, model per step, whether any run in parallel.

**Per step**
1. Do only what the step says. Follow `lean` and, where behaviour changes, `test-first`.
2. Run the step's proof and read the output.
3. Gate: if the proof fails, fix within the step or stop. Never start the next step on a red one.
4. Record one line in the plan file under the step: done, the proof command, the result, any `shortcut:` left behind.
5. Commit only when the plan or the user says so, with explicit file paths (never `git add -A` or `.`), a plain message describing the change, and nothing that names a tool or vendor.

**Agents**
- Dispatch subagents only for steps the plan marks independent (no shared files, no order dependency). Two agents editing the same file is a merge accident.
- Give each agent the step text, the exact files, the proof, and the rule that it must report evidence, not a verdict.
- Pick the model per step from the plan: small for mechanical work, mid for ordinary code, top only for subtle or risky steps.
- Read every agent's diff and evidence yourself before the gate. "Done" from an agent is a claim, not proof.
- No fan-outs beyond what the plan names; no research sweeps.

**Stop and ask the user when**
- a step needs a secret, a login, a deploy, a push, a delete, or a message to anyone;
- the code contradicts the plan's assumptions;
- a step has failed its proof twice.

**Never** reformat whole files, rewrite history, force anything, or deploy from inside this skill. Release steps go to `/human-steps` or `/ship`.

**Finish** with one line (all steps proven, or stopped at step N and why), the evidence paths, and the files changed. Then run `prove-it` on the plan's goal as a whole, not just its parts.
