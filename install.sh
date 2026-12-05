#!/usr/bin/env bash
# Manas installer. Safe to read, safe to repeat.
#   bash install.sh             dry run: prints every change, changes nothing
#   bash install.sh --go        installs (backs up ~/.claude/settings.json first)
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
EVENTS = [("PreToolUse", "Bash", "guard.py"), ("PostToolUse", "Bash", "forget_watch.py")] + [
    (e, None, "loop_guard.py") for e in ("PreToolUse", "PostToolUse", "PostToolUseFailure", "UserPromptSubmit", "Stop",
                                         "SubagentStop")]
STATUS = {"type": "command", "command": os.path.join(HOOKS, "statusline.py")}
CEILING = 200000

go = "--go" in args
uninstall = "--uninstall" in args
dry = not go and not uninstall or "--dry-run" in args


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
    print("Manas %s into %s\n" % ("dry run" if dry else "install", HOME))
    d = load_settings()
    hooks = d.setdefault("hooks", {})
    for event, matcher, f in EVENTS:
        cmd = os.path.join(HOOKS, f)
        groups = hooks.setdefault(event, [])
        if any(h.get("command") == cmd and g.get("matcher") == matcher for g in groups for h in g.get("hooks", [])):
            print("  %s hook %s already wired" % (event, f))
            continue
        g = {"matcher": matcher} if matcher else {}
        g["hooks"] = [{"type": "command", "command": cmd, "timeout": 5}]
        groups.append(g)
        say("wire %s%s -> hooks/%s" % (event, " (%s)" % matcher if matcher else "", f))
    if d.get("statusLine") is None:
        d["statusLine"] = STATUS
        say("set the status line (context used, cost, model)")
    elif d["statusLine"] != STATUS:
        print("  your own status line is left alone")
    if d.get("autoCompactWindow") is None:
        d["autoCompactWindow"] = CEILING
        say("set autoCompactWindow to %d (sessions summarise themselves before they get expensive)" % CEILING)
    added = []
    for kind, src, dst in kit_items():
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
    backup()
    for kind, src, dst in kit_items():
        if dst in added:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            (shutil.copytree if os.path.isdir(src) else shutil.copy2)(src, dst)
    os.makedirs(os.path.dirname(LINK), exist_ok=True)
    if not os.path.lexists(LINK):
        os.symlink(os.path.join(ROOT, "bin", "manas"), LINK)
    for n in ("guard.py", "forget_watch.py", "statusline.py", "loop_guard.py", "test_guard.py", "test_loop_guard.py"):
        os.chmod(os.path.join(HOOKS, n), 0o755)
    os.chmod(os.path.join(ROOT, "bin", "manas"), 0o755)
    os.makedirs(os.path.join(ROOT, "vault"), exist_ok=True)
    write_settings(d)
    prev = []
    try:
        with open(LEDGER, encoding="utf-8") as f:
            prev = json.load(f).get("kit", [])
    except (OSError, ValueError):
        pass
    os.makedirs(STATE, exist_ok=True)
    with open(LEDGER, "w", encoding="utf-8") as f:
        json.dump({"kit": sorted(set(prev + added)), "at": time.strftime("%Y-%m-%d %H:%M:%S %Z")}, f, indent=1)
    print("\nInstalled. Open a new Claude Code session, then try:  manas doctor")
    if not os.environ.get("PATH", "").split(":").count(os.path.dirname(LINK)):
        print("Add ~/.local/bin to your PATH to type `manas` anywhere.")
    return 0


def remove():
    print("Manas %s\n" % ("uninstall preview" if dry else "uninstall"))
    d = load_settings()
    for event, groups in list((d.get("hooks") or {}).items()):
        keep = []
        for g in groups:
            hs = [h for h in g.get("hooks", []) if not ours(h.get("command"))]
            if len(hs) != len(g.get("hooks", [])):
                say("unwire %s hook" % event)
            if hs:
                keep.append(dict(g, hooks=hs))
        if keep:
            d["hooks"][event] = keep
        else:
            del d["hooks"][event]
    if d.get("hooks") == {}:
        del d["hooks"]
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
    backup()
    write_settings(d)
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
