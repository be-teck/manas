"""Thulla: one live board for every AI chat on this machine, coloured by what it needs from you.

  yellow  waiting on you: a question, or a tool call it wants you to allow
  red     not done: an error, a stop, a reply that never came, or to-dos left open
  orange  working right now
  green   done
  grey    idle: untouched for a day and not done

Reading only. Thulla opens the chat transcripts each tool already writes and never changes them:
  Claude Code   ~/.claude/projects/<folder>/<session>.jsonl   (Terminal and the desktop app's Code chats)
  Codex CLI     ~/.codex/sessions/**/rollout-*.jsonl
  Gemini CLI    ~/.gemini/tmp/*/chats/*.json
  Qwen Code     ~/.qwen/tmp/*/chats/*.json
  anything else state/thulla-feeds/*.json, one small file per chat in Thulla's own open format (see README)
  claude.ai     a data export you import once with `manas thulla import <file>`; claude.ai has no live feed

Your renames, pins, groups and archive marks live in state/thulla.json, so a transcript is never edited.
Stdlib only, no model, no network. The web page is served on 127.0.0.1 and every call needs the page's own token.
"""
import glob
import html
import json
import os
import re
import secrets
import shlex
import subprocess
import sys
import threading
import time
import zipfile

HOME = os.path.expanduser("~")
ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
STATE = os.path.join(ROOT, "state")
VAULT = os.path.join(ROOT, "vault")
PAGE = os.path.join(os.path.dirname(os.path.realpath(__file__)), "thulla.html")
CLAUDE = os.environ.get("THULLA_CLAUDE") or os.path.join(HOME, ".claude", "projects")
CODEX = os.environ.get("THULLA_CODEX") or os.path.join(os.environ.get("CODEX_HOME") or os.path.join(HOME, ".codex"), "sessions")
GEMINI = os.environ.get("THULLA_GEMINI") or os.path.join(HOME, ".gemini", "tmp")
QWEN = os.environ.get("THULLA_QWEN") or os.path.join(HOME, ".qwen", "tmp")
PORT = 7438
LIVE = 120          # seconds: a chat written to this recently is still working
IDLE = 24 * 3600    # a chat not done and untouched this long is idle
PAST = 24 * 3600    # a done chat older than this moves to Past
DAYS = 30           # transcripts older than this are not read
ORDER = {"waiting": 0, "failed": 1, "working": 2, "done": 3, "idle": 4}
SECRETISH = re.compile(r"(sk-[A-Za-z0-9_-]{12,}|gh[pousr]_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|xox[abpr]-[A-Za-z0-9-]{10,}"
                       r"|eyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{10,}|[A-Za-z0-9+/]{40,}={0,2})")
TROUBLE = re.compile(r"\b(fail(?:ed|s|ing)?|error|couldn'?t|could not|can'?t|cannot|unable to|blocked|not done)\b", re.I)
FILLER = re.compile(r"^(?:(?:hey|hi|hello|ok(?:ay)?|so|please|pls|plz|can you|could you|would you|i want you to|"
                    r"i want to|i need you to|help me|let'?s|claude)[\s,!.:]*)+", re.I)
SAFE_ID = re.compile(r"^[A-Za-z0-9._-]{4,80}$")


# ---------- small helpers
def mask(text):
    return SECRETISH.sub("...", text or "")


def one_line(text, n=90):
    t = " ".join(str(text or "").split())
    return t if len(t) <= n else t[:n - 1].rstrip() + "…"


def clean_title(text):
    """A first message turned into a short title: filler words gone, first sentence, capitalised, 60 characters."""
    t = " ".join(mask(text).split())
    t = re.sub(r"https?://\S+", "", t)
    t = FILLER.sub("", t).strip(" ,.-")
    t = re.split(r"(?<=[.!?])\s|\n", t, 1)[0].rstrip(".!? ")
    t = t[:1].upper() + t[1:]
    return one_line(t, 60) or "Untitled chat"


def epoch(ts):
    if isinstance(ts, (int, float)):
        return ts / 1000.0 if ts > 1e12 else float(ts)
    m = re.match(r"(\d{4})-(\d\d)-(\d\d)[T ](\d\d):(\d\d):(\d\d)(?:\.\d+)?(Z|[+-]\d\d:?\d\d)?$", str(ts or "").strip())
    if not m:
        return 0.0
    import calendar
    y, mo, d, h, mi, s = (int(x) for x in m.groups()[:6])
    t = calendar.timegm((y, mo, d, h, mi, s))
    z = m.group(7)
    if z and z != "Z":
        sign = 1 if z[0] == "+" else -1
        z = z[1:].replace(":", "")
        t -= sign * (int(z[:2]) * 3600 + int(z[2:]) * 60)
    return float(t)


def text_of(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(str(x.get("text") or "") for x in content
                        if isinstance(x, dict) and x.get("type") in ("text", "input_text", "output_text"))
    return ""


def asks(text):
    """True when a reply ends by asking you something."""
    tail = (text or "").strip().splitlines()[-3:]
    return any(line.rstrip(" *_`)").endswith("?") for line in tail)


def finish(row, last_kind, last_text, age):
    """The colour of a chat whose last turn was a finished reply."""
    todo = [t for t in row["todos"] if t["state"] != "completed"]
    if asks(last_text):
        row.update(state="waiting", why="asks: " + one_line(last_text.strip().splitlines()[-1], 80))
    elif todo:
        row.update(state="failed", why="%d to-do%s left" % (len(todo), "" if len(todo) == 1 else "s"))
    elif TROUBLE.search((last_text or "")[-400:]):
        row.update(state="failed", why="says: " + one_line(last_text.strip().splitlines()[-1], 80))
    else:
        row.update(state="done", why=one_line(last_text, 80) or "finished")


# ---------- Claude Code
def read_claude(path):
    """One Claude Code transcript as a row. Sidechain (helper) turns are skipped."""
    row = {"tool": "claude", "id": os.path.basename(path)[:-6], "file": path, "cwd": "", "first": "", "auto": "",
           "named": "", "turns": 0, "todos": [], "started": 0.0, "updated": os.path.getmtime(path)}
    pending, last = {}, ("", "", None)          # last: (kind, text, record)
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if not isinstance(d, dict):
                continue
            k = d.get("type")
            if k == "custom-title":
                row["named"] = str(d.get("customTitle") or "")
                continue
            if k == "summary":
                row["auto"] = str(d.get("summary") or "")
                continue
            if k not in ("user", "assistant") or d.get("isSidechain"):
                continue
            row["cwd"] = row["cwd"] or str(d.get("cwd") or "")
            row["started"] = row["started"] or epoch(d.get("timestamp"))
            m = d.get("message") if isinstance(d.get("message"), dict) else {}
            c = m.get("content")
            if k == "user":
                if d.get("isMeta"):
                    continue
                parts = c if isinstance(c, list) else [{"type": "text", "text": c or ""}]
                results = [p for p in parts if isinstance(p, dict) and p.get("type") == "tool_result"]
                for p in results:
                    pending.pop(p.get("tool_use_id"), None)
                if results:
                    bad = [p for p in results if p.get("is_error")]
                    last = ("result-error" if bad else "result", text_of(bad[0].get("content")) if bad else "", d)
                    continue
                t = text_of(parts)
                if t.startswith("[Request interrupted"):
                    last = ("interrupted", t, d)
                    continue
                if not t.strip() or t.lstrip().startswith("<"):
                    continue
                row["turns"] += 1
                row["first"] = row["first"] or t
                last = ("user", t, d)
            else:
                if d.get("isApiErrorMessage"):
                    last = ("api-error", text_of(c), d)
                    continue
                for p in c if isinstance(c, list) else []:
                    if isinstance(p, dict) and p.get("type") == "tool_use":
                        pending[p.get("id")] = p
                        if p.get("name") == "TodoWrite":
                            todos = (p.get("input") or {}).get("todos") or []
                            row["todos"] = [{"text": one_line(t.get("content"), 100), "state": t.get("status") or ""}
                                            for t in todos if isinstance(t, dict)]
                t = text_of(c)
                last = ("tool" if pending else "reply", t, d) if (t or pending) else last
    judge(row, last, pending)
    return row


def judge(row, last, pending):
    kind, text, rec = last
    stamp = epoch(rec.get("timestamp")) if rec else 0.0
    row["updated"] = max(stamp, row["updated"]) if stamp else row["updated"]
    age = time.time() - row["updated"]
    if not rec:
        row.update(state="idle", why="empty chat")
    elif kind == "api-error":
        row.update(state="failed", why="API error: " + one_line(re.sub(r"^\s*API Error:?\s*", "", text or ""), 70))
    elif kind == "interrupted":
        row.update(state="failed", why="stopped by you before it finished")
    elif pending:
        p = list(pending.values())[-1]
        name, inp = p.get("name") or "a tool", p.get("input") or {}
        if age < LIVE:
            row.update(state="working", why="running " + name)
        elif name == "AskUserQuestion":
            qs = inp.get("questions") or [{}]
            row.update(state="waiting", why="asks: " + one_line((qs[0] or {}).get("question") or "a question", 80))
        else:
            what = inp.get("command") or inp.get("file_path") or inp.get("url") or ""
            row.update(state="waiting", why=one_line("allow %s%s?" % (name, " `%s`" % what if what else ""), 90))
    elif kind in ("user", "result", "result-error"):
        if age < LIVE:
            row.update(state="working", why="thinking")
        else:
            row.update(state="failed", why="no reply came" + (" after an error: " + one_line(text, 60)
                                                               if kind == "result-error" else ""))
    else:
        finish(row, kind, text, age)
    if row["state"] not in ("done", "working") and age > IDLE:
        row.update(state="idle", why="untouched %dd · was: %s" % (age // 86400, row["why"]))


# ---------- Codex CLI
def read_codex(path):
    row = {"tool": "codex", "id": "", "file": path, "cwd": "", "first": "", "auto": "", "named": "", "turns": 0,
           "todos": [], "started": 0.0, "updated": os.path.getmtime(path)}
    last, pending = ("", "", None), {}
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            p = d.get("payload") if isinstance(d, dict) and isinstance(d.get("payload"), dict) else {}
            k, pk = d.get("type"), p.get("type")
            row["started"] = row["started"] or epoch(d.get("timestamp"))
            if k == "session_meta":
                row["id"], row["cwd"] = str(p.get("id") or ""), str(p.get("cwd") or "")
            elif k == "event_msg" and pk == "user_message":
                t = str(p.get("message") or "")
                if t.strip() and not t.lstrip().startswith("<"):
                    row["turns"] += 1
                    row["first"] = row["first"] or t
                    last = ("user", t, d)
            elif k == "event_msg" and pk == "agent_message":
                last = ("reply", str(p.get("message") or ""), d)
            elif k == "event_msg" and pk in ("task_complete", "turn_complete"):
                last = ("reply", str(p.get("last_agent_message") or last[1]), d)
            elif k == "event_msg" and pk in ("error", "stream_error"):
                last = ("api-error", str(p.get("message") or "error"), d)
            elif k == "event_msg" and pk in ("turn_aborted",):
                last = ("interrupted", "", d)
            elif k == "event_msg" and pk and pk.endswith("approval_request"):
                cmd = p.get("command")
                cmd = " ".join(cmd) if isinstance(cmd, list) else str(cmd or "a change")
                pending = {"x": {"name": "Shell" if "exec" in pk else "patch", "input": {"command": cmd}}}
                last = ("tool", "", d)
            elif k == "event_msg" and pk in ("exec_command_begin", "patch_apply_begin"):
                pending = {}
    row["id"] = row["id"] or os.path.basename(path)[:-6]
    judge(row, last, pending if last[0] == "tool" else {})
    return row


# ---------- Gemini CLI and Qwen Code (same chat file shape)
def read_gemini(path, tool):
    row = {"tool": tool, "id": os.path.basename(path)[:-5], "file": path, "cwd": "", "first": "", "auto": "",
           "named": "", "turns": 0, "todos": [], "started": 0.0, "updated": os.path.getmtime(path)}
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            d = json.load(f)
    except (OSError, ValueError):
        d = {}
    d = d if isinstance(d, dict) else {}
    row["id"] = str(d.get("sessionId") or row["id"])
    row["started"] = epoch(d.get("startTime"))
    last = ("", "", None)
    for m in d.get("messages") or []:
        if not isinstance(m, dict):
            continue
        k, t = m.get("type"), text_of(m.get("content")) if not isinstance(m.get("content"), str) else m["content"]
        rec = {"timestamp": m.get("timestamp") or d.get("lastUpdated")}
        if k == "user" and t.strip() and not t.lstrip().startswith(("<", "/")):
            row["turns"] += 1
            row["first"] = row["first"] or t
            last = ("user", t, rec)
        elif k in ("gemini", "qwen", "model", "assistant"):
            last = ("reply", t, rec)
        elif k == "error":
            last = ("api-error", t, rec)
    judge(row, last, {})
    return row


# ---------- open feed: any tool or script can report a chat
def read_feed(path):
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
    state = d.get("state") if d.get("state") in ORDER else "idle"
    upd = epoch(d.get("updated")) or os.path.getmtime(path)
    return {"tool": one_line(d.get("tool") or "feed", 20), "id": one_line(d.get("id") or os.path.basename(path)[:-5], 80),
            "file": path, "cwd": str(d.get("cwd") or ""), "first": str(d.get("title") or ""), "auto": "", "named": "",
            "turns": int(d.get("turns") or 0), "state": state, "why": one_line(mask(d.get("detail") or ""), 90),
            "todos": [{"text": one_line(t, 100), "state": "pending"} for t in d.get("next") or [] if isinstance(t, str)],
            "started": epoch(d.get("started")), "updated": upd,
            "link": d.get("link") if str(d.get("link") or "").startswith("https://") else ""}


# ---------- the board
class Board:
    def __init__(self, root=ROOT):
        self.root, self.cache, self.lock = root, {}, threading.Lock()
        self.meta_path = os.path.join(root, "state", "thulla.json")
        self.feeds = os.path.join(root, "state", "thulla-feeds")
        self.imports = os.path.join(root, "state", "thulla-claude-ai.json")

    def sources(self):
        cut = time.time() - DAYS * 86400
        found = [(p, read_claude) for p in glob.glob(os.path.join(CLAUDE, "*", "*.jsonl"))]
        found += [(p, read_codex) for p in glob.glob(os.path.join(CODEX, "**", "rollout-*.jsonl"), recursive=True)]
        found += [(p, lambda x: read_gemini(x, "gemini")) for p in glob.glob(os.path.join(GEMINI, "*", "chats", "*.json"))]
        found += [(p, lambda x: read_gemini(x, "qwen")) for p in glob.glob(os.path.join(QWEN, "*", "chats", "*.json"))]
        found += [(p, read_feed) for p in glob.glob(os.path.join(self.feeds, "*.json"))]
        for p, fn in found:
            try:
                st = os.stat(p)
            except OSError:
                continue
            if st.st_mtime >= cut:
                yield p, fn, (st.st_mtime, st.st_size)

    def meta(self):
        try:
            with open(self.meta_path, encoding="utf-8") as f:
                d = json.load(f)
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def save_meta(self, d):
        os.makedirs(os.path.dirname(self.meta_path), exist_ok=True)
        tmp = self.meta_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, indent=1, sort_keys=True)
        os.replace(tmp, self.meta_path)

    def rows(self):
        """Every chat, coloured and titled. A file is parsed again when it changed, or after a minute if it is not
        done yet, so a chat that went quiet turns from working to waiting, red or idle on its own."""
        out, seen, meta = [], set(), self.meta()
        with self.lock:
            for p, fn, sig in self.sources():
                seen.add(p)
                hit = self.cache.get(p)
                stale = hit and hit[1]["state"] != "done" and time.time() - hit[2] > 60
                if not hit or hit[0] != sig or stale:
                    try:
                        hit = (sig, fn(p), time.time())
                    except (OSError, ValueError, TypeError, AttributeError):
                        continue
                    self.cache[p] = hit
                out.append(dict(hit[1]))
            for p in set(self.cache) - seen:
                del self.cache[p]
        now = time.time()
        for r in out:
            r["key"] = "%s:%s" % (r["tool"], r["id"])
            m = meta.get(r["key"]) or {}
            r["project"] = os.path.basename(r["cwd"].rstrip("/")) if r["cwd"] else ""
            auto = clean_title(r["first"]) if r["first"].strip() else ("Chat in " + r["project"] if r["project"] else "Untitled chat")
            r["title"] = one_line(m.get("title") or r["named"] or r["auto"] or auto, 70)
            r["first"] = one_line(mask(r["first"]), 200)
            r["pin"], r["group"], r["archived"] = bool(m.get("pin")), str(m.get("group") or ""), bool(m.get("archived"))
            r["tab"] = "past" if r["archived"] or (r["state"] == "done" and now - r["updated"] > PAST) else "now"
            r.pop("file", None)
        out.sort(key=lambda r: (not r["pin"], ORDER.get(r["state"], 9), -r["updated"]))
        return out

    def plans(self, rows):
        """Next: every open to-do a chat left, then every unchecked box in your notes."""
        nxt = []
        for r in rows:
            if r["archived"]:
                continue
            for t in r["todos"]:
                if t["state"] != "completed":
                    nxt.append({"text": t["text"], "from": r["title"], "key": r["key"], "doing": t["state"] == "in_progress"})
        for d, dirs, files in os.walk(os.path.join(self.root, "vault")):
            dirs[:] = [x for x in dirs if not x.startswith(".")]
            for n in sorted(files):
                if not n.endswith(".md"):
                    continue
                try:
                    with open(os.path.join(d, n), encoding="utf-8", errors="replace") as f:
                        for line in f:
                            m = re.match(r"\s*[-*] \[ \] (.+)", line)
                            if m:
                                nxt.append({"text": one_line(m.group(1), 100), "from": n[:-3], "key": "", "doing": False})
                except OSError:
                    continue
        return nxt

    def imported(self):
        try:
            with open(self.imports, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return []

    def snapshot(self):
        rows = self.rows()
        counts = {s: sum(1 for r in rows if r["state"] == s and r["tab"] == "now") for s in ORDER}
        return {"at": time.time(), "chats": rows, "next": self.plans(rows), "claude_ai": self.imported(),
                "counts": counts, "groups": sorted({r["group"] for r in rows if r["group"]})}

    def set_meta(self, key, **change):
        with self.lock:
            d = self.meta()
            m = d.get(key) or {}
            for k, v in change.items():
                if k == "title":
                    v = one_line(v, 70)
                if v in ("", False, None):
                    m.pop(k, None)
                else:
                    m[k] = v
            if m:
                d[key] = m
            else:
                d.pop(key, None)
            self.save_meta(d)

    def tidy(self):
        """Archive what is finished or dead: done over a day, idle over a week, empty chats. Undo by unarchiving."""
        now, n = time.time(), 0
        for r in self.rows():
            old = now - r["updated"]
            if r["archived"] or r["pin"]:
                continue
            if (r["state"] == "done" and old > PAST) or (r["state"] == "idle" and old > 7 * 86400) or not r["turns"]:
                self.set_meta(r["key"], archived=True)
                n += 1
        return n

    def open_command(self, key):
        """The command that resumes a chat in its own folder, or None."""
        tool, _, sid = key.partition(":")
        r = next((x for x in self.rows() if x["key"] == key), None)
        if not r or not SAFE_ID.match(sid):
            return None
        run = {"claude": "claude --resume", "codex": "codex resume", "gemini": "gemini --resume",
               "qwen": "qwen --resume"}.get(tool)
        if not run:
            return None
        cd = "cd %s && " % shlex.quote(r["cwd"]) if r["cwd"] and os.path.isdir(r["cwd"]) else ""
        return "%s%s %s" % (cd, run, shlex.quote(sid))


def open_in_terminal(cmd):
    """macOS: a new Terminal window running the command. Elsewhere the page copies the command for you."""
    if sys.platform != "darwin":
        return False
    script = 'tell application "Terminal"\nactivate\ndo script %s\nend tell' % json.dumps(cmd)
    return subprocess.call(["/usr/bin/osascript", "-e", script], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0


# ---------- claude.ai export
def import_claude_ai(src, root=ROOT):
    """Titles and dates from a claude.ai data export (the zip or its conversations.json). Message text is not kept."""
    if zipfile.is_zipfile(src):
        with zipfile.ZipFile(src) as z:
            name = next((n for n in z.namelist() if n.endswith("conversations.json")), None)
            if not name:
                raise ValueError("no conversations.json in that zip")
            data = json.loads(z.read(name).decode("utf-8", "replace"))
    else:
        with open(src, encoding="utf-8") as f:
            data = json.load(f)
    rows = []
    for c in data if isinstance(data, list) else []:
        if not isinstance(c, dict) or not c.get("uuid"):
            continue
        msgs = c.get("chat_messages") or []
        first = next((text_of(m.get("content")) or str(m.get("text") or "") for m in msgs
                      if isinstance(m, dict) and m.get("sender") == "human"), "")
        uid = str(c["uuid"])
        rows.append({"id": uid, "title": one_line(mask(c.get("name") or "") or clean_title(first), 70),
                     "updated": epoch(c.get("updated_at") or c.get("created_at")), "turns": len(msgs),
                     "link": "https://claude.ai/chat/" + uid if SAFE_ID.match(uid) else ""})
    rows.sort(key=lambda r: -r["updated"])
    os.makedirs(os.path.join(root, "state"), exist_ok=True)
    with open(os.path.join(root, "state", "thulla-claude-ai.json"), "w", encoding="utf-8") as f:
        json.dump(rows, f)
    return len(rows)


# ---------- terminal view
def render(snap, color=True):
    c = {"waiting": "\033[38;2;255;193;7m", "failed": "\033[38;2;255;107;128m", "working": "\033[38;2;215;119;87m",
         "done": "\033[38;2;78;186;101m", "idle": "\033[38;2;153;153;153m"} if color else {}
    off, dim = ("\033[0m", "\033[2m") if color else ("", "")
    dot = {"waiting": "●", "failed": "●", "working": "◐", "done": "●", "idle": "○"}
    head = {"waiting": "WAITING ON YOU", "failed": "NOT DONE", "working": "WORKING", "done": "DONE", "idle": "IDLE"}
    lines, now = [], snap["at"]
    for s in ORDER:
        rows = [r for r in snap["chats"] if r["state"] == s and r["tab"] == "now"]
        if not rows:
            continue
        lines.append("%s%s (%d)%s" % (c.get(s, ""), head[s], len(rows), off))
        for r in rows[:12]:
            ago = now - r["updated"]
            age = "%dm" % (ago // 60) if ago < 3600 else "%dh" % (ago // 3600) if ago < 86400 else "%dd" % (ago // 86400)
            lines.append("  %s%s%s %-44s %s%-8s %s %s%s" % (c.get(s, ""), dot[s], off, one_line(r["title"], 44),
                                                         dim, r["tool"], age, one_line(r["why"], 50), off))
    if snap["next"]:
        lines.append("NEXT (%d)" % len(snap["next"]))
        lines += ["  ○ %s %s· %s%s" % (one_line(n["text"], 60), dim, one_line(n["from"], 30), off) for n in snap["next"][:8]]
    return "\n".join(lines) or "No chats in the last %d days." % DAYS


# ---------- the local web page
def serve(port=PORT, open_browser=True, root=ROOT):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    board, token = Board(root), secrets.token_urlsafe(24)
    hosts = {"127.0.0.1:%d" % port, "localhost:%d" % port}

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def send(self, code, body, kind="application/json"):
            b = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", kind + "; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                             "script-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def allowed(self):
            return self.headers.get("Host") in hosts and secrets.compare_digest(self.headers.get("X-Thulla") or "", token)

        def do_GET(self):
            if self.headers.get("Host") not in hosts:
                return self.send(403, {"error": "host"})
            if self.path in ("/", "/index.html"):
                with open(PAGE, encoding="utf-8") as f:
                    page = f.read().replace("__TOKEN__", html.escape(token))
                return self.send(200, page.encode(), "text/html")
            if self.path == "/api/board" and self.allowed():
                return self.send(200, board.snapshot())
            self.send(404 if self.allowed() else 403, {"error": "no"})

        def do_POST(self):
            if not self.allowed():
                return self.send(403, {"error": "token"})
            try:
                n = min(int(self.headers.get("Content-Length") or 0), 65536)
                d = json.loads(self.rfile.read(n) or b"{}")
            except ValueError:
                return self.send(400, {"error": "json"})
            key = str(d.get("key") or "")
            if self.path == "/api/meta" and key:
                ch = {k: d[k] for k in ("title", "pin", "group", "archived") if k in d}
                board.set_meta(key, **ch)
                return self.send(200, {"ok": True})
            if self.path == "/api/tidy":
                return self.send(200, {"ok": True, "archived": board.tidy()})
            if self.path == "/api/open" and key:
                cmd = board.open_command(key)
                if not cmd:
                    return self.send(404, {"error": "can't open that chat from here"})
                return self.send(200, {"ok": True, "opened": open_in_terminal(cmd), "command": cmd})
            self.send(404, {"error": "no"})

    srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    url = "http://127.0.0.1:%d/" % port
    print("Thulla is live at %s  (Ctrl+C to stop)" % url)
    if open_browser and sys.platform == "darwin":
        subprocess.call(["/usr/bin/open", url])
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
