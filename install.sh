#!/usr/bin/env bash
# Manas installer. Safe to read, safe to repeat.
#   bash install.sh             dry run: prints every change, changes nothing
#   bash install.sh --go        installs (backs up each settings file it touches first)
#   add --tool=claude, --tool=codex, --tool=gemini, --tool=qwen, --tool=augment, --tool=cursor or --tool=all to choose; by default it wires every tool it finds
#   bash install.sh --verify    PASS/FAIL per check
#   bash install.sh --uninstall removes exactly what --go added (add --dry-run to preview)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
WANT="$HOME/Manas"
PY=/usr/bin/python3

if [ ! -x "$PY" ]; then
  echo "Manas needs /usr/bin/python3. On a Mac: xcode-select --install" >&2
  exit 1
fi
if [ "$ROOT" != "$(cd "$WANT" 2>/dev/null && pwd -P || echo "$WANT")" ]; then
  echo "Manas lives at ~/Manas (its guard protects that folder by name)." >&2
  echo "Move or clone it there first:  git clone https://github.com/<you>/manas ~/Manas && bash ~/Manas/install.sh" >&2
  exit 1
fi

exec "$PY" -ISB - "$ROOT" "$@" <<'PYEOF'
import json, os, shutil, sys, time

ROOT = sys.argv[1]
args = set(sys.argv[2:])
HOME = os.path.expanduser("~")
CLAUDE = os.path.join(HOME, ".claude")
SETTINGS = os.path.join(CLAUDE, "settings.json")
STATE = os.path.join(ROOT, "state")
LEDGER = os.path.join(STATE, "installed.json")
HOOKS = os.path.join(ROOT, "hooks")
LINK = os.path.join(HOME, ".local", "bin", "manas")
CODEX = os.environ.get("CODEX_HOME") or os.path.join(HOME, ".codex")
CODEX_HOOKS = os.path.join(CODEX, "hooks.json")
# Codex reads the same hook shape (stdin JSON, exit 2 + stderr to refuse); it has no PostToolUseFailure event
CODEX_EVENTS = [("PreToolUse", "Bash", "guard.py"), ("PostToolUse", "Bash", "forget_watch.py")] + [
    (e, None, "loop_guard.py") for e in ("PreToolUse", "PostToolUse", "UserPromptSubmit", "Stop", "SubagentStop")]
CURSOR = os.path.join(HOME, ".cursor")
CURSOR_HOOKS = os.path.join(CURSOR, "hooks.json")
# Cursor: {"version": 1, "hooks": {"beforeShellExecution": [{"command", "timeout"}]}}; the command arrives at the top
# level and the answer goes back as JSON on stdout, so it has its own entry, hooks/cursor_guard.py. Guard only, for now.
CURSOR_CMD = os.path.join(HOOKS, "cursor_guard.py")
GEMINI = os.path.join(HOME, ".gemini")
GEMINI_SETTINGS = os.path.join(GEMINI, "settings.json")
# Gemini CLI: same stdin JSON and exit 2 + stderr to refuse; its shell tool is run_shell_command and timeouts are in ms.
# Its loop and turn events differ (BeforeAgent, AfterAgent), so only the guard and the delete log are wired for now.
GEMINI_EVENTS = [("BeforeTool", "run_shell_command", "guard.py"), ("AfterTool", "run_shell_command", "forget_watch.py")]
QWEN = os.path.join(HOME, ".qwen")
QWEN_SETTINGS = os.path.join(QWEN, "settings.json")
# Qwen Code: Claude Code's event names (PreToolUse, PostToolUse), Gemini CLI's shell tool name (run_shell_command),
# stdin JSON with tool_input.command and exit 2 + stderr to refuse; timeouts in seconds. Guard and delete log for now.
QWEN_EVENTS = [("PreToolUse", "run_shell_command", "guard.py"), ("PostToolUse", "run_shell_command", "forget_watch.py")]
AUGMENT = os.path.join(HOME, ".augment")
AUGMENT_SETTINGS = os.path.join(AUGMENT, "settings.json")
# Augment (Auggie CLI): Claude Code's event names and stdin JSON (tool_input.command), exit 2 + stderr to refuse; its
# shell tool is called bash and timeouts are in ms. Guard and delete log for now.
AUGMENT_EVENTS = [("PreToolUse", "bash", "guard.py"), ("PostToolUse", "bash", "forget_watch.py")]
EVENTS = [("PreToolUse", "Bash", "guard.py"), ("PostToolUse", "Bash", "forget_watch.py")] + [
    (e, None, "loop_guard.py") for e in ("PreToolUse", "PostToolUse", "PostToolUseFailure", "UserPromptSubmit", "Stop",
                                         "SubagentStop")]
STATUS = {"type": "command", "command": os.path.join(HOOKS, "statusline.py")}
CEILING = 200000

go = "--go" in args
uninstall = "--uninstall" in args
dry = not go and not uninstall or "--dry-run" in args


def on_path(name):
    return any(os.access(os.path.join(d, name), os.X_OK) for d in os.environ.get("PATH", "").split(":") if d)


def pick_tools():
    want = [a.split("=", 1)[1] for a in args if a.startswith("--tool=")]
    if want:
        w = want[0].lower()
        if w not in ("claude", "codex", "gemini", "qwen", "augment", "cursor", "all"):
            sys.exit("--tool takes claude, codex, gemini, qwen, augment, cursor or all")
        return ["claude", "codex", "gemini", "qwen", "augment", "cursor"] if w == "all" else [w]
    found = [t for t, d, b in (("claude", CLAUDE, "claude"), ("codex", CODEX, "codex"), ("gemini", GEMINI, "gemini"),
                               ("qwen", QWEN, "qwen"), ("augment", AUGMENT, "auggie"), ("cursor", CURSOR, "cursor-agent"))
             if os.path.isdir(d) or on_path(b)]
    return found or ["claude"]


TOOLS = pick_tools()


def say(msg):
    print(("  would " if dry else "  ") + msg)


def load_settings():
    try:
        with open(SETTINGS, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except FileNotFoundError:
        return {}
    except ValueError:
        sys.exit("~/.claude/settings.json is not valid JSON; fix it first, nothing was changed.")


def load_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except FileNotFoundError:
        return {}
    except ValueError:
        sys.exit("%s is not valid JSON; fix it first, nothing was changed." % path.replace(HOME, "~"))


def save_json(path, d):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path):
        os.makedirs(os.path.join(STATE, "backups"), exist_ok=True)
        dst = os.path.join(STATE, "backups", "%s-%s" % (os.path.basename(path), time.strftime("%Y%m%d-%H%M%S")))
        shutil.copy2(path, dst)
        print("  backed up %s to %s" % (path.replace(HOME, "~"), dst.replace(HOME, "~")))
    tmp = path + ".manas-tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def wire(hooks, events, label, timeout=5):
    for event, matcher, f in events:
        cmd = os.path.join(HOOKS, f)
        groups = hooks.setdefault(event, [])
        if any(h.get("command") == cmd and g.get("matcher") == matcher for g in groups for h in g.get("hooks", [])):
            print("  %s: %s hook %s already wired" % (label, event, f))
            continue
        g = {"matcher": matcher} if matcher else {}
        h = {"type": "command", "command": cmd, "timeout": timeout}
        if label == "Gemini CLI":
            h["name"] = "manas-" + f[:-3].replace("_", "-")
        g["hooks"] = [h]
        groups.append(g)
        say("wire %s: %s%s -> hooks/%s" % (label, event, " (%s)" % matcher if matcher else "", f))


def unwire(d, label):
    for event, groups in list((d.get("hooks") or {}).items()):
        keep = []
        for g in groups:
            hs = [h for h in g.get("hooks", []) if not ours(h.get("command"))]
            if len(hs) != len(g.get("hooks", [])):
                say("unwire %s: %s hook" % (label, event))
            if hs:
                keep.append(dict(g, hooks=hs))
        if keep:
            d["hooks"][event] = keep
        else:
            del d["hooks"][event]
    if d.get("hooks") == {}:
        del d["hooks"]


def wire_cursor(d):
    d.setdefault("version", 1)
    entries = d.setdefault("hooks", {}).setdefault("beforeShellExecution", [])
    if any(isinstance(e, dict) and e.get("command") == CURSOR_CMD for e in entries):
        print("  Cursor: beforeShellExecution hook cursor_guard.py already wired")
        return
    entries.append({"command": CURSOR_CMD, "timeout": 5})
    say("wire Cursor: beforeShellExecution -> hooks/cursor_guard.py")


def unwire_cursor(d):
    """Cursor entries are flat ({"command": ...}), so they are matched one by one; every other entry stays."""
    hooks = d.get("hooks") if isinstance(d.get("hooks"), dict) else {}
    for event, entries in list(hooks.items()):
        if not isinstance(entries, list):
            continue
        keep = [e for e in entries if not (isinstance(e, dict) and ours(e.get("command")))]
        if len(keep) != len(entries):
            say("unwire Cursor: %s hook" % event)
            if keep:
                hooks[event] = keep
            else:
                del hooks[event]


def ours(cmd):
    return isinstance(cmd, str) and cmd.startswith(HOOKS + "/")


def backup():
    if os.path.exists(SETTINGS):
        os.makedirs(os.path.join(STATE, "backups"), exist_ok=True)
        dst = os.path.join(STATE, "backups", "settings-%s.json" % time.strftime("%Y%m%d-%H%M%S"))
        shutil.copy2(SETTINGS, dst)
        print("  backed up settings to %s" % dst.replace(HOME, "~"))


def write_settings(d):
    os.makedirs(CLAUDE, exist_ok=True)
    tmp = SETTINGS + ".manas-tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=2)
        f.write("\n")
    os.replace(tmp, SETTINGS)


def kit_items():
    out = []
    for kind, src_dir, dst_dir in (("skill", "kit/skills", "skills"), ("agent", "kit/agents", "agents")):
        base = os.path.join(ROOT, src_dir)
        for n in sorted(os.listdir(base)):
            out.append((kind, os.path.join(base, n), os.path.join(CLAUDE, dst_dir, n)))
    return out


def install():
    print("Manas %s into %s for %s\n" % ("dry run" if dry else "install", HOME,
                                         " and ".join({"claude": "Claude Code", "codex": "Codex", "gemini": "Gemini CLI", "qwen": "Qwen Code", "augment": "Augment",
                                                   "cursor": "Cursor"}[t]
                                                  for t in TOOLS)))
    claude = "claude" in TOOLS
    d = load_settings() if claude else {}
    cx = load_json(CODEX_HOOKS) if "codex" in TOOLS else None
    if cx is not None:
        wire(cx.setdefault("hooks", {}), CODEX_EVENTS, "Codex")
    gm = load_json(GEMINI_SETTINGS) if "gemini" in TOOLS else None
    if gm is not None:
        wire(gm.setdefault("hooks", {}), GEMINI_EVENTS, "Gemini CLI", timeout=5000)
    qw = load_json(QWEN_SETTINGS) if "qwen" in TOOLS else None
    if qw is not None:
        wire(qw.setdefault("hooks", {}), QWEN_EVENTS, "Qwen Code")
    au = load_json(AUGMENT_SETTINGS) if "augment" in TOOLS else None
    if au is not None:
        wire(au.setdefault("hooks", {}), AUGMENT_EVENTS, "Augment", timeout=5000)
    cu = load_json(CURSOR_HOOKS) if "cursor" in TOOLS else None
    if cu is not None:
        wire_cursor(cu)
    if claude:
        wire(d.setdefault("hooks", {}), EVENTS, "Claude Code")
    if claude and d.get("statusLine") is None:
        d["statusLine"] = STATUS
        say("set the status line (context used, cost, model)")
    elif claude and d["statusLine"] != STATUS:
        print("  your own status line is left alone")
    if claude and d.get("autoCompactWindow") is None:
        d["autoCompactWindow"] = CEILING
        say("set autoCompactWindow to %d (sessions summarise themselves before they get expensive)" % CEILING)
    added = []
    for kind, src, dst in (kit_items() if claude else []):
        if os.path.exists(dst):
            print("  %s %s already exists, left alone" % (kind, os.path.basename(dst)))
            continue
        say("add %s %s" % (kind, os.path.basename(dst)))
        added.append(dst)
    if not os.path.lexists(LINK):
        say("link %s -> bin/manas" % LINK.replace(HOME, "~"))
    if dry:
        print("\nNothing changed. Run: bash ~/Manas/install.sh --go")
        return 0
    if claude:
        backup()
    for kind, src, dst in (kit_items() if claude else []):
        if dst in added:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            (shutil.copytree if os.path.isdir(src) else shutil.copy2)(src, dst)
    os.makedirs(os.path.dirname(LINK), exist_ok=True)
    if not os.path.lexists(LINK):
        os.symlink(os.path.join(ROOT, "bin", "manas"), LINK)
    for n in ("guard.py", "cursor_guard.py", "forget_watch.py", "statusline.py", "loop_guard.py", "test_guard.py", "test_loop_guard.py"):
        os.chmod(os.path.join(HOOKS, n), 0o755)
    os.chmod(os.path.join(ROOT, "bin", "manas"), 0o755)
    os.makedirs(os.path.join(ROOT, "vault"), exist_ok=True)
    if claude:
        write_settings(d)
    if cx is not None:
        save_json(CODEX_HOOKS, cx)
    if gm is not None:
        save_json(GEMINI_SETTINGS, gm)
    if qw is not None:
        save_json(QWEN_SETTINGS, qw)
    if au is not None:
        save_json(AUGMENT_SETTINGS, au)
    if cu is not None:
        save_json(CURSOR_HOOKS, cu)
    prev = []
    try:
        with open(LEDGER, encoding="utf-8") as f:
            prev = json.load(f).get("kit", [])
    except (OSError, ValueError):
        pass
    os.makedirs(STATE, exist_ok=True)
    with open(LEDGER, "w", encoding="utf-8") as f:
        json.dump({"kit": sorted(set(prev + added)), "at": time.strftime("%Y-%m-%d %H:%M:%S %Z")}, f, indent=1)
    if claude:
        print("\nInstalled for Claude Code. Open a new session, then try:  manas doctor")
    if cx is not None:
        print("\nInstalled for Codex. Open Codex and run /hooks once to review and turn on the Manas hooks"
              " (Codex asks before it runs hooks it did not ship with). Then try:  manas doctor")
    if gm is not None:
        print("\nInstalled for Gemini CLI. Open Gemini CLI and run /hooks to check the Manas hooks are on."
              " Then try:  manas doctor")
    if qw is not None:
        print("\nInstalled for Qwen Code (experimental). Open Qwen Code and run /hooks to check the Manas hooks are on."
              " Then try:  manas doctor")
    if au is not None:
        print("\nInstalled for Augment (experimental): the command guard runs before each shell command the agent"
              " starts. Open a new Auggie session, then try:  manas doctor")
    if cu is not None:
        print("\nInstalled for Cursor (experimental): the command guard runs before each shell command the agent"
              " starts. Restart Cursor, then try:  manas doctor")
    if not os.environ.get("PATH", "").split(":").count(os.path.dirname(LINK)):
        print("Add ~/.local/bin to your PATH to type `manas` anywhere.")
    return 0


def remove():
    print("Manas %s\n" % ("uninstall preview" if dry else "uninstall"))
    d = load_settings()
    unwire(d, "Claude Code")
    cx = load_json(CODEX_HOOKS) if os.path.exists(CODEX_HOOKS) else None
    if cx is not None:
        unwire(cx, "Codex")
    gm = load_json(GEMINI_SETTINGS) if os.path.exists(GEMINI_SETTINGS) else None
    if gm is not None:
        before = json.dumps(gm, sort_keys=True)
        unwire(gm, "Gemini CLI")
        if json.dumps(gm, sort_keys=True) == before:
            gm = None  # nothing of ours there: leave the user's settings file untouched
    qw = load_json(QWEN_SETTINGS) if os.path.exists(QWEN_SETTINGS) else None
    if qw is not None:
        before = json.dumps(qw, sort_keys=True)
        unwire(qw, "Qwen Code")
        if json.dumps(qw, sort_keys=True) == before:
            qw = None
    au = load_json(AUGMENT_SETTINGS) if os.path.exists(AUGMENT_SETTINGS) else None
    if au is not None:
        before = json.dumps(au, sort_keys=True)
        unwire(au, "Augment")
        if json.dumps(au, sort_keys=True) == before:
            au = None
    cu = load_json(CURSOR_HOOKS) if os.path.exists(CURSOR_HOOKS) else None
    if cu is not None:
        before = json.dumps(cu, sort_keys=True)
        unwire_cursor(cu)
        if json.dumps(cu, sort_keys=True) == before:
            cu = None
    if d.get("statusLine") == STATUS:
        say("remove the status line")
        del d["statusLine"]
    if d.get("autoCompactWindow") == CEILING:
        say("remove autoCompactWindow")
        del d["autoCompactWindow"]
    try:
        with open(LEDGER, encoding="utf-8") as f:
            kit = json.load(f).get("kit", [])
    except (OSError, ValueError):
        kit = []
    for p in kit:
        if os.path.exists(p):
            say("remove %s" % p.replace(HOME, "~"))
    if os.path.islink(LINK):
        say("remove the %s link" % LINK.replace(HOME, "~"))
    if dry:
        print("\nNothing changed. Run: bash ~/Manas/install.sh --uninstall")
        return 0
    if os.path.exists(SETTINGS):
        backup()
        write_settings(d)
    if cx is not None:
        save_json(CODEX_HOOKS, cx)
    if gm is not None:
        save_json(GEMINI_SETTINGS, gm)
    if qw is not None:
        save_json(QWEN_SETTINGS, qw)
    if au is not None:
        save_json(AUGMENT_SETTINGS, au)
    if cu is not None:
        save_json(CURSOR_HOOKS, cu)
    for p in kit:
        if os.path.isdir(p):
            shutil.rmtree(p)
        elif os.path.exists(p):
            os.remove(p)
    if os.path.islink(LINK):
        os.remove(LINK)
    if os.path.exists(LEDGER):
        os.remove(LEDGER)
    print("\nRemoved. ~/Manas itself stays; delete the folder by hand if you want it gone.")
    return 0


if "--verify" in args:
    os.execv("/usr/bin/python3", ["/usr/bin/python3", "-ISB", os.path.join(ROOT, "bin", "manas"), "doctor"])
sys.exit(remove() if uninstall else install())
PYEOF
