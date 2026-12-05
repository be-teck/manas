#!/usr/bin/python3 -ISB
"""Loop guard: a hook for PreToolUse, PostToolUse, PostToolUseFailure, UserPromptSubmit, Stop, SubagentStop.

Rules only, offline, stdlib only. Counts how often the same command fails with no edit between (R1: 3) and how often
the same error signature recurs (R2: 4), and once a loop shows, hands the chat one line asking it to stop and think.
State is hashes and counts per session under <MANAS_STATE or ~/Manas/state>/loopguard/; raw commands, output and file
contents are never stored. Prints exactly one JSON object ({} when silent). Any error: {}, exit 0, never 2."""
import calendar
import fcntl
import hashlib
import json
import os
import re
import shlex
import sys
import time

MAX_STDIN = 2 << 20
R1_AT = 3                     # the same command failing, no edit between
R2_AT = 4                     # the same error signature, edits or not
NUDGES_PER_TURN = 2
IDLE_RESET = 1800             # seconds; a subagent that never sends Stop must not stay capped
TURN_ENDS = ("UserPromptSubmit", "Stop", "SubagentStop")   # subagents never see UserPromptSubmit
EDIT_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")
READ_ONLY = ("grep", "rg", "test", "diff", "ls", "find")   # a non-zero exit here is an answer, not a failure
NEUTRAL = ("cd", "pushd", "popd", "sleep", "true")          # neither read nor write; ignored inside a chain
PREFIXES = ("sudo", "env", "time", "nohup", "command", "builtin", "exec")
SYS_BIN = ("/bin", "/usr/bin", "/usr/local/bin", "/opt/homebrew/bin")
WRITES = {"find": ("-delete", "-exec", "-execdir", "-ok", "-okdir", "-fprint", "-fprint0", "-fprintf", "-fls"),
          "rg": ("--pre",)}
ASSIGN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
CODE_KEYS = ("exit_code", "exitCode", "returncode")
TEXT_KEYS = ("stderr", "error", "stdout", "output")
NUDGE = ("Loop check: {who} failed {n} times the same way; {m} edits did not change it. Stop retrying. Name the cause "
         "you now believe, test it with one read-only step, then change approach or tell the user what blocks.")
HEX = re.compile(r"0x[0-9a-fA-F]+|\b[0-9a-fA-F]{8,}\b")
PATH = re.compile(r"(?<![\w.])(?:~|\.{1,2})?/[\w.\-/@+~%]+")
DIGITS = re.compile(r"\d+")
EXIT_LINE = re.compile(r"^(?:error:?\s*)?(?:command )?(?:failed )?exit(?:ed)?(?: with)?(?: code| status)?[\s:]*-?\d+\.?$",
                       re.I)
ERRORISH = re.compile(r"error|exception|fail|fatal|denied|not found|cannot|can't|no such|invalid|refused|timed out|"
                      r"panic|abort|undefined|missing|unable", re.I)
SIG_TEXT = 200000             # characters of each text read for the signature
SIG_LINES = 40


def state_dir():
    base = os.environ.get("MANAS_STATE") or os.path.join(os.path.expanduser("~"), "Manas", "state")
    return os.path.join(base, "loopguard")


def now_utc():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def h(text):
    return hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()[:16]


def fresh():
    return {"v": 1, "calls": 0, "cmd_fail": {}, "sig": {}, "edits": {}, "edits_since_fail": 0, "nudges": 0,
            "ts": now_utc(), "cmd_sig": {}, "pending": None}


def reset_turn(st):
    st.update(cmd_fail={}, sig={}, edits={}, edits_since_fail=0, nudges=0, cmd_sig={}, pending=None)


def idle_for(st):
    """Seconds since the state's ts (UTC); 0 when it cannot be read."""
    try:
        then = calendar.timegm(time.strptime(st["ts"][:19], "%Y-%m-%dT%H:%M:%S"))
    except (KeyError, TypeError, ValueError):
        return 0
    return time.time() - then


def clean(st):
    """Keep the shape whatever is on disk."""
    base = fresh()
    if not isinstance(st, dict):
        return base
    for k, d in base.items():
        v = st.get(k, d)
        if isinstance(d, dict):
            v = v if isinstance(v, dict) else d
            want = str if k == "cmd_sig" else int
            v = {a: b for a, b in v.items() if isinstance(b, want) and not isinstance(b, bool)}
        if isinstance(d, int) and (not isinstance(v, int) or isinstance(v, bool)):
            v = d
        base[k] = v
    p = base["pending"]                   # a held nudge is {"who": str, "n": int, "m": int} or nothing
    ok = isinstance(p, dict) and isinstance(p.get("who"), str) and \
        all(isinstance(p.get(k), int) and not isinstance(p.get(k), bool) for k in ("n", "m"))
    base["pending"] = {"who": p["who"], "n": p["n"], "m": p["m"]} if ok else None
    return base


def command_of(p):
    ti = p.get("tool_input")
    if isinstance(ti, dict) and isinstance(ti.get("command"), str):
        return ti["command"]
    return ""


def segments(cmd):
    """The simple commands of a shell line, split on ; & | ( ) and newlines, redirections dropped. None when the line
    cannot be read safely (command substitution, unbalanced quotes). Over-splitting only makes the answer stricter."""
    if "$(" in cmd or "`" in cmd or "<(" in cmd or ">(" in cmd:
        return None
    lex = shlex.shlex(cmd, posix=True, punctuation_chars="();<>|&\n")
    lex.whitespace = " \t\r"
    lex.whitespace_split = True
    lex.commenters = ""
    try:
        toks = list(lex)
    except ValueError:
        return None
    segs, cur, skip = [], [], False
    for tok in toks:
        if tok and set(tok) <= set("();<>|&\n"):
            if set(tok) <= set("<>&") and ("<" in tok or ">" in tok):
                skip = True               # a redirection: drop it and its target
                continue
            segs.append(cur)
            cur, skip = [], False
            continue
        if skip:
            skip = False
            continue
        cur.append(tok)
    segs.append(cur)
    return [s for s in segs if s]


def head(words):
    """Program name of one simple command, past VAR=value and sudo/env/time prefixes; "" when not a plain name."""
    i, after_prefix = 0, False
    while i < len(words):
        w = words[i]
        if ASSIGN.match(w) or w in PREFIXES or (after_prefix and w.startswith("-")):
            after_prefix = after_prefix or w in PREFIXES
            i += 1
            continue
        if "/" in w and os.path.dirname(w) not in SYS_BIN:
            return "", i                  # ./test, bin/find: a script, not the system tool
        return os.path.basename(w), i
    return "", i


def read_only(cmd):
    """True only when every command in the line is a read-only tool (cd/sleep allowed between) and none can write."""
    segs = segments(cmd) if cmd else None
    if not segs:
        return False
    seen = False
    for words in segs:
        name, i = head(words)
        if name in NEUTRAL:
            continue
        writes = WRITES.get(name, ())
        if name not in READ_ONLY or (writes and any(w.startswith(writes) for w in words[i + 1:])):
            return False
        seen = True
    return seen


def identity(p, cmd):
    """Hash of what was run: the command for a shell, the tool's own input for any other tool."""
    if cmd:
        return h("cmd\0" + " ".join(cmd.split()))
    return h("tool\0" + str(p.get("tool_name")) + json.dumps(p.get("tool_input"), sort_keys=True, default=str))


def tool_response(p):
    tr = p.get("tool_response")
    return tr if isinstance(tr, dict) else {}


def interrupted(p):
    return p.get("is_interrupt") is True or tool_response(p).get("interrupted") is True


def failed(p, event):
    if event == "PostToolUseFailure":
        return True
    tr = tool_response(p)
    if tr.get("is_error") is True:
        return True
    return any(isinstance(tr.get(k), int) and not isinstance(tr.get(k), bool) and tr.get(k) != 0 for k in CODE_KEYS)


def signature(p):
    """Hash of the error lines with digits, paths and hex stripped, order ignored; the last line when none looks like
    an error; "" when there is no text. "Exit code N" and traceback headers are skipped: every failure shares them."""
    tr = tool_response(p)
    texts = [p.get("error")] + [tr.get(k) for k in TEXT_KEYS]
    lines = []
    for t in texts:
        if not isinstance(t, str):
            continue
        for line in t[:SIG_TEXT].splitlines():
            line = line.strip()
            if not line or EXIT_LINE.match(line) or line.lower().startswith("traceback (most recent call last)"):
                continue
            line = " ".join(DIGITS.sub("", PATH.sub("", HEX.sub("", line))).lower().split())
            if line:
                lines.append(line)
    if not lines:
        return ""
    picked = sorted(set(l for l in lines if ERRORISH.search(l))) or lines[-1:]
    return h("\n".join(picked[:SIG_LINES]))


def bump(d, k):
    d[k] = d.get(k, 0) + 1
    return d[k]


def nudge_text(who, n, m):
    return NUDGE.format(who=who, n=n, m=m)


def heard(st):
    """A held nudge is being said now: failures while it waited do not count toward the next one."""
    st["cmd_fail"], st["sig"], st["cmd_sig"], st["edits_since_fail"] = {}, {}, {}, 0


def step(st, p, event):
    """Update the state for one event. Returns (text, rule, n, m): the nudge to print, or ("", ...) when silent.
    A nudge raised on a failure event is only flagged; the next PreToolUse or PostToolUse delivers it, once."""
    if event == "PreToolUse":             # delivery only: a loop of pure failures never reaches a PostToolUse
        pending, st["pending"] = st["pending"], None
        if not isinstance(pending, dict):
            return "", "", 0, 0
        heard(st)
        return nudge_text(pending.get("who", "A command"), pending.get("n", 0), pending.get("m", 0)), "", 0, 0
    pending = st["pending"] if event == "PostToolUse" else None
    if pending:
        st["pending"] = None
        heard(st)
    text, rule, n, m = trigger(st, p, event)
    if not text and isinstance(pending, dict):
        text = nudge_text(pending.get("who", "A command"), pending.get("n", 0), pending.get("m", 0))
    return text, rule, n, m


def trigger(st, p, event):
    if event in TURN_ENDS:
        reset_turn(st)
        return "", "", 0, 0
    st["calls"] += 1
    tool = p.get("tool_name") if isinstance(p.get("tool_name"), str) else "tool"
    cmd = command_of(p)
    if interrupted(p) or read_only(cmd):
        return "", "", 0, 0
    bad = failed(p, event)
    if tool in EDIT_TOOLS and not bad:
        ti = p.get("tool_input") if isinstance(p.get("tool_input"), dict) else {}
        path = ti.get("file_path") or ti.get("notebook_path")
        bump(st["edits"], h(os.path.basename(path)) if isinstance(path, str) and path else "?")   # hashes only
        st["edits_since_fail"] += 1
        st["cmd_fail"] = {}               # an edit between failures ends the R1 run
        return "", "", 0, 0
    ident = identity(p, cmd)
    if not bad:
        st["cmd_fail"].pop(ident, None)   # it passes now: progress
        st["sig"].pop(st["cmd_sig"].pop(ident, None), None)
        return "", "", 0, 0
    n1 = bump(st["cmd_fail"], ident)
    sig = signature(p)
    n2 = 0
    if sig:
        n2 = bump(st["sig"], sig)
        st["cmd_sig"][ident] = sig
    rule, n = ("R1", n1) if n1 >= R1_AT else ("R2", n2) if n2 >= R2_AT else ("", 0)
    if not rule or st["nudges"] >= NUDGES_PER_TURN or st["pending"]:   # a held nudge is never overwritten or recounted
        return "", "", 0, 0
    m = st["edits_since_fail"]
    st["nudges"] += 1
    who = " ".join(cmd.split()[:2]) if cmd else tool
    st["cmd_fail"], st["sig"], st["cmd_sig"], st["edits_since_fail"] = {}, {}, {}, 0
    if event == "PostToolUseFailure":
        st["pending"] = {"who": tool, "n": n, "m": m}
        return "", rule, n, m             # counted and logged now, said on the next PostToolUse
    return nudge_text(who, n, m), rule, n, m


def locked_update(folder, name, p, event):
    os.makedirs(folder, mode=0o700, exist_ok=True)
    os.chmod(folder, 0o700)
    lock = os.open(os.path.join(folder, name + ".lock"), os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX)
        path = os.path.join(folder, name + ".json")
        try:
            with open(path, "r", encoding="utf-8") as f:
                st = clean(json.load(f))
        except (OSError, ValueError):
            st = fresh()
        if idle_for(st) > IDLE_RESET:
            reset_turn(st)
        text, rule, n, m = step(st, p, event)
        if event == "PreToolUse" and not text:
            return ""                     # nothing held: touch nothing
        st["ts"] = now_utc()
        tmp = "%s.%d.tmp" % (path, os.getpid())
        try:
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(st, f)
            os.replace(tmp, path)
        except BaseException:
            try:
                os.unlink(tmp)            # never leave a half-written temp behind
            except OSError:
                pass
            raise
        if rule:
            row = json.dumps({"ts": st["ts"], "rule": rule, "event": event, "n": n, "m": m})
            try:                          # the state is committed: a failed log line must not eat the nudge
                fd = os.open(os.path.join(folder, "nudges.jsonl"), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
                with os.fdopen(fd, "a", encoding="utf-8") as f:
                    f.write(row + "\n")
            except OSError:
                pass
        return text
    finally:
        os.close(lock)                    # closing drops the lock


def main():
    out = {}
    try:
        raw = sys.stdin.buffer.read(MAX_STDIN + 1)
        if len(raw) > MAX_STDIN:
            return
        p = json.loads(raw)
        event = p.get("hook_event_name") if isinstance(p, dict) else None
        sid, agent = p.get("session_id"), p.get("agent_id") or ""
        if event not in ("PreToolUse", "PostToolUse", "PostToolUseFailure") + TURN_ENDS or not isinstance(sid, str) \
                or not sid or not isinstance(agent, str) or (event == "SubagentStop" and not agent):
            return                        # a SubagentStop that names no agent must not reset the parent's state
        text = locked_update(state_dir(), h(sid + "\0" + agent), p, event)
        if text:
            out = {"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}}
    except BaseException:
        out = {}
    finally:
        try:
            sys.stdout.write(json.dumps(out) + "\n")
            sys.stdout.flush()
        except BaseException:
            pass


if __name__ == "__main__":
    main()
    os._exit(0)                           # skip the exit-time flush: a closed pipe there turns exit 0 into 120
