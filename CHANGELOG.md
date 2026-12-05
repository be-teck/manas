# Changelog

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
