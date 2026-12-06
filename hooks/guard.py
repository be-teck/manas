#!/usr/bin/python3 -ISB
"""PreToolUse(Bash) guard entry. Deny = exit 2 + one line on stderr. Allow = exit 0, silent."""
import sys, os, re, time, types

# The rules run from their source text on every call. A bytecode cache is a file any shell could replace, and a
# replaced cache would switch the guard off; compiling the source costs a few milliseconds.
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
# what the guard must refuse when its own rules cannot load: deletes, writes, and anything naming a protected place
RISKY = re.compile(r"(?i)\b(?:rm|rmdir|unlink|find|dd|mv|cp|ln|tee|truncate|shred|srm|chflags|chmod|chown|git|trash|"
                   r"rsync|ditto|xargs|eval|osascript|sqlite3|mdfind|ssh|install|sh|bash|zsh|python3?|node|perl|ruby)\b|"
                   r">|~|\$HOME|manas|\.claude|\.codex|\.gemini|\.qwen|\.augment|\.cursor|\.zsh|\.bash|\.profile|launchagents|/users|/system|/applications|"
                   r"/private|/var|/etc|/usr|/opt|/volumes|\.local/bin|\.env|\.pem|\.key|\.p12|id_rsa|id_ed25519|"
                   r"\.ssh|\.aws|\.gnupg|netrc|npmrc|credentials|service-account|token|-password")


def load_core():
    path = os.path.join(HERE, "guard_core.py")
    with open(path, "rb") as f:
        code = compile(f.read(), path, "exec")
    m = types.ModuleType("guard_core")
    m.__file__ = path
    sys.modules["guard_core"] = m
    exec(code, m.__dict__)
    return m


def refuse_unloaded(e):
    raw = sys.stdin.read()
    try:
        with open(os.environ.get("MANAS_GUARD_LOG") or os.path.expanduser("~/Manas/state/guard.log"), "a") as f:
            f.write("%s\tERROR-IMPORT\t%s: %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S %Z"),
                                                     type(e).__name__, e))
    except OSError:
        pass
    try:
        import json
        cmd = str((json.loads(raw or "{}").get("tool_input") or {}).get("command") or "")
    except Exception:
        cmd = raw
    if RISKY.search(cmd):
        sys.stderr.write("Manas guard: rules failed to load; a command that deletes, writes or names a protected "
                         "path is refused\n")
        return 2
    return 0


if __name__ == "__main__":
    try:
        core = load_core()
    except Exception as e:
        sys.exit(refuse_unloaded(e))
    sys.exit(core.main())
