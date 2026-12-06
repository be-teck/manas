# Changelog

## Unreleased
- **Thulla** (`manas thulla`): a live local board of every AI chat on the machine, coloured waiting on you, not done,
  working, done or idle, and sorted that way. Auto titles, renames, pins, groups, Tidy, and Past / Now / Next (Next
  gathers open to-dos from chats and `- [ ]` lines from notes). Reads Claude Code, Codex CLI, Gemini CLI and Qwen
  Code transcripts read-only, plus an open JSON feed folder for any other tool, and imports claude.ai chats from the
  data export. `manas thulla list` shows it in the terminal. 27 checks in `engine/test_thulla.py`, run in CI.
- **Augment support (experimental).** The installer finds Augment's Auggie CLI (`~/.augment`, or `auggie` on your
  PATH) and wires the command guard (`PreToolUse` on `bash`) and the delete log (`PostToolUse`) into
  `~/.augment/settings.json`. Choose it with `--tool=augment`. Uninstall removes only those entries. The guard and the
  delete log now also read Augment's shell tool name (`bash`). Built from Augment's published hook docs, not yet run
  in a live session.
- The guard protects `~/.augment` and `~/.augment/settings.json`; 3 new probe cases (430 in all) and two more
  shell-tool payload checks.
- **Qwen Code support (experimental).** The installer finds Qwen Code (`~/.qwen`, or `qwen` on your PATH) and wires
  the command guard (`PreToolUse` on `run_shell_command`) and the delete log (`PostToolUse`) into
  `~/.qwen/settings.json`. Choose it with `--tool=qwen` (or `all`). Uninstall removes only those entries; a settings
  file with nothing of ours is not touched. Built from Qwen Code's published hook docs and tested with Qwen-shaped
  payloads, not yet in a live session.
- The guard protects `~/.qwen` and `~/.qwen/settings.json`; 3 new probe cases (427 in all) and one more shell-tool
  payload check.
- `manas doctor` checks Qwen Code when it is wired.

## 0.4.0
- **Cursor support (experimental).** The installer finds Cursor (`~/.cursor`) and adds the command guard as a
  `beforeShellExecution` hook in `~/.cursor/hooks.json`, through a small entry (`hooks/cursor_guard.py`) that answers
  in Cursor's JSON. A refused command gets `"permission": "deny"` with the reason. Choose it with `--tool=cursor`.
  Uninstall removes only that entry and keeps the rest of your hooks. Built from Cursor's published hook format and
  tested with Cursor-shaped payloads, but not yet run in Cursor itself.
- The guard protects `~/.cursor/hooks.json`; 2 new probe cases (424 in all) and 5 Cursor payload checks.
- `manas doctor` checks Cursor when it is wired.
- CI now runs every check inside WSL (Ubuntu 24.04) on a Windows runner as well as on macOS and Linux.

## 0.3.0
- **Gemini CLI support.** The installer also finds Gemini CLI (`~/.gemini`) and wires the command guard
  (`BeforeTool` on `run_shell_command`) and the delete log (`AfterTool`) into `~/.gemini/settings.json`. Choose with
  `--tool=gemini` (or `all`). Uninstall removes only those entries; a settings file with nothing of ours is not touched.
- The guard and the delete log read each agent's own name for its shell tool (`Bash`, `run_shell_command`).
- The guard protects `~/.gemini/settings.json` from being rewritten by an agent; 3 new probe cases (422 in all), plus
  checks that Gemini-shaped payloads are refused and allowed exactly like Claude Code's.
- `manas doctor` checks Gemini CLI when it is wired.
- README: honest "Works with" and "Runs on" tables (macOS and Linux tested in CI; WSL experimental; native Windows and
  Cursor coming). CI now runs the installer round trip for every tool.

## 0.2.0
- **Codex CLI support.** The installer finds Claude Code (`~/.claude`) and Codex (`~/.codex`, or `CODEX_HOME`) and wires
  each one it finds; choose with `--tool=claude|codex|all`. For Codex it writes `hooks.json`: the command guard and the
  delete log, plus the loop guard (experimental). Uninstall removes exactly those entries and keeps your own hooks.
- `manas doctor` checks each tool it finds.
- The guard now protects Codex's own hook and config files (`~/.codex/hooks.json`, `config.toml`) from being rewritten
  by an agent; 5 new probe cases (419 in all).
- README: a "Works with" table that says what runs where today, and what's coming.

## 0.1.0
- Command guard (PreToolUse) with a 414-case probe table, running on macOS and Linux in CI
- Loop guard: catches an agent retrying the same failure and tells it to change approach
- Delete log (PostToolUse) with private areas and masking
- Status line: context used, cost, model
- `manas spend`: token bill by model, helper and session, with a ceiling replay
- `manas ask` / `search`: cited answers from Markdown notes
- 18 skills and 2 agents; reversible installer with dry run, verify and uninstall
