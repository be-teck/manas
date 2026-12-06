#!/usr/bin/python3 -ISB
"""PostToolUse(Bash) watcher: every delete a session runs becomes one JSON line per target in state/forget.jsonl.

Record-only: it never blocks, never prints and always exits 0. The guard's lexer is borrowed read-only, so nothing here
changes what the guard decides. A path in a private data area (config.json "private_areas") keeps its kind only, a
secret path keeps its folder's kind only, and only the delete's own segment is stored, never with anything secret-looking in it.
"""
import sys

# the guard's rules are read from source (see core()); a bytecode cache is a file any shell could replace
sys.dont_write_bytecode = True

# ---------- the quick look: a command with no delete word in it leaves before anything is imported
# every word the delete parser acts on (rm, unlink, rmdir and trash as commands, mv into the Trash, find -delete,
# git clean, npm cache clean, brew cleanup, docker rm / rmi / remove / prune), at any depth of ssh, sh -c or eval
VERBS = ("rm", "rmdir", "rmi", "unlink", "trash", "mv", "-delete", "clean", "cleanup", "prune", "remove")
WORD = frozenset("abcdefghijklmnopqrstuvwxyz0123456789_.-")
JSON_ESC = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f", "/": "/", "\\": "\\", '"': '"'}


def maybe_delete(cmd):
    """False only when the text cannot hold a delete the parser below would find. With the backslashes and quotes the
    shell drops taken out, a verb counts unless a word character touches it on either side: nothing the shell or the
    parser does, at any depth, splits those apart again, so the verb is never a whole command or option there."""
    # casefold, as the disk does: RM, unlinK (Kelvin sign) and traſh all run the real command
    low = cmd.casefold()
    if "$'" in low.replace("\\", "").replace('"', "").replace("\n", ""):
        return True  # $'\x72m' spells rm in escapes
    c = low.replace("\\\n", "\0").replace("\\", "").replace('"', "").replace("'", "")
    j = c.replace("\0", "")
    # a line join that was taken out may also have ended a word, so it counts as an edge
    cut = set()
    if "\0" in c:
        k = 0
        for ch in c:
            if ch == "\0":
                cut.add(k)
            else:
                k += 1
    n = len(j)
    for v in VERBS:
        p = j.find(v)
        while p >= 0:
            e = p + len(v)
            if (p == 0 or p in cut or j[p - 1] not in WORD) and (e == n or e in cut or j[e] not in WORD):
                return True
            p = j.find(v, p + 1)
    return False


def escaped(raw, k):
    n = 0
    while k > n and raw[k - n - 1] == "\\":
        n += 1
    return n % 2 == 1


def json_text(raw, i):
    """The JSON string whose body starts at raw[i], decoded."""
    out = []
    while True:
        q, b = raw.find('"', i), raw.find("\\", i)
        if q < 0:
            raise ValueError("open string")
        if b < 0 or q < b:
            out.append(raw[i:q])
            return "".join(out)
        out.append(raw[i:b])
        c = raw[b + 1:b + 2]
        if c == "u":
            out.append(chr(int(raw[b + 2:b + 6], 16)))
            i = b + 6
        else:
            out.append(JSON_ESC[c])
            i = b + 2


def commands(raw):
    """Every string value under a "command" key, read without the json module (loading it costs about 30 ms).
    None when the text is not plain enough to read this way."""
    # the hook's JSON escapes only control characters and lone surrogates; any other \u could spell a key's letters
    k = raw.find("\\u")
    while k >= 0:
        if not escaped(raw, k):
            c = int(raw[k + 2:k + 6], 16)
            if c >= 0x20 and not 0xD800 <= c <= 0xDFFF:
                return None
        k = raw.find("\\u", k + 2)
    out, k = [], raw.find('"command"')
    while k >= 0:
        j = k + 9
        while raw[j:j + 1] in (" ", "\t", "\n", "\r"):
            j += 1
        if not escaped(raw, k) and raw[j:j + 1] == ":":
            j += 1
            while raw[j:j + 1] in (" ", "\t", "\n", "\r"):
                j += 1
            if raw[j:j + 1] == '"':
                out.append(json_text(raw, j + 1))
        k = raw.find('"command"', k + 9)
    return out


RAW = b""
if __name__ == "__main__":
    try:
        RAW = sys.stdin.buffer.read()
        found = commands(RAW.decode("utf-8", "replace"))
        quick = found is not None and not any(maybe_delete(c) for c in found)
    except BaseException:
        quick = False
    if quick:
        sys.exit(0)

import os, re, json, time, shlex

HERE = os.path.dirname(os.path.abspath(__file__))
HOME = os.path.expanduser("~")
STATE = os.environ.get("MANAS_FORGET_DIR") or os.path.join(HOME, "Manas", "state")
LEDGER = os.path.join(STATE, "forget.jsonl")
ENGINE = os.path.join(os.path.dirname(HERE), "engine")
MAX_TARGETS = 200
CMD_MAX = 200
WHY_MAX = 160

WHY = re.compile(r"#\s*why:\s*([^\n]+)", re.I)
WALL_HINT = re.compile(r"[\d@₹$€£]|TASK-|\bUTR|\bINR|\bRs\b|\bc[a-z0-9]{24}\b")
# what never goes into the delete log, even inside a command: money, phone numbers, emails, record ids, bank refs
WALL_MARKS = {
    "money": re.compile(r"(?:[₹$€£]|\bRs\.?|\bINR|\bUSD)\s?\d|\b\d[\d,.]*\s?(?:lakhs?|crores?|cr)\b", re.I),
    "phone": re.compile(r"(?<![\d.])\+?\d[\d ()-]{8,}\d(?![\d.])"),
    "email": re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)*\.(?!service\b|timer\b|socket\b|target\b|local\b)[a-z]{2,}\b", re.I),
    "record id": re.compile(r"\bc[a-z0-9]{24}\b|\bTASK-[A-Z0-9]{5,}\b"),
    "bank ref": re.compile(r"(?i:\bUTR\s*(?:no\.?|number|#|:|-)?\s*[A-Z0-9]{8,}\b)|\b[A-Z]{4}0[A-Z0-9]{6}\b"),
}
RM_LIKE = {"rm", "unlink", "rmdir", "trash"}

# ---------- kinds: the path with its variable parts folded
UUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
STAMP = re.compile(r"(?<![0-9A-Za-z])\d{4}-?\d{2}-?\d{2}(?:[T_ -]?\d{2}[:.-]?\d{2}(?:[:.-]?\d{2})?(?:\.\d+)?Z?)?(?!\d)")
HEXID = re.compile(r"(?<![0-9A-Za-z])(?=[0-9a-f]*\d)(?=[0-9a-f]*[a-f])[0-9a-f]{7,}(?![0-9A-Za-z])")
# build and release ids (5jGp3QCqcTpm): mixed case with digits; real words carry a run of lower-case letters
MIXID = re.compile(r"(?<![0-9A-Za-z])(?=[A-Za-z0-9]*\d)(?=[A-Za-z0-9]*[A-Z])(?=[A-Za-z0-9]*[a-z])(?![A-Za-z0-9]*[a-z]{4})"
                   r"[A-Za-z0-9]{6,}(?![0-9A-Za-z])")
SHARD = re.compile(r"^[0-9a-f]{1,3}$")
NUM = re.compile(r"(?<![0-9A-Za-z])v?\d+(?:\.\d+)*(?![0-9A-Za-z])")
COLLAPSE = re.compile(r"\*(?:[-_.:+ ]*\*)+")
VAR_FOLDERS = re.compile(r"^(?:/private)?/var/folders/[^/]+/[^/]+/")
# one level inside these, every name is the same kind of thing
COLLECTIONS = {"~/Library/Caches", "~/Library/Logs", "~/.Trash", "/var/log", "/tmp", "/private/tmp", "/var/cache",
               "/Library/Caches", "~/.cache", "~/.npm/_cacache", "~/Library/Developer/Xcode/DerivedData",
               "~/Library/Developer/CoreSimulator/Caches", "/var/folders/*/*/T",
               "~/.claude/jobs/*/tmp"}  # a job's scratch: car, car2, car-k8c are one kind of thing
LOG_DIRS = {"/var/log", "~/Library/Logs"}
COLL_DEPTH = max(c.count("/") + 1 for c in COLLECTIONS)
FILE_EXT = re.compile(r"\.(gz|bz2|xz|zst|zip|tgz|tar|log|txt|json|tmp|crash|ips|diag|dmg|pkg|png|jpe?g|pdf|mp4|mov|"
                      r"sqlite|db|old|bak)$", re.I)

# ---------- the private wall: data paths under these areas are stored as their kind only.
# config.json: "private_areas" (folders, ~ allowed) and "prod_hosts" (every data path on those hosts is walled)
def _cfg():
    try:
        with open(os.environ.get("MANAS_CONFIG") or os.path.join(HOME, "Manas", "config.json"), encoding="utf-8") as f:
            c = json.load(f)
        return c if isinstance(c, dict) else {}
    except (OSError, ValueError):
        return {}


CFG = _cfg()
_AREAS = [str(a).rstrip("/") for a in (CFG.get("private_areas") or []) if str(a).strip()]
PRIVATE_AREA = re.compile(r"^(?:%s)(?:/|$)" % "|".join(re.escape(a) for a in _AREAS)) if _AREAS else None
DB_SEALED = re.compile(r"^(?:/var/lib/postgres\w*|/var/lib/mysql)(?:/|$)")
PRIVATE_HOSTS = {str(h).strip() for h in (CFG.get("prod_hosts") or []) if str(h).strip()}
DATA_DIR = re.compile(r"(?i)^(?:uploads?|attachments?|exports?|backups?|dumps?|data|storage|media|files|records|bills?|"
                      r"receipts?|invoices?|statements?|photos?|wa-media|whatsapp|inbox|mail|documents?|vault)$")
DATA_EXT = re.compile(r"(?i)\.(?:sql|dump|csv|tsv|xlsx?|ods|pdf|jpe?g|png|heic|webp|docx?|ndjson)(?:\.gz)?$")


def tilde(p):
    return "~" + p[len(HOME):] if p == HOME or p.startswith(HOME + "/") else p


def stamp(t=None):
    return time.strftime("%Y-%m-%d %H:%M:%S %Z", time.localtime(time.time() if t is None else t))


def fold_name(c):
    for rx in (UUID, STAMP, HEXID, MIXID, NUM):
        c = rx.sub("*", c)
    return COLLAPSE.sub("*", c)


def fold(p):
    """~/work/builds/build-1030-110840/node_modules -> ~/work/builds/build-*/node_modules"""
    if not p:
        return p
    if p.startswith("/"):
        p = tilde(os.path.normpath(p))
    p = VAR_FOLDERS.sub("/var/folders/*/*/", p)
    parts = p.split("/")
    vf = "/var/folders/*/*" in p
    out = [c if c in ("", "~", ".", "..") or vf and i < 5 else fold_name(c) for i, c in enumerate(parts)]
    # a collection sits a few folders deep at most; looking deeper made a very long path cost seconds
    for i in range(1, min(len(out), COLL_DEPTH + 1)):
        at = "/".join(out[:i])
        if at in COLLECTIONS and out[i]:
            # in a log folder the file names vary and its subfolders mean something; elsewhere the first name varies
            i = len(out) - 1 if at in LOG_DIRS else i
            m = FILE_EXT.search(out[i])
            out[i] = "*" + (m.group(0).lower() if m else "")
            # cache shards (sha512/ab/cd) would make one kind per shard
            out[i + 1:] = ["*" if SHARD.match(c) else c for c in out[i + 1:]]
            break
    return "/".join(out).rstrip("/") or "/"


def private_data(host, p):
    """The kind a private data path is stored as, or None when the path is technical (source, build, logs)."""
    if not p:
        return None
    if DB_SEALED.match(p):
        return fold("/".join(p.split("/")[:4])) + "/*"
    if not ((PRIVATE_AREA and PRIVATE_AREA.match(p)) or host in PRIVATE_HOSTS):
        return None
    parts = p.split("/")
    for i, c in enumerate(parts):
        if i and DATA_DIR.match(c):
            return fold("/".join(parts[:i + 1])) + "/*"
    m = DATA_EXT.search(parts[-1])
    if m:
        return fold("/".join(parts[:-1]) or "/") + "/*" + m.group(0).lower()
    return None


# ---------- finding the deletes in one command
def positionals(args):
    out, end = [], False
    for t in args:
        if not end and t == "--":
            end = True
        elif not end and t.startswith("-") and len(t) > 1:
            continue
        else:
            out.append(t)
    return out


def rm_via(cmd, args):
    if cmd == "rm" and any(t == "--recursive" or t.startswith("-") and not t.startswith("--") and "r" in t[1:].lower()
                           for t in args):
        return "rm -r"
    return cmd


FIND_OPTS = {"-H", "-L", "-P", "-E", "-X", "-d", "-s", "-x"}


def find_parts(args):
    """(roots, name patterns, action or None) of one find."""
    roots, i = [], 0
    while i < len(args) and args[i] in FIND_OPTS | {"-f"}:
        if args[i] == "-f" and i + 1 < len(args):
            roots.append(args[i + 1])
            i += 1
        i += 1
    while i < len(args) and not args[i].startswith(("-", "(", "!", ")")):
        roots.append(args[i])
        i += 1
    names, act = [], None
    expr = args[i:]
    for k, a in enumerate(expr):
        if a in ("-name", "-iname", "-path", "-ipath") and k + 1 < len(expr):
            names.append(expr[k + 1])
        elif a == "-delete":
            act = "find -delete"
        elif a in ("-exec", "-execdir", "-ok", "-okdir") and k + 1 < len(expr) and \
                os.path.basename(expr[k + 1]).casefold() in RM_LIKE:
            act = "find -exec " + os.path.basename(expr[k + 1]).casefold()
    return roots or ["."], names, act


XARGS_VAL = set("nIPLsEdJRS")


def xargs_inner(args):
    i = 0
    while i < len(args) and args[i].startswith("-"):
        t = args[i]
        if len(t) == 2 and t[1] in XARGS_VAL:
            i += 1
        i += 1
    return args[i:]


def ssh_split(args):
    i = 0
    while i < len(args) and args[i].startswith("-") and len(args[i]) > 1:
        if args[i][-1] in "BbcDEeFIiJLlmOoPpQRSWw" and len(args[i]) == 2:
            i += 1
        i += 1
    if i >= len(args):
        return None, ""
    return args[i].split("@")[-1], " ".join(args[i + 1:])


def sshpass_inner(args):
    """The command sshpass runs, after its own options (-p pass, -f file, -d fd and -P prompt take a value, joined to
    the letter or as the next word: -vp pass, -ppass)."""
    i = 0
    while i < len(args) and args[i].startswith("-") and len(args[i]) > 1:
        t = args[i]
        i += 1
        if t == "--":
            break
        for k, ch in enumerate(t[1:]):
            if ch in "fdpP":
                i += 1 if k == len(t) - 2 else 0
                break
    return args[i:]


DOCKER_OBJ = {"image", "container", "volume", "system", "builder", "network"}


def docker_deletes(args):
    """[(via, target, kind)] for docker or podman."""
    while args and args[0].startswith("-"):
        args = args[2:] if args[0] in ("--context", "-c", "-H", "--host", "--config", "-l", "--log-level") else args[1:]
    if not args:
        return []
    if args[0] in DOCKER_OBJ and len(args) > 1 and args[1] in ("prune", "rm", "remove"):
        obj, verb, rest = args[0], "prune" if args[1] == "prune" else "rm", args[2:]
    elif args[0] in ("rm", "rmi"):
        obj, verb, rest = "container" if args[0] == "rm" else "image", "rm", args[1:]
    else:
        return []
    if verb == "prune":
        return [("docker %s prune" % obj, "%s prune" % obj, "docker %s prune" % obj)]
    out = []
    for n in positionals(rest):
        out.append(("docker %s rm" % obj, n, "docker %s rm %s" % (obj, "(dynamic)" if "$" in n or "`" in n
                                                                      else fold_name(n))))
    return out


def remote_resolve(t, cwd):
    if "$" in t or "`" in t:
        return None
    if t.startswith("/") or t == "~" or t.startswith("~/"):
        return os.path.normpath(t)
    return os.path.normpath(os.path.join(cwd, t)) if cwd else None


SAFE_WORD = re.compile(r"[\w@%+=:,./~*?-]+")


def rejoin(argv):
    """One segment rebuilt from its words: shlex quoting, but ~ and globs stay as they were typed."""
    return " ".join(w if SAFE_WORD.fullmatch(w) else shlex.quote(w) for w in argv)


def deletes(g, text, cwd, host="mac", depth=0, vars_=None, segs_too=False):
    """[(host, via, raw target, resolved path or None, kind or None)] for every delete in one command text; with
    segs_too every line also carries its own delete segment, rebuilt from its words (the ledger stores only that)."""
    out = []
    if depth > 4 or not text:
        return out
    vars_ = {} if vars_ is None else vars_
    local = host == "mac"
    toks, subs, docs = g.lex(text)
    segs = g.segments(toks)
    seg = ""

    def put(*t):
        out.append(t + (seg,) if segs_too else t)

    def res(t, here):
        if not local:
            return remote_resolve(t, here)
        try:
            return g.resolve(t, here, vars_)
        except g.Unresolved:
            return None
        except Exception:
            return None

    argvs, doc_at, k = [], [], 0
    for s in segs:
        a = g.strip_wrappers(s["argv"], vars_)
        if s["argv"] and not a and all(g.ASSIGN.match(x) for x in s["argv"]):
            for x in s["argv"]:
                n, v = x.split("=", 1)
                vars_[n] = v
        mine = []
        for op, _ in s["redir"]:
            if op == "<<":
                mine.append(k)
                k += 1
        argvs.append(a)
        doc_at.append([docs[j] for j in mine if j < len(docs)])
    for i, s in enumerate(segs):
        a = argvs[i]
        if not a:
            continue
        # the disk folds case, so RM and /BIN/RM run rm
        cmd, args = os.path.basename(a[0]).casefold(), a[1:]
        if cmd == "sshpass":
            a = sshpass_inner(args)
            if not a:
                continue
            cmd, args = os.path.basename(a[0]).casefold(), a[1:]
        seg = rejoin(a)
        prev = argvs[i - 1] if i and segs[i - 1]["pipe"] else None
        if cmd in RM_LIKE:
            via = rm_via(cmd, args)
            for t in positionals(args):
                put(*(host, via, t, res(t, cwd), None))
        elif cmd == "mv":
            pos = positionals(args)
            dest = res(pos[-1], cwd) if len(pos) > 1 else None
            if dest and local and (dest == HOME + "/.Trash" or dest.startswith(HOME + "/.Trash/")):
                for t in pos[:-1]:
                    put(*(host, "mv to Trash", t, res(t, cwd), None))
        elif cmd == "find":
            roots, names, act = find_parts(args)
            if act:
                for r in roots:
                    for n in names[:1] or [""]:
                        p = res(r, cwd)
                        put(*(host, act, r + ("/**/" + n if n else ""),
                                    p + ("/**/" + n if n else "") if p else None, None))
        elif cmd == "xargs":
            inner = xargs_inner(args)
            if inner and os.path.basename(inner[0]).casefold() in RM_LIKE:
                via = "xargs " + os.path.basename(inner[0]).casefold()
                pos = [t for t in positionals(inner[1:]) if t != "{}"]
                if pos:
                    for t in pos:
                        put(*(host, via, t, res(t, cwd), None))
                elif prev and os.path.basename(prev[0]).casefold() == "find":
                    seg = rejoin(prev) + " | " + seg
                    roots, names, _ = find_parts(prev[1:])
                    for r in roots:
                        n = names[0] if names else ""
                        p = res(r, cwd)
                        put(*(host, "find | " + via, r + ("/**/" + n if n else ""),
                                    p + ("/**/" + n if n else "") if p else None, None))
                else:
                    here = res(".", cwd)
                    put(*(host, via, "(piped list)", None,
                                (fold(here) if here else "?") + "/(piped list)"))
        elif cmd == "git":
            j, here = 0, cwd
            while j < len(args) and args[j].startswith("-"):
                if args[j] == "-C" and j + 1 < len(args):
                    here = res(args[j + 1], cwd) or here
                    j += 1
                j += 1
            rest = args[j + 1:] if j < len(args) and args[j] == "clean" else None
            if rest is not None and any(t == "--force" or t.startswith("-") and not t.startswith("--") and "f" in t
                                        for t in rest) and not any(t in ("-n", "--dry-run") or t.startswith("-")
                                                                   and not t.startswith("--") and "n" in t
                                                                   for t in rest):
                specs = [t for t in positionals(rest)] or ["."]
                for t in specs:
                    p = res(t, here)
                    put(*(host, "git clean", t, p, (fold(p) if p else fold(t)) + "/(untracked)"))
        elif cmd in ("docker", "podman"):
            for via, t, kind in docker_deletes(args):
                put(*(host, via, t, None, kind))
        elif cmd == "brew" and args[:1] == ["cleanup"] and not any(t in ("-n", "--dry-run") for t in args):
            put(*(host, "brew cleanup", "cleanup", None, "brew cleanup"))
        elif cmd == "npm" and args[:2] == ["cache", "clean"]:
            put(*(host, "npm cache clean", "cache", None, "npm cache clean"))
        elif cmd in ("ssh", "autossh"):
            h, remote = ssh_split(args)
            if h:
                if remote:
                    out += deletes(g, remote, None, h, depth + 1, {}, segs_too=segs_too)
                rp = remote.split()
                if not remote or rp and os.path.basename(rp[-1] if rp[-1] != "-s" else rp[0]).casefold() in g.SHELLS:
                    for d in doc_at[i]:
                        out += deletes(g, d, None, h, depth + 1, {}, segs_too=segs_too)
        elif cmd in g.SHELLS or cmd == "eval":
            code = " ".join(args) if cmd == "eval" else next(
                (args[n + 1] for n, t in enumerate(args[:-1]) if t.startswith("-") and not t.startswith("--")
                 and "c" in t[1:]), None)
            if code is not None:
                out += deletes(g, code, cwd, host, depth + 1, vars_, segs_too=segs_too)
            elif not positionals(args):
                for d in doc_at[i]:
                    out += deletes(g, d, cwd, host, depth + 1, vars_, segs_too=segs_too)
        if cmd in ("cd", "pushd"):
            tgt = [x for x in args if not x.startswith("-")]
            cwd = (HOME if local else "~") if not tgt else res(tgt[0], cwd)
    for sub in subs:
        out += deletes(g, sub, cwd, host, depth + 1, vars_, segs_too=segs_too)
    return out


# ---------- one ledger line per target
def record(g, host, via, raw, path, kind, cwd):
    remote = host != "mac"
    pre = "" if not remote else host + ":"
    shown = path or raw
    r = {"host": host, "via": via}
    if g.is_secret(raw) or path and g.is_secret(path):
        r.update(target="(secret)", path=None, kind=pre + fold(os.path.dirname(tilde(shown)) or ".") + "/(secret)",
                 secret=True)
        return r
    tp = tilde(path) if path and not remote else path
    data = private_data(host, tp or (tilde(raw) if not remote else raw))
    if data:
        r.update(target=pre + data, path=pre + data, kind=pre + data, wall="private data")
        return r
    if kind is None:
        if tp:
            kind = fold(tp)
        elif "$" in raw or "`" in raw:
            kind = "(dynamic) " + fold(tilde(raw))
        else:  # a relative path on a server whose folder the command never named
            kind = fold(raw) if raw.startswith(("/", "~")) else "?/" + fold(raw)
    r.update(target=raw, path=tp, kind=pre + kind if not kind.startswith(pre) else kind)
    return r


def outcome(resp):
    if not isinstance(resp, dict):
        return None
    if resp.get("interrupted") or resp.get("is_error"):
        return False
    for k in ("exit_code", "exitCode", "returnCode", "code"):
        if isinstance(resp.get(k), int) and not isinstance(resp.get(k), bool):
            return resp[k] == 0
    return None


def walled(text):
    """Money, phones, emails, record ids, bank refs. Every one of them needs a digit, an @, a currency sign or a
    record prefix, so text without any is let through without the full check."""
    if not WALL_HINT.search(text):
        return False
    return any(rx.search(text) for rx in WALL_MARKS.values())


_G = []


def core():
    """The guard's lexer, run from its source text: a bytecode cache is a file any shell could replace."""
    if not _G:
        import types
        path = os.path.join(HERE, "guard_core.py")
        with open(path, "rb") as f:
            code = compile(f.read(), path, "exec")
        g = types.ModuleType("guard_core")
        g.__file__ = path
        exec(code, g.__dict__)
        _G.append(g)
    return _G[0]


def whole_words(s, n):
    """The first n characters, cut back to a word end: a mask has to see a secret whole to know it is one."""
    if len(s) <= n:
        return s
    head = s[:n].rsplit(" ", 1)
    return head[0] + " …" if len(head) == 2 and head[0] else ""


def records(payload, now=None):
    if not isinstance(payload, dict) or payload.get("tool_name") not in ("Bash", "run_shell_command", "bash"):
        return []
    cmd = (payload.get("tool_input") or {}).get("command")
    if not isinstance(cmd, str) or not maybe_delete(cmd):
        return []
    g = core()
    raw_cwd = payload.get("cwd") or os.getcwd()
    cwd = os.path.normpath(g.expand_home(raw_cwd))
    found = deletes(g, cmd, cwd, segs_too=True)
    if not found:
        return []
    now = time.time() if now is None else now
    base = {"at": stamp(now), "ts": int(now), "sid": str(payload.get("session_id") or ""),
            "cwd": private_data("mac", tilde(cwd)) or tilde(cwd)}
    ok = outcome(payload.get("tool_response"))
    if ok is not None:
        base["ok"] = ok
    out, segs, seen = [], [], set()
    for host, via, raw, path, kind, seg in found:
        r = record(g, host, via, raw, path, kind, cwd)
        key = (r["host"], r["kind"], r["target"])
        if key in seen:
            continue
        seen.add(key)
        r2 = dict(base)
        r2.update(r)
        out.append(r2)
        segs.append(seg)
        if len(out) >= MAX_TARGETS:
            break
    hidden = any(r.get("secret") or r.get("wall") for r in out)
    m = None if hidden else WHY.search(cmd)
    why = whole_words(" ".join(m.group(1).split()), WHY_MAX) if m else ""
    if why and (g.mask(why) != why or walled(why)):
        why = ""
    # only the delete's own segment is kept, and only the slice that is stored gets masked: the rest of the line
    # (a password on another command, a long pasted blob) is never read past this point
    clean = {}
    for r, seg in zip(out, segs):
        if seg not in clean:
            s = "" if hidden else whole_words(seg, CMD_MAX)
            if s and (g.mask(s) != s or g.SECRET_HINT.search(s) or g.DB_TOOLS.search(s) or walled(s)):
                s = ""
            clean[seg] = s
        if clean[seg]:
            r["cmd"] = clean[seg]
        if why:
            r["why"] = why
    return out


def main():
    sys.stderr = open(os.devnull, "w")
    try:
        payload = json.loads(RAW.decode("utf-8", "replace") or "{}")
    except ValueError:
        return
    recs = records(payload)
    if not recs:
        return
    os.makedirs(STATE, exist_ok=True)
    with open(LEDGER, "a", encoding="utf-8") as f:
        f.write("".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n" for r in recs))


if __name__ == "__main__":
    try:
        main()
    except BaseException:
        pass
    sys.exit(0)
