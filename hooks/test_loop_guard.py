#!/usr/bin/python3 -ISB
"""Checks for loop_guard.py: run through its shebang the way Claude Code runs a hook, on made-up sessions."""
import json, os, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
HOOK = os.path.join(HERE, "loop_guard.py")
FAILS = []


def _need_exec(paths):
    """The checks start hooks through their shebang, as Claude Code does; a copy that lost the run bit fails late and loudly."""
    bad = [p for p in paths if os.path.exists(p) and not os.access(p, os.X_OK)]
    if bad:
        print("FAIL not runnable: %s\n     fix: chmod +x %s/*.py  (or run install.sh)" % (", ".join(map(os.path.basename, bad)), os.path.dirname(bad[0])))
        sys.exit(1)


_need_exec([HOOK])


def check(name, ok, detail=""):
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, ("   <- " + detail) if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


def call(env, event, sid="s1", **kw):
    p = dict(hook_event_name=event, session_id=sid, **kw)
    r = subprocess.run([HOOK], input=json.dumps(p).encode(), stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
    out = json.loads(r.stdout or b"{}")
    return r.returncode, ((out.get("hookSpecificOutput") or {}).get("additionalContext") or "")


def bash_fail(env, cmd="npm test", err="Error: Cannot find module 'left-pad'", sid="s1"):
    return call(env, "PostToolUse", sid, tool_name="Bash", tool_input={"command": cmd},
                tool_response={"exit_code": 1, "stderr": err})


def main():
    tmp = tempfile.mkdtemp(prefix="manas-loop-")
    env = dict(os.environ, MANAS_STATE=tmp)
    try:
        a = [bash_fail(env) for _ in range(3)]
        check("the same command failing twice stays quiet", a[0] == (0, "") and a[1] == (0, ""), repr(a[:2]))
        check("the third identical failure gets one nudge", a[2][0] == 0 and a[2][1].startswith("Loop check:"), repr(a[2]))
        check("the nudge speaks to the agent about the user, generically", "tell the user what blocks" in a[2][1])
        call(env, "UserPromptSubmit")
        check("a new prompt starts the count again", bash_fail(env) == (0, ""))

        call(env, "UserPromptSubmit")
        bash_fail(env)
        call(env, "PostToolUse", tool_name="Edit", tool_input={"file_path": "/x/src/app.js"}, tool_response={})
        bash_fail(env)
        check("an edit between failures resets the same-command run", bash_fail(env) == (0, ""))

        call(env, "UserPromptSubmit")
        outs = [bash_fail(env, cmd="node build-%d.js" % i, err="TypeError: x is not a function at /tmp/%d.js:12" % i)
                for i in range(4)]
        check("the same error four times from different commands gets a nudge", outs[3][1].startswith("Loop check:"),
              repr(outs))

        call(env, "UserPromptSubmit")
        q = [call(env, "PostToolUse", tool_name="Bash", tool_input={"command": "grep -r TODO src"},
                  tool_response={"exit_code": 1}) for _ in range(5)]
        check("read-only commands that find nothing are not failures", all(x == (0, "") for x in q))

        call(env, "UserPromptSubmit", sid="s2")
        r = [bash_fail(env, sid="s2") for _ in range(2)]
        check("sessions are counted apart", all(x == (0, "") for x in r))

        p = subprocess.run([HOOK], input=b"not json", stdout=subprocess.PIPE, env=env)
        check("bad input: prints {} and exits 0", p.returncode == 0 and p.stdout.strip() == b"{}")
        stored = "".join(open(os.path.join(dp, f), encoding="utf-8", errors="replace").read()
                         for dp, _, fs in os.walk(tmp) for f in fs)
        check("state holds hashes and counts only, never the command or its output",
              "left-pad" not in stored and "npm test" not in stored)
    finally:
        shutil.rmtree(tmp)
    print("\n%s" % ("ALL PASS" if not FAILS else "%d FAILED" % len(FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
