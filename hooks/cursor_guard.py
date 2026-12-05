#!/usr/bin/python3 -ISB
"""Cursor entry for the command guard: the beforeShellExecution hook in ~/.cursor/hooks.json.

Cursor sends the shell command at the top level ({"command", "cwd", "workspace_roots", ...}) and reads the answer
from stdout as JSON, so this hands the command to the same rules as guard.py and writes Cursor's reply:
a refusal is {"permission": "deny", ...} and anything allowed is silence (Cursor's own settings then decide).
The message fields go out in both spellings Cursor has used (user_message and userMessage)."""
import json, os, sys, types

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
EVENT = "beforeShellExecution"


def load(name):
    path = os.path.join(HERE, name + ".py")
    with open(path, "rb") as f:
        code = compile(f.read(), path, "exec")
    m = types.ModuleType(name)
    m.__file__ = path
    sys.modules[name] = m
    exec(code, m.__dict__)
    return m


def deny(reason):
    msg = "Manas guard: " + reason
    sys.stdout.write(json.dumps({"permission": "deny", "user_message": msg, "agent_message": msg,
                                 "userMessage": msg, "agentMessage": msg}) + "\n")
    return 0


def main():
    raw = sys.stdin.read()
    try:
        p = json.loads(raw or "{}")
    except ValueError:
        return 0
    if not isinstance(p, dict) or p.get("hook_event_name") not in (None, EVENT):
        return 0
    cmd = p.get("command")
    if not isinstance(cmd, str) or not cmd.strip():
        return 0
    roots = p.get("workspace_roots") if isinstance(p.get("workspace_roots"), list) else []
    cwd = p.get("cwd") or (roots[0] if roots and isinstance(roots[0], str) else "") or os.getcwd()
    try:
        core = load("guard_core")
    except Exception:  # noqa: BLE001 - rules that cannot load must not switch the guard off
        if load("guard").RISKY.search(cmd):
            return deny("rules failed to load; a command that deletes, writes or names a protected path is refused")
        return 0
    try:
        d = core.decide({"tool_name": "Bash", "tool_input": {"command": cmd}, "cwd": cwd})
    except Exception:  # noqa: BLE001
        return deny("could not check a command that touches protected paths") if core.risky(cmd) else 0
    if d is None:
        return 0
    core.log("%s\t%s\t%s" % (core.stamp(), d.rule, core.mask(cmd[:120])))
    return deny("[%s] %s" % (d.rule, d.reason))


if __name__ == "__main__":
    sys.exit(main())
