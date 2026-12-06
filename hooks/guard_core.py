"""Rules for the PreToolUse(Bash) guard; guard.py is the entry point."""
import sys, os, re, json, time, fnmatch, shlex

HOME = os.path.expanduser("~")
HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(HOME, "Manas", "state")
# your own additions, one JSON file you edit by hand (see config.example.json):
#   "protected":  extra folders no rm -r / mv / overwrite may touch
#   "prod_hosts": ssh hosts (names or addresses) whose database may answer with counts, never with rows
CONFIG = os.environ.get("MANAS_CONFIG") or os.path.join(HOME, "Manas", "config.json")


def _config():
    try:
        with open(CONFIG, encoding="utf-8") as f:
            c = json.load(f)
        return c if isinstance(c, dict) else {}
    except (OSError, ValueError):
        return {}


CFG = _config()
LOG = os.environ.get("MANAS_GUARD_LOG") or os.path.join(STATE, "guard.log")
ALLOW = os.path.join(STATE, "guard-allow.json")
TMPDIR = (os.environ.get("TMPDIR") or "").rstrip("/")

PROTECTED = [HOME, HOME + "/Desktop", HOME + "/Documents", HOME + "/Manas", HOME + "/.claude", HOME + "/.codex", HOME + "/.gemini", HOME + "/.qwen", HOME + "/.augment", HOME + "/.cursor",
             HOME + "/Library", "/Users", "/home", "/System", "/Applications", "/private",
             "/var", "/etc", "/usr", "/opt", "/Volumes"] + [
    os.path.normpath(os.path.expanduser(str(p))) for p in (CFG.get("protected") or []) if str(p).strip()]
TMP_ZONES = ["/tmp", "/private/tmp", "/var/folders", "/private/var/folders"] + ([TMPDIR] if TMPDIR else [])
JOB_TMP = re.compile(r"^" + re.escape(HOME) + r"/\.claude/jobs/[^/]+/tmp(/|$)")

SECRET_HINT = re.compile(r"(?i)\.env|\.pem|\.key|\.p12|\.pfx|id_rsa|id_ed25519|id_ecdsa|id_dsa|\.ssh|\.aws|\.gnupg|"
                         r"netrc|npmrc|git-credentials|pgpass|credentials|service-account|token|"
                         r"find-generic-password|find-internet-password|dump-keychain")
TRACE = re.compile(r"(?i)\b(claude|anthropic|codex|chatgpt|openai)\b|co-authored-by|generated with|\U0001F916")

READERS = set("cat less more head tail grep egrep fgrep rg ag ack sed awk gawk cut wc strings xxd od hexdump base64 "
              "cp mv scp rsync tar zip 7z gzip bzip2 xz open source . diff nl sort uniq jq bat tac rev column paste "
              "fold pbcopy ditto dd pr iconv textutil vim vi nvim ex view ed nano pico emacs plutil sqlite3 look "
              "cmp comm join fmt expand unexpand split csplit base32 uuencode zcat gzcat bzcat xzcat zless zmore "
              "zgrep code subl mate pv install lp lpr say".split())
INTERP = set("python python3 python2 node ruby perl php deno bun osascript".split())
SHELLS = set("sh bash zsh dash ksh fish".split())
# the shell a session's Bash call and ssh to this Mac run in
LOGIN = os.path.basename(os.environ.get("SHELL") or "") or "sh"
PATTERN_FIRST = {"grep", "egrep", "fgrep", "rg", "ag", "ack", "jq", "sed", "awk", "gawk", "look"}
WRAPPERS = {"sudo", "env", "command", "builtin", "exec", "time", "nice", "nohup", "caffeinate", "timeout", "doas",
            "stdbuf", "unbuffer", "arch", "sshpass"}
# shell keywords that put a command after them; the command is what runs
KEYWORDS = {"if", "then", "else", "elif", "do", "while", "until", "!"}
# anything that turns hidden text back into a command when it is piped into a shell
DECODERS = set("base64 base32 b64decode xxd openssl gunzip gzip zcat gzcat bzcat bunzip2 bzip2 xz unxz xzcat uudecode "
               "rev tr sed awk gawk perl python python3 node ruby php iconv dd".split())
EDITORS = {"vim", "vi", "nvim", "ex", "ed", "nano", "pico", "emacs", "code", "subl", "mate", "sponge", "patch"}
VALUE_OPTS = {
    "*": {"--exclude", "--include", "--exclude-dir", "--include-dir", "--filter", "--glob", "--iglob", "--type",
          "--type-not", "--max-count", "--context", "--regexp", "--rsh", "--rsync-path", "--link-dest",
          "--compare-dest", "--copy-dest", "--chmod", "--chown", "--partial-dir", "--temp-dir", "--backup-dir",
          "--suffix", "--log-file", "--timeout", "--port", "--bwlimit", "--max-size", "--min-size",
          "--exclude-from", "--include-from", "--files-from", "--strip-components", "--arg", "--argjson",
          "--slurpfile", "--rawfile", "--from-file", "--file", "--target-directory", "--directories"},
    "grep": set("emABCdDf"), "egrep": set("emABCdDf"), "fgrep": set("emABCdDf"),
    "rg": set("egmABCMjtTfE"), "ag": set("ABCGgm"), "ack": set("ABCm"),
    "sed": set("ef"), "awk": set("Fvf"), "gawk": set("Fvf"), "head": set("nc"), "tail": set("nc"),
    "cut": set("dfcb"), "cp": set("t"), "mv": set("t"), "scp": set("ioPFclJS"),
    "rsync": set("efTM"), "tar": set("fCTXsb"), "zip": set("xib"), "open": set("abe"),
    "base64": set("iobw"), "xxd": set("lscg"), "od": set("jNtA"), "strings": set("nt"),
    "sort": set("ktoST"), "jq": set("f"), "diff": set("UCL"), "nl": set("bdfhilnsvw"), "iconv": set("ft"),
    "truncate": set("sr"), "fold": set("w"), "pr": set("hlwo"), "split": set("lbnpa"), "lp": set("dno"),
    "lpr": set("P#"), "say": set("vrof"), "install": set("mogfB"),
}
FILE_OPTS = {"grep": "f", "egrep": "f", "fgrep": "f", "rg": "f", "sed": "f", "awk": "f", "gawk": "f",
             "base64": "i", "jq": "f", "tar": "fTX"}
PATTERN_OPTS = {"grep": "ef", "egrep": "ef", "fgrep": "ef", "rg": "ef", "sed": "ef", "awk": "f", "gawk": "f",
                "jq": "f"}
SSH_VAL = set("BbcDEeFIiJLlmOoPpQRSWw")
BENIGN_SAMPLES = ["package.json", "tsconfig.json", "index.js", "app.ts", "readme.md", "notes.txt", "config.yaml",
                  "main.py", "page.tsx", "style.css", "index.html", "data.csv"]
SECRET_SAMPLES = [".env", ".env.local", ".env.production", "x.env", "x.pem", "x.key", "x.p12", "x.pfx", "id_rsa",
                  "id_ed25519", "id_ecdsa", ".netrc", ".npmrc", ".git-credentials", ".pgpass", "credentials.json",
                  "x-credentials.json", "service-account.json", "credentials"]
# what a glob in the brain's own state could reach: its token and the door's keys
STATE_SAMPLES = [STATE + "/token", STATE + "/token.bak", STATE + "/door/local.key", STATE + "/door/door.key"]
# a recursive delete anywhere in these loses the brain, its guard or its keys, whatever the working folder
SEALED = (STATE, HOME + "/Manas/vault", HOME + "/Manas/hooks")
SEALED_TOP = {HOME + "/Manas/" + x for x in ("app", "bin", "engine", "hooks", "door", "state", "vault", "docs")}


class Deny(Exception):
    def __init__(self, rule, reason):
        Exception.__init__(self, reason)
        self.rule, self.reason = rule, reason


class Unresolved(Exception):
    pass


# ---------- lexer: words, operators, $(..)/`..` bodies, heredoc bodies
OPS = ("&>>", "<<<", "<<-", "&&", "||", "|&", ";;", ">>", "<<", ">&", "<&", "&>", ">|")
REDIR = {"<", ">", ">>", ">|", "&>", "&>>", ">&", "<&", "<<<"}
WRITE_REDIR = {">", ">>", ">|", "&>", "&>>"}


def _skip_heredoc(s, i):
    n = len(s)
    j = i + 2
    if s.startswith("-", j):
        j += 1
    while j < n and s[j] in " \t":
        j += 1
    d = []
    while j < n and s[j] not in " \t\n;&|<>()":
        if s[j] not in "'\"\\":
            d.append(s[j])
        j += 1
    if not d:
        return i + 2
    delim = "".join(d)
    k = s.find("\n", j)
    while k >= 0:
        e = s.find("\n", k + 1)
        line = s[k + 1:(n if e < 0 else e)]
        if line.strip("\t") == delim:
            return (n if e < 0 else e)
        k = e
    return j


ANSI_C = {"n": "\n", "t": "\t", "r": "\r", "a": "\a", "b": "\b", "e": "\x1b", "E": "\x1b", "f": "\f", "v": "\v",
          "\\": "\\", "'": "'", '"': '"', "?": "?"}
ANSI_NUM = {"x": (16, 2), "u": (16, 4), "U": (16, 8)}


def ansi_c(s):
    """Decode $'..' (and echo -e / printf) escapes, so \\x2fUsers/... is read as the path it spells."""
    if "\\" not in s:
        return s
    out, i, n = [], 0, len(s)
    while i < n:
        c = s[i]
        if c != "\\" or i + 1 >= n:
            out.append(c)
            i += 1
            continue
        e = s[i + 1]
        if e in ANSI_C:
            out.append(ANSI_C[e])
            i += 2
        elif e in ANSI_NUM:
            base, most = ANSI_NUM[e]
            j = i + 2
            while j < n and j < i + 2 + most and s[j] in "0123456789abcdefABCDEF":
                j += 1
            if j > i + 2:
                try:
                    out.append(chr(int(s[i + 2:j], base)))
                except (ValueError, OverflowError):
                    out.append("?")
                i = j
            else:
                out.append("\\" + e)
                i += 2
        elif e in "01234567":
            j = i + 1
            while j < n and j < i + 4 and s[j] in "01234567":
                j += 1
            out.append(chr(int(s[i + 1:j], 8) & 0xFF))
            i = j
        elif e == "c" and i + 2 < n:
            out.append(chr(ord(s[i + 2]) & 31))
            i += 3
        else:
            out.append("\\" + e)
            i += 2
    return "".join(out)


def _balanced(s, i):
    depth, n, q = 0, len(s), None
    while i < n:
        c = s[i]
        if q:
            if c == "\\" and q == '"':
                i += 2
                continue
            if c == q:
                q = None
        elif c in "'\"":
            q = c
        elif c == "\\":
            i += 2
            continue
        elif c == "<" and s.startswith("<<", i) and not s.startswith("<<<", i):
            i = _skip_heredoc(s, i)
            continue
        elif c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return n


def _dollar_paren(s, i, arith):
    """(end, commands it runs) for the $( at i. $(( .. )) is arithmetic and runs only the substitutions inside it; the
    shells' own test is that the inner ( closes right before the outer ), so $( (cmd) ) and $((cmd) ) stay commands.
    Substitutions found inside arithmetic are also added to arith: bash evaluates what they print."""
    k = _balanced(s, i + 1)
    if s.startswith("$((", i) and _balanced(s, i + 2) == k - 1:
        inner = lex(s[i + 3:k - 2], arith)[1]
        if arith is not None:
            arith.extend(inner)
        return k, inner
    return k, [s[i + 2:k - 1]]


def lex(s, arith=None):
    toks, subs, docs, pend = [], [], [], []
    buf, have = [], False
    i, n = 0, len(s)

    def flush():
        nonlocal buf, have
        if have:
            toks.append(("w", "".join(buf)))
        buf, have = [], False

    while i < n:
        c = s[i]
        if c in " \t\r":
            flush()
            i += 1
            continue
        if c == "\n":
            flush()
            toks.append(("op", ";"))
            i += 1
            while pend:
                d, strip = pend.pop(0)
                body = []
                while i < n:
                    j = s.find("\n", i)
                    j = n if j < 0 else j
                    line = s[i:j]
                    i = j + 1
                    if (line.lstrip("\t") if strip else line) == d:
                        break
                    body.append(line)
                docs.append("\n".join(body))
            continue
        if c == "#" and not have:
            j = s.find("\n", i)
            i = n if j < 0 else j
            continue
        if c == "\\":
            if s.startswith("\n", i + 1):
                i += 2
                continue
            buf.append(s[i + 1:i + 2])
            have = True
            i += 2
            continue
        if c == "'":
            j = s.find("'", i + 1)
            j = n if j < 0 else j
            buf.append(s[i + 1:j])
            have = True
            i = j + 1
            continue
        if c == "$" and s.startswith("$'", i):
            j = i + 2
            while j < n and s[j] != "'":
                j += 2 if s[j] == "\\" else 1
            buf.append(ansi_c(s[i + 2:j]))
            have = True
            i = j + 1
            continue
        if c == '"':
            j = i + 1
            while j < n and s[j] != '"':
                if s[j] == "\\" and j + 1 < n:
                    nx = s[j + 1]
                    buf.append(nx if nx in '"\\$`\n' else "\\" + nx)
                    j += 2
                    continue
                if s.startswith("$(", j):
                    k, inner = _dollar_paren(s, j, arith)
                    subs.extend(inner)
                    buf.append(s[j:k])
                    j = k
                    continue
                if s[j] == "`":
                    k = s.find("`", j + 1)
                    k = n if k < 0 else k
                    subs.append(s[j + 1:k])
                    buf.append(s[j:k + 1])
                    j = k + 1
                    continue
                buf.append(s[j])
                j += 1
            have = True
            i = j + 1
            continue
        if c == "$" and s.startswith("$(", i):
            k, inner = _dollar_paren(s, i, arith)
            subs.extend(inner)
            buf.append(s[i:k])
            have = True
            i = k
            continue
        if c == "`":
            k = s.find("`", i + 1)
            k = n if k < 0 else k
            subs.append(s[i + 1:k])
            buf.append(s[i:k + 1])
            have = True
            i = k + 1
            continue
        if c in "<>" and s.startswith("(", i + 1):
            k = _balanced(s, i + 1)
            subs.append(s[i + 2:k - 1])
            buf.append(s[i:k])
            have = True
            i = k
            continue
        if c in ";&|<>()":
            if c in "<>" and have and "".join(buf).isdigit():
                buf, have = [], False
            else:
                flush()
            op = c
            for o in OPS:
                if s.startswith(o, i):
                    op = o
                    break
            i += len(op)
            if op in ("<<", "<<-"):
                while i < n and s[i] in " \t":
                    i += 1
                d = []
                while i < n and s[i] not in " \t\n;&|<>()":
                    if s[i] not in "'\"\\":
                        d.append(s[i])
                    i += 1
                pend.append(("".join(d), op == "<<-"))
                toks.append(("op", "<<"))
                continue
            toks.append(("op", op))
            continue
        buf.append(c)
        have = True
        i += 1
    flush()
    return toks, subs, docs


def segments(toks):
    """Simple commands. "in": stdin comes from a pipe; "depth": how deep in ( ) / { } groups it sits."""
    segs, expect, depth, feed = [], None, 0, False

    def new():
        return {"argv": [], "redir": [], "pipe": False, "in": feed, "depth": depth}
    cur = new()
    for kind, t in toks:
        if kind == "w":
            if expect:
                cur["redir"].append((expect, t))
                expect = None
            elif not cur["argv"] and t in ("{", "}"):
                depth = depth + 1 if t == "{" else max(0, depth - 1)
                cur["depth"] = depth
            else:
                cur["argv"].append(t)
        elif t == "<<":
            cur["redir"].append(("<<", ""))
        elif t in REDIR:
            expect = t
        else:
            piped = t in ("|", "|&")
            if cur["argv"] or cur["redir"]:
                cur["pipe"] = piped
                segs.append(cur)
            elif piped and segs:
                # "( a; b ) | sh": the group's last command is what writes into the pipe
                segs[-1]["pipe"] = True
            if t == "(":
                depth += 1
            elif t == ")":
                depth = max(0, depth - 1)
            feed = piped or (feed and t == "(")
            cur, expect = new(), None
    if cur["argv"] or cur["redir"]:
        segs.append(cur)
    return segs


def producers(segs, i):
    """Indexes of the segments whose output reaches segment i's stdin (a whole piped group counts)."""
    out, j = [], i
    while 0 < j < len(segs) and segs[j]["in"]:
        d, k = segs[j]["depth"], j - 1
        out.append(k)
        while k > 0 and segs[k]["depth"] > d and segs[k - 1]["depth"] > d:
            k -= 1
            out.append(k)
        j = k
    return out


def seg_docs(segs, docs):
    out, k = [], 0
    for s in segs:
        mine = []
        for op, _ in s["redir"]:
            if op == "<<":
                if k < len(docs):
                    mine.append(docs[k])
                k += 1
        out.append(mine)
    return out


# ---------- helpers
ASSIGN = re.compile(r"^[A-Za-z_]\w*=")


def strip_wrappers(argv, vars_):
    a = list(argv)
    while a and ASSIGN.match(a[0]):
        k, v = a[0].split("=", 1)
        vars_[k] = v
        a.pop(0)
    while a:
        if a[0] in KEYWORDS:
            a.pop(0)
            # `do n=$(..)`: a keyword starts a command, and a command may open with assignments
            while a and ASSIGN.match(a[0]):
                k, v = a[0].split("=", 1)
                vars_[k] = v
                a.pop(0)
            continue
        b = os.path.basename(a[0])
        if b not in WRAPPERS:
            break
        a.pop(0)
        if b in ("sudo", "doas"):
            while a and a[0].startswith("-"):
                f = a.pop(0)
                if f in ("-u", "-g", "-h", "-p", "-U", "-C", "-D", "-r", "-t") and a:
                    a.pop(0)
        elif b == "env":
            while a and (a[0].startswith("-") or ASSIGN.match(a[0])):
                f = a.pop(0)
                if f in ("-S", "--split-string") and a:
                    a = split_words(a.pop(0)) + a
                elif f.startswith("-S") and len(f) > 2:
                    a = split_words(f[2:]) + a
                elif f in ("-u", "-C", "-P") and a:
                    a.pop(0)
        elif b in ("stdbuf", "arch", "unbuffer"):
            while a and a[0].startswith("-"):
                f = a.pop(0)
                if f in ("-i", "-o", "-e", "-arch", "-p") and b != "unbuffer" and a:
                    a.pop(0)
        elif b == "sshpass":
            # -p pass, -f file, -d fd and -P prompt take a value, alone or joined (-ppw, -vp pw)
            while a and a[0].startswith("-") and len(a[0]) > 1:
                f = a.pop(0)
                for k, ch in enumerate(f[1:]):
                    if ch in "pfdP":
                        if k == len(f) - 2 and a:
                            a.pop(0)
                        break
        elif b == "nice":
            if a and a[0] == "-n" and len(a) > 1:
                a = a[2:]
            elif a and a[0].startswith("-"):
                a.pop(0)
        elif b == "timeout":
            while a and a[0].startswith("-"):
                a.pop(0)
            if a:
                a.pop(0)
        elif b in ("caffeinate", "time", "command", "exec"):
            while a and a[0].startswith("-"):
                a.pop(0)
    return a


_FOLD = []


def fold_case(p):
    """The Mac's disk ignores case, so ~/MANAS/state is ~/Manas/state: give a guarded root back its own spelling."""
    if not _FOLD:
        roots = set(PROTECTED) | set(SEALED) | SEALED_TOP | set(GUARDED_DIRS) | set(GUARDED_FILES) | {STATE}
        _FOLD.extend(sorted(((r.lower(), r) for r in roots), key=lambda x: -len(x[0])))
    low = p.lower()
    for lr, r in _FOLD:
        if low == lr or low.startswith(lr + "/"):
            return r + p[len(r):]
    return p


def expand_home(p):
    if p == "~" or p.startswith("~/"):
        return HOME + p[1:]
    return p.replace("${HOME}", HOME).replace("$HOME", HOME)


def strip_remote(p):
    m = re.match(r"^[A-Za-z0-9_.@-]+:(.*)$", p)
    return m.group(1) if m else p


def is_secret(p):
    if not p:
        return False
    p = expand_home(strip_remote(p.strip()))
    if p.startswith("@"):
        p = p[1:]
    parts = [x for x in p.split("/") if x and x != "."]
    if not parts:
        return False
    low = [x.lower() for x in parts]
    if ".aws" in low or ".gnupg" in low:
        return True
    if ".ssh" in low:
        k = low.index(".ssh")
        if k == len(low) - 1:
            return True
        rest = low[k + 1]
        if rest in ("config", "known_hosts", "known_hosts.old", "authorized_keys") or rest.endswith(".pub"):
            return False
        return True
    b = low[-1]
    if any(ch in b for ch in "*?["):
        if b.strip("*?.") == "":
            return False
        try:
            if any(fnmatch.fnmatchcase(s, b) for s in BENIGN_SAMPLES):
                return False
            return any(fnmatch.fnmatchcase(s, b) for s in SECRET_SAMPLES)
        except Exception:
            return True
    return name_secret(b, low)


def name_secret(b, low):
    if b == ".env" or b.endswith(".env") and len(b) > 4:
        return True
    if b.endswith((".example", ".sample", ".template")):
        return False
    if b.startswith(".env."):
        return True
    if b.endswith((".pem", ".key", ".p12", ".pfx")):
        return True
    if re.match(r"id_(rsa|ed25519|ecdsa|dsa)", b) and not b.endswith(".pub"):
        return True
    if b in (".netrc", ".npmrc", ".git-credentials", ".pgpass", "credentials"):
        return True
    if b.endswith(".json") and ("credentials" in b or b.startswith("service-account")):
        return True
    if b.startswith("token") and "manas" in low and "state" in low:
        return True
    return False


QUOTED = re.compile(r"\"([^\"\n]{1,300})\"|'([^'\n]{1,300})'")
PATHISH = re.compile(r"^[\w~${}./@+*?\[\]-]+$")
# string pieces glued by + (concatenation), , (path join) or / (pathlib) still spell one path
JOIN_GAP = re.compile(r"^\s*([+,/])\s*$")
GLOB = re.compile(r"[*?\[]")


def split_words(s):
    try:
        return shlex.split(s)
    except ValueError:
        return s.split()


def tilde(p):
    return p.replace(HOME, "~")


def braces(p, cap=32):
    """Shell brace expansion ({a,b}), enough to see every name a word can become."""
    out, todo = [], [p]
    while todo and len(out) < cap:
        w = todo.pop()
        m = re.search(r"\{([^{}]*,[^{}]*)\}", w)
        if not m:
            out.append(w)
            continue
        for alt in m.group(1).split(",")[:cap]:
            todo.append(w[:m.start()] + alt + w[m.end():])
    return out or [p]


def comp_match(pat, path):
    """Glob match one path component at a time, so * never crosses a / (** spans any number)."""
    pp = [x for x in pat.split("/") if x not in ("", ".")]
    sp = [x for x in path.split("/") if x]

    def go(i, j):
        if i == len(pp):
            return j == len(sp)
        if pp[i] == "**":
            return any(go(i + 1, k) for k in range(j, len(sp) + 1))
        return j < len(sp) and fnmatch.fnmatchcase(sp[j], pp[i]) and go(i + 1, j + 1)
    try:
        return go(0, 0)
    except RecursionError:
        return True


def glob_covers(pat, target):
    """A glob that names target or one of its folders (~/Man*, /Users/*/Manas/state)."""
    if not GLOB.search(pat):
        return False
    return any(comp_match(pat, target.rsplit("/", k)[0]) for k in range(target.count("/")))


def secret_arg(p, ctx=None):
    """is_secret, plus what the word really reaches here: braces, variables, the working folder, globs, symlinks."""
    if not p:
        return False
    ctx = ctx or {}
    if p.startswith("file://"):
        p = p[7:]
    words = braces(p)
    if any(is_secret(b) for b in words):
        return True
    if ctx.get("remote"):
        return False
    for b in words:
        try:
            r = resolve(b, ctx.get("cwd"), ctx.get("vars") or {})
        except Unresolved:
            if not b.startswith(("/", "~", "$")):
                low = [x.lower() for x in b.split("/") if x]
                if low and name_secret(low[-1], low + ["manas", "state"]):
                    return True
            continue
        if is_secret(r):
            return True
        if GLOB.search(r):
            if any(comp_match(r, s) for s in STATE_SAMPLES):
                return True
            import glob
            for k, hit in enumerate(glob.iglob(r)):
                if k >= 200:
                    break
                if is_secret(hit) or is_secret(os.path.realpath(hit)):
                    return True
            continue
        try:
            rp = os.path.realpath(r)
        except (OSError, ValueError):
            continue
        if rp != r and is_secret(rp):
            return True
    return False


def code_literals(code):
    """Quoted strings in a script, plus the paths that adjacent pieces join into."""
    lits = [(m.start(), m.end(), m.group(1) if m.group(1) is not None else m.group(2))
            for k, m in zip(range(400), QUOTED.finditer(code))]
    out = [x[2] for x in lits]
    i = 0
    while i < len(lits):
        cur, j = lits[i][2], i
        while j + 1 < len(lits):
            m = JOIN_GAP.match(code[lits[j][1]:lits[j + 1][0]])
            if not m:
                break
            sep = "" if m.group(1) == "+" else "/"
            cur = cur + sep + lits[j + 1][2] if not (sep and cur.endswith("/")) else cur + lits[j + 1][2]
            j += 1
        if j > i:
            out.append(cur)
        i = j + 1
    return out


def code_reads_secret(code, ctx=None):
    for lit in code_literals(code):
        if PATHISH.match(lit) and secret_arg(lit, ctx):
            return lit
    return None


def resolve_abs(t, cwd, vars_):
    try:
        return resolve(t, cwd, vars_ or {})
    except Unresolved:
        return None


def covers(p, target):
    """p is target or one of its folders."""
    return p == "/" or p == target or target.startswith(p.rstrip("/") + "/")


def in_state(t, ctx):
    p = resolve_abs(t, ctx.get("cwd"), ctx.get("vars"))
    return bool(p) and in_zone(p, STATE)


def plain_args(args):
    out, end = [], False
    for t in args:
        if not end and t == "--":
            end = True
        elif not end and t.startswith("-") and len(t) > 1:
            continue
        else:
            out.append(t)
    return out


STATE_NAMES = ("token", "token.bak", "local.key", "door.key", "content.key", "admin.key")


def broad_name(n):
    return not n or bool(re.fullmatch(r"[*?.\[\]]*", n))


def find_split(args):
    """(roots, -name patterns) of one find; the watcher's parser when it loads, else the roots alone."""
    fw = _fw()
    if fw is not None:
        roots, names, _ = fw.find_parts(args)
        return roots, names
    roots = []
    for a in args:
        if a.startswith(("-", "(", "!")):
            break
        roots.append(a)
    return roots or ["."], []


def find_reaches_state(args, ctx):
    roots, names = find_split(args)
    for r in roots:
        p = resolve_abs(r, ctx.get("cwd"), ctx.get("vars"))
        if not p:
            continue
        if in_zone(p, STATE):
            return True
        if covers(p, STATE) and (not names or any(broad_name(n) or any(fnmatch.fnmatchcase(b, n) for b in STATE_NAMES)
                                                  for n in names)):
            return True
    return False


def split_opts(cmd, args):
    """Return (positionals, option_values) honouring value-taking options."""
    pos, vals = [], []
    short = VALUE_OPTS.get(cmd, set())
    longs = VALUE_OPTS["*"]
    i, end = 0, False
    while i < len(args):
        t = args[i]
        if cmd == "sed" and t == "-i" and i + 1 < len(args) and (args[i + 1] == "" or args[i + 1].startswith(".")):
            i += 2
            continue
        if end or t == "-" or not t.startswith("-"):
            pos.append(t)
        elif t == "--":
            end = True
        elif t.startswith("--"):
            name = t.split("=", 1)[0]
            if "=" in t:
                vals.append((name, t.split("=", 1)[1]))
            elif name in longs and i + 1 < len(args):
                if name in ("--arg", "--argjson", "--slurpfile", "--rawfile") and i + 2 < len(args):
                    vals.append((name, args[i + 2]))
                    i += 1
                else:
                    vals.append((name, args[i + 1]))
                i += 1
        else:
            cl = t[1:]
            for k, ch in enumerate(cl):
                if ch in short:
                    v = cl[k + 1:]
                    if not v and i + 1 < len(args):
                        v = args[i + 1]
                        i += 1
                    vals.append(("-" + ch, v))
                    break
        i += 1
    return pos, vals


# ---------- rules
CODE_LETTERS = {"python": "c", "python2": "c", "python3": "c", "node": "ep", "bun": "e", "deno": "", "ruby": "e",
                "perl": "eE", "php": "r", "osascript": "e"}
CODE_LONG = {"--eval", "--print", "--command"}
COPY_ALL = {"cp", "rsync", "ditto", "scp", "tar", "zip", "7z", "install", "pax", "cpio"}
GREPS = {"grep", "egrep", "fgrep", "rg", "ag", "ack", "zgrep"}
SPOTLIGHT = {"mdfind", "mdls", "mdimport"}


def interp_codes(cmd, args):
    """(program texts given on the command line, the other words) for one interpreter call."""
    letters = CODE_LETTERS.get(cmd, "")
    codes, rest, k = [], [], 0
    if cmd == "deno" and args[:1] == ["eval"] and len(args) > 1:
        return [args[1]], args[2:]
    while k < len(args):
        a = args[k]
        if a in CODE_LONG and k + 1 < len(args):
            codes.append(args[k + 1])
            k += 2
            continue
        if a.startswith(("--eval=", "--print=")):
            codes.append(a.split("=", 1)[1])
        elif a.startswith("-") and not a.startswith("--") and len(a) > 1 and a[-1] in letters and k + 1 < len(args):
            codes.append(args[k + 1])
            k += 2
            continue
        else:
            rest.append(a)
        k += 1
    return codes, rest


def recursive_copy(cmd, args):
    if cmd in ("ditto", "tar", "7z", "pax", "cpio"):
        return True
    if any(a in ("--recursive", "--archive") for a in args):
        return True
    letters = {"cp": "Rra", "rsync": "ra", "scp": "r", "zip": "r", "install": ""}.get(cmd, "")
    return any(a.startswith("-") and not a.startswith("--") and set(a[1:]) & set(letters) for a in args)


def broad_pattern(p):
    """A pattern that matches nearly any line (so a recursive grep prints whole files)."""
    lit = re.sub(r"\[[^\]]*\]", "", re.sub(r"\\.", "", p or ""))
    return not re.search(r"[A-Za-z0-9_]{3}", lit)


def rule_secrets(cmd, args, seg, ctx):
    remote = ctx.get("remote")

    def sa(p):
        return secret_arg(p, ctx)
    for op, tgt in seg["redir"]:
        if op == "<" and sa(tgt):
            raise Deny("a-secret", "reads a secret file (%s)" % os.path.basename(tgt))
    if cmd == "security":
        if args and args[0] in ("find-generic-password", "find-internet-password") and any(
                x.startswith("-") and not x.startswith("--") and set(x[1:]) & {"w", "g"} for x in args[1:]):
            raise Deny("a-keychain", "prints a keychain secret")
        if args and args[0] == "dump-keychain" and any("d" in a for a in args[1:] if a.startswith("-")):
            raise Deny("a-keychain", "dumps keychain secrets")
        return
    if cmd == "git" and len(args) > 1:
        sub = [a for a in args if not a.startswith("-")]
        if sub and sub[0] in ("show", "cat-file") and any(":" in a and is_secret(a.split(":", 1)[1]) for a in sub[1:]):
            raise Deny("a-secret", "prints a secret file from git")
        return
    if cmd == "find":
        names = [args[k + 1] for k, a in enumerate(args[:-1]) if a in ("-name", "-iname", "-path", "-ipath")]
        ex = [args[k + 1] for k, a in enumerate(args[:-1]) if a in ("-exec", "-execdir", "-ok", "-okdir")]
        reads = any(os.path.basename(x) in READERS | INTERP | SHELLS for x in ex) or ctx.get("next_cmd") == "xargs"
        if reads and any(is_secret(x) for x in names):
            raise Deny("a-secret", "find feeds secret files to a reader")
        if reads and not remote and find_reaches_state(args, ctx):
            raise Deny("a-secret", "find feeds the brain's key folder to a reader")
        return
    if cmd == "dd":
        if any(a.startswith("if=") and sa(a[3:]) for a in args):
            raise Deny("a-secret", "reads a secret file (dd)")
        return
    if cmd in ("curl", "wget"):
        for k, a in enumerate(args):
            v = None
            if a in ("-d", "--data", "--data-binary", "--data-raw", "--data-urlencode", "-F", "--form", "-T",
                     "--upload-file", "--post-file", "--body-file", "--form-string") and k + 1 < len(args):
                v = args[k + 1]
            elif a.startswith(("--data", "--form", "--post-file=", "--body-file=", "--upload-file=")) and "=" in a:
                v = a.split("=", 1)[1]
            elif a.startswith(("-d@", "-F", "-T")) and len(a) > 2:
                v = a[2:]
            if v is None:
                continue
            for piece in re.split(r"[=;,]", v):
                piece = piece.lstrip("@<")
                if piece and sa(piece) and ("@" in v or "<" in v or a in ("-T", "--upload-file") or
                                            a.startswith(("--post-file", "--body-file", "-T"))):
                    raise Deny("a-exfil", "sends a secret file over the network")
            if v.startswith("file://") and sa(v):
                raise Deny("a-exfil", "reads a secret file through a file:// address")
        for a in args:
            if a.startswith("file://") and sa(a):
                raise Deny("a-secret", "reads a secret file through a file:// address")
        return
    if cmd in ("ssh", "autossh", "mosh"):
        return
    if cmd in SHELLS or cmd == "eval":
        if cmd in SHELLS and shell_code(args) is None:
            pos = [a for a in args if not a.startswith("-")]
            if pos and sa(pos[0]):
                raise Deny("a-secret", "runs a secret file as a script")
        return
    if cmd == "ln":
        pos = plain_args(args)
        for p in (pos[:-1] if len(pos) > 1 else pos):
            if sa(p) or (not remote and in_state(p, ctx)):
                raise Deny("a-secret", "links to a secret file (%s)" % os.path.basename(p.rstrip("/")))
        return
    if cmd == "mdutil" and not remote:
        # Spotlight switched on or rebuilt for the brain's folders would copy its notes and keys into the index
        for k, p in enumerate(args):
            if p.startswith("-") or k and args[k - 1] == "-i":
                continue
            r = resolve_abs(p, ctx.get("cwd"), ctx.get("vars"))
            if r and (in_zone(r, HOME + "/Manas") or glob_covers(r, HOME + "/Manas")):
                raise Deny("a-secret", "mdutil changes Spotlight for the brain's folders (%s)" % tilde(r))
        return
    if cmd in SPOTLIGHT and not remote:
        for p in args:
            r = resolve_abs(p.split("=", 1)[-1], ctx.get("cwd"), ctx.get("vars"))
            if r and (in_zone(r, STATE) or covers(r, STATE) and in_zone(r, HOME + "/Manas")):
                raise Deny("a-secret", "%s searches the brain's key folder" % cmd)
        return
    if cmd in INTERP:
        codes, rest = interp_codes(cmd, args)
        for code in codes + ctx.get("fed", []):
            lit = code_reads_secret(code, ctx)
            if lit:
                raise Deny("a-secret", "script reads a secret file (%s)" % os.path.basename(lit.rstrip("/")))
        pos = [a for a in rest if not a.startswith("-")]
        if any(sa(p) for p in pos):
            raise Deny("a-secret", "passes a secret file to a script")
        return
    if cmd in ("source", ".") and not remote:
        pos = [a for a in args if not a.startswith("-")]
        if pos and sa(pos[0]) and not throwaway_env(pos[0], ctx):
            raise Deny("a-secret", "%s on a secret file (%s)" % (cmd, os.path.basename(pos[0].rstrip("/"))))
        if any(sa(p) for p in pos[1:]):
            raise Deny("a-secret", "%s passes a secret file" % cmd)
        return
    if cmd == "sqlite3":
        for a in args:
            lit = code_reads_secret(a, ctx)
            if lit:
                raise Deny("a-secret", "sqlite reads a secret file (%s)" % os.path.basename(lit.rstrip("/")))
    if cmd not in READERS and cmd not in GREPS:
        return
    pos, vals = split_opts(cmd, args)
    fo = FILE_OPTS.get(cmd, "")
    for name, v in vals:
        if (name.lstrip("-") in fo or name in ("--file", "--from-file", "--slurpfile", "--rawfile", "--files-from")) \
                and sa(v):
            if cmd == "tar" and name == "-f":
                continue
            raise Deny("a-secret", "reads a secret file (%s)" % os.path.basename(v))
    pattern = None
    if cmd in PATTERN_FIRST or cmd in GREPS:
        po = PATTERN_OPTS.get(cmd, "")
        given = [v for n, v in vals if n.lstrip("-") in po or n in ("--regexp",)]
        if given:
            pattern = given[0]
        elif pos:
            pattern, pos = pos[0], pos[1:]
    if cmd == "zip":
        cut = [k for k, a in enumerate(args) if a in ("-x", "-i", "--exclude", "--include")]
        if cut:
            pos, _ = split_opts(cmd, args[:cut[0]])
    if cmd in ("cp", "mv", "ditto", "scp", "rsync", "install") and len(pos) > 1 and not any(n == "-t" for n, _ in vals):
        pos = pos[:-1]
    for p in pos:
        if sa(p):
            raise Deny("a-secret", "%s on a secret file (%s)" % (cmd, os.path.basename(p.rstrip("/")) or p))
    if remote:
        return
    copies = cmd in COPY_ALL and recursive_copy(cmd, args)
    recursive = cmd in GREPS and (cmd in ("rg", "ag", "ack") or short_has(args, "r") or short_has(args, "R") or
                                  any(a in ("--recursive", "--dereference-recursive") for a in args) or
                                  any(n in ("-d", "--directories") and v == "recurse" for n, v in vals))
    greps = recursive and not (short_has(args, "l") or short_has(args, "L") or short_has(args, "c") or
                               short_has(args, "q") or any(a in ("--files-with-matches", "--count", "--quiet",
                                                                 "--files", "--files-without-match") for a in args))
    if greps and not (broad_pattern(pattern) or short_has(args, "v") or "--invert-match" in args or
                      (cmd == "rg" and "--files" in args)):
        greps = False
    # with no folder named, a recursive search reads the working folder, unless a pipe or file feeds it
    piped = seg["in"] or any(op in ("<", "<<", "<<<") for op, _ in seg["redir"])
    for p in pos or (["."] if recursive and not piped else []):
        r = resolve_abs(p, ctx.get("cwd"), ctx.get("vars"))
        if not r:
            continue
        if in_zone(r, STATE) and os.path.isdir(r):
            raise Deny("a-secret", "%s reads the brain's key folder (%s)" % (cmd, tilde(r)))
        if recursive and (covers(r, STATE) or glob_covers(r, STATE)):
            # any pattern will do: -l, -c and -q answer yes or no one guess at a time until the key is spelled out
            raise Deny("a-secret", "%s searches a folder that holds the brain's keys (%s)" % (cmd, tilde(r)))
        if (copies or greps) and covers(r, STATE):
            raise Deny("a-secret", "%s %s a folder that holds the brain's keys (%s)" % (
                cmd, "copies" if copies else "prints every line of", tilde(r)))


def throwaway_env(p, ctx):
    """Session-made env file in job tmp / TMPDIR / /private/tmp, judged by its real path."""
    b = os.path.basename(p.rstrip("/")).lower()
    if not (b == ".env" or b.endswith(".env") or b.startswith(".env.")):
        return False
    try:
        rp = os.path.realpath(resolve(p, ctx.get("cwd"), ctx.get("vars") or {}))
    except (Unresolved, OSError, ValueError):
        return False
    zones = ["/private/tmp"] + ([os.path.realpath(TMPDIR)] if TMPDIR else [])
    return any(in_zone(rp, z) for z in zones) or bool(JOB_TMP.match(rp + "/"))


def rule_known_hosts(cmd, args, seg):
    def kh(p):
        return os.path.basename(expand_home(p)).startswith("known_hosts") and ".ssh" in expand_home(p)
    for op, tgt in seg["redir"]:
        if op in WRITE_REDIR and kh(tgt):
            raise Deny("a-known-hosts", "edits ~/.ssh/known_hosts")
    if cmd == "ssh-keygen" and "-R" in args:
        raise Deny("a-known-hosts", "edits ~/.ssh/known_hosts (ssh-keygen -R)")
    pos = [a for a in args if not a.startswith("-")]
    if cmd in ("rm", "mv", "tee", "truncate", "ln") and any(kh(p) for p in pos):
        raise Deny("a-known-hosts", "edits ~/.ssh/known_hosts")
    if cmd in ("cp", "ditto") and pos and kh(pos[-1]):
        raise Deny("a-known-hosts", "overwrites ~/.ssh/known_hosts")
    if cmd in ("sed", "perl") and any(a.startswith("-i") or (a.startswith("-") and "i" in a[1:3]) for a in args) \
            and any(kh(p) for p in pos):
        raise Deny("a-known-hosts", "edits ~/.ssh/known_hosts")


def _real(p):
    try:
        return os.path.realpath(p)
    except (OSError, ValueError):
        return p


# What no session may write through Bash: the guard, the brain's keys and cards, and every file that loads into a
# later session or runs on its own (settings, shell start files, the Stop hook's script, the launch agents).
GUARDED_DIRS = tuple(HOME + x for x in ("/Manas/hooks", "/Manas/state/door", "/Manas/state/pycache", "/.claude/agents",
                                       "/.claude/skills", "/.claude/hooks", "/.claude/shell-snapshots"))
GUARDED_FILES = tuple(HOME + x for x in ("/Manas/state/guard-allow.json", "/Manas/state/guard.log",
                                        "/Manas/state/actions.json", "/Manas/state/.metadata_never_index",
                                        "/Manas/state/login-spent.json",
                                        "/.claude.json", "/.codex/hooks.json", "/.codex/config.toml", "/.gemini/settings.json", "/.qwen/settings.json", "/.augment/settings.json", "/.cursor/hooks.json",
                                        "/.zshrc", "/.zshenv",
                                        "/.zprofile", "/.zlogin", "/.bash_profile", "/.bashrc", "/.profile"))
GUARDED_GLOBS = (STATE + "/token*", STATE + "/forget-*.json*", "*/.claude/settings*.json",
                 HOME + "/Library/LaunchAgents/com.manas.*",
                 STATE + "/ask*")  # the Ask Desk's log: no session writes what the Desk did with its question
GUARDED =GUARDED_DIRS + GUARDED_FILES
GUARDED_SAMPLES = list(GUARDED_FILES) + [d + "/x" for d in GUARDED_DIRS] + [
    STATE + "/token", STATE + "/ask.log", STATE + "/forget-rules.json", STATE + "/forget-proposals.json", HOME + "/.claude/settings.json",
    HOME + "/.claude/settings.local.json", HOME + "/Library/LaunchAgents/com.manas.app.plist",
    HOME + "/Library/LaunchAgents/com.manas.door.plist"]
WRITERS = {"rm", "tee", "truncate", "chmod", "chflags", "chown", "touch", "unlink", "xattr", "shred", "srm", "rmdir",
           "trash", "mkdir", "mkfile", "setfile", "SetFile"} | EDITORS
COPIERS = {"cp", "mv", "ln", "install", "ditto", "rsync", "scp", "gcp", "link"}


def guarded(p):
    if GLOB.search(p):
        return any(comp_match(p, s) for s in GUARDED_SAMPLES)
    return (p in GUARDED_FILES or any(in_zone(p, d) for d in GUARDED_DIRS) or
            any(fnmatch.fnmatchcase(p, g) for g in GUARDED_GLOBS))


def covers_guarded(p):
    return any(covers(p, x) for x in GUARDED_DIRS + GUARDED_FILES) or any(covers(p, x) for x in GUARDED_SAMPLES)


def tamper_path(t, cwd, vars_):
    p = resolve_abs(t, cwd, vars_)
    if p is None:
        q = expand_home(t)
        if not q.startswith("/"):
            if not cwd:
                return None
            q = os.path.join(cwd, q)
        p = os.path.normpath(q)
    return fold_case(p)


def tamper_hit(t, cwd, vars_):
    if not t:
        return False
    p = tamper_path(t, cwd, vars_)
    if not p:
        return False
    if guarded(p):
        return True
    if GLOB.search(p):
        return False
    rp = _real(p)
    return rp != p and guarded(rp)


def rule_tamper(cmd, args, seg, cwd, vars_=None):
    def hit(p):
        return tamper_hit(p, cwd, vars_)
    for op, tgt in seg["redir"]:
        if op in WRITE_REDIR and hit(tgt):
            raise Deny("t-tamper", "writes to a sealed file (%s)" % tilde(tamper_path(tgt, cwd, vars_) or tgt))
    pos = [a for a in args if not a.startswith("-")]
    if cmd in WRITERS and any(hit(p) for p in pos):
        raise Deny("t-tamper", "%s on a sealed file (guard, keys, settings or start-up files)" % cmd)
    if cmd == "plutil" and any(a in ("-replace", "-insert", "-remove", "-convert", "-create") for a in args) and \
            any(hit(p) for p in pos):
        raise Deny("t-tamper", "plutil edits a sealed file")
    if cmd in ("sed", "perl", "ruby") and any(a == "--in-place" or a.startswith("--in-place=") or
                                              a.startswith("-") and not a.startswith("--") and "i" in a[1:]
                                              for a in args) and any(hit(p) for p in pos):
        raise Deny("t-tamper", "edits a sealed file in place")
    if cmd == "dd" and any(a.startswith("of=") and hit(a[3:]) for a in args):
        raise Deny("t-tamper", "dd writes a sealed file")
    if cmd in ("curl", "wget"):
        for k, a in enumerate(args):
            v = args[k + 1] if a in ("-o", "--output", "-O", "--output-document") and k + 1 < len(args) else (
                a.split("=", 1)[1] if a.startswith(("--output=", "--output-document=")) else None)
            if v and hit(v):
                raise Deny("t-tamper", "downloads over a sealed file")
    if cmd == "git":
        sub, rest = git_split(args)
        if sub in ("clone", "worktree", "init"):
            rp = plain_args(rest)
            if rp and hit(rp[-1]):
                raise Deny("t-tamper", "git %s into a sealed folder" % sub)
    if cmd in COPIERS:
        cpos, vals = split_opts(cmd, args)
        tdir = [v for n, v in vals if n in ("-t", "--target-directory")]
        dest = tdir[0] if tdir else (cpos[-1] if len(cpos) > 1 else None)
        srcs = cpos if tdir else cpos[:-1]
        if cmd == "ln" and len(cpos) == 1:
            dest = os.path.basename(cpos[0].rstrip("/"))
        if dest and not re.match(r"^[A-Za-z0-9_.@-]+:", dest):
            if hit(dest) or any(hit(os.path.join(dest, os.path.basename(s.rstrip("/")))) for s in srcs):
                raise Deny("t-tamper", "%s over a sealed file (%s)" % (cmd, tilde(tamper_path(dest, cwd, vars_) or dest)))
            d = tamper_path(dest, cwd, vars_)
            if d and (cmd == "ditto" or cmd in ("rsync", "cp") and any(s.endswith(("/", "/.")) for s in srcs)) and \
                    covers_guarded(d):
                raise Deny("t-tamper", "%s pours a folder's contents over sealed files (%s)" % (cmd, tilde(d)))
        if cmd == "mv" and any(hit(s) for s in srcs):
            raise Deny("t-tamper", "moves a sealed file")
    if cmd == "tar" and args and ("x" in (args[0] if not args[0].startswith("-") else "") or short_has(args, "x") or
                                  "--extract" in args or "--get" in args):
        _, vals = split_opts("tar", args)
        d = tamper_path(([v for n, v in vals if n == "-C"] or [cwd or ""])[-1], cwd, vars_)
        if d and covers_guarded(d):
            raise Deny("t-tamper", "tar unpacks over sealed files (%s)" % tilde(d))
    if cmd == "unzip" and not any(a in ("-l", "-t", "-v", "-p", "-Z", "-z") for a in args):
        dd = [args[k + 1] for k, a in enumerate(args[:-1]) if a == "-d"]
        d = tamper_path(dd[-1] if dd else (cwd or ""), cwd, vars_)
        if d and covers_guarded(d):
            raise Deny("t-tamper", "unzip unpacks over sealed files (%s)" % tilde(d))


def git_split(args):
    i = 0
    while i < len(args):
        t = args[i]
        if t in ("-C", "-c", "--git-dir", "--work-tree", "--namespace") and i + 1 < len(args):
            i += 2
            continue
        if t.startswith("-"):
            i += 1
            continue
        return t, args[i + 1:]
    return None, []


def short_has(args, ch):
    return any(a.startswith("-") and not a.startswith("--") and ch in a[1:] for a in args)


def rule_git(cmd, args):
    if cmd != "git":
        return
    sub, rest = git_split(args)
    if sub is None:
        return
    if sub == "push":
        if any(a in ("--force", "--force-with-lease", "--force-if-includes") or a.startswith("--force-with-lease=")
               for a in rest) or short_has(rest, "f") or any(a.startswith("+") for a in rest):
            raise Deny("b-git", "force push rewrites shared history")
    elif sub == "reset" and "--hard" in rest:
        raise Deny("b-git", "git reset --hard discards work")
    elif sub == "clean" and ("--force" in rest or short_has(rest, "f")):
        raise Deny("b-git", "git clean -f deletes untracked files")
    elif sub == "branch" and (short_has(rest, "D") or ("--delete" in rest and "--force" in rest) or
                              (short_has(rest, "d") and short_has(rest, "f"))):
        raise Deny("b-git", "git branch -D drops unmerged work")
    elif sub == "checkout" and ("." in rest or ":/" in rest) and ("--" in rest or rest == ["."]):
        raise Deny("b-git", "git checkout -- . discards every change")
    elif sub == "restore" and any(a in (".", ":/", "*") for a in rest):
        raise Deny("b-git", "git restore . discards every change")
    elif sub in ("filter-branch", "filter-repo"):
        raise Deny("b-git", "history rewrite (%s)" % sub)
    elif sub == "update-ref" and ("-d" in rest or "--delete" in rest):
        raise Deny("b-git", "git update-ref -d deletes a ref")
    elif sub == "reflog" and rest[:1] in (["expire"], ["delete"]):
        raise Deny("b-git", "git reflog expire destroys recovery points")
    elif sub == "stash" and rest[:1] == ["clear"]:
        raise Deny("b-git", "git stash clear drops every stash")


def commit_files(args, cwd, names):
    out = []
    for k, a in enumerate(args):
        v = None
        if a in names and k + 1 < len(args):
            v = args[k + 1]
        else:
            for nm in names:
                if nm.startswith("--") and a.startswith(nm + "="):
                    v = a.split("=", 1)[1]
        if v and v != "-":
            p = expand_home(v)
            if not p.startswith("/") and cwd:
                p = os.path.join(cwd, p)
            try:
                with open(p, "rb") as f:
                    out.append(f.read(65536).decode("utf-8", "replace"))
            except OSError:
                pass
    return out


def rule_trace(cmd, args, seg, ctx, cwd):
    """Opt-in (config.json "no_trace": true): commit and PR text that names the tool is refused."""
    if not CFG.get("no_trace"):
        return
    text = None
    if cmd == "git":
        sub, rest = git_split(args)
        if sub in ("commit", "merge", "tag", "notes"):
            text = [" ".join(rest)] + commit_files(rest, cwd, ("-F", "--file"))
    elif cmd == "gh" and len(args) >= 2 and args[0] == "pr" and args[1] in ("create", "edit", "merge", "comment"):
        text = [" ".join(args[2:])] + commit_files(args[2:], cwd, ("-F", "--body-file"))
    if text is None:
        return
    if any(op == "<<" for op, _ in seg["redir"]):
        text += ctx["docs"]
    m = TRACE.search("\n".join(text))
    if m:
        raise Deny("c-trace", "commit/PR text names the tool (%s)" % m.group(0))


def stdin_program(cmd, args):
    """True when the interpreter takes its program from stdin (no -c/-e code, no script file)."""
    k = 0
    while k < len(args):
        a = args[k]
        if a == "-" or a == "-s":
            return True
        if a.startswith("--"):
            k += 1
            continue
        if a.startswith("-"):
            if cmd in SHELLS and "c" in a[1:] or cmd not in SHELLS and a[1:2] in ("c", "e", "p", "E"):
                return False
            if a == "-m":
                return False
            if a in ("-W", "-X", "-r"):
                k += 1
            k += 1
            continue
        return False
    return True


def rule_fetch_pipe(segs, cmds, argvs):
    for i, s in enumerate(segs):
        if cmds[i] in ("curl", "wget"):
            j = i
            while j < len(segs) - 1 and segs[j]["pipe"]:
                j += 1
                if (cmds[j] in SHELLS or cmds[j] in INTERP) and stdin_program(cmds[j], argvs[j][1:]):
                    raise Deny("d-pipe-sh", "pipes a download straight into %s" % cmds[j])


PROC_SUB = re.compile(r"(?:^|[\s;&|(])(?:sh|bash|zsh|dash|ksh|python3?|perl|ruby|node|source|\.)\s+(?:-\w+\s+)*"
                      r"(?:<\(|[\"']?\$\()\s*(?:curl|wget)\b")


def rule_skills(cmd, args):
    a = list(args)
    if cmd in ("pnpm", "yarn") and a[:1] == ["dlx"]:
        a = a[1:]
    elif cmd == "npm" and a[:1] in (["exec"], ["x"]):
        a = a[1:]
    elif cmd not in ("npx", "bunx", "pnpx"):
        return
    pos = []
    k = 0
    while k < len(a):
        if a[k] in ("-p", "--package") and k + 1 < len(a):
            pos.append(a[k + 1])
            k += 2
            continue
        if not a[k].startswith("-"):
            pos.append(a[k])
        k += 1
    if pos and (pos[0] in ("skills", "add-skill") or pos[0].startswith(("skills@", "add-skill@"))):
        raise Deny("d-skills", "outside skills installer is banned (use the sealed ~/.local/bin/skills)")


def resolve(t, cwd, vars_, depth=0):
    t = expand_home(t)
    if t.startswith("~"):
        raise Unresolved(t)
    if "$(" in t or "`" in t:
        raise Unresolved(t)

    def rep(m):
        name = m.group(1) or m.group(2)
        if name == "HOME":
            return HOME
        if name == "PWD" and cwd:
            return cwd
        if name in ("TMPDIR", "TMP", "TEMP") and name not in vars_:
            return TMPDIR or "/tmp"
        if name in vars_ and depth < 3:
            v = vars_[name]
            if v.startswith("__TMP__"):
                return "/tmp/x"
            return resolve(v, cwd, vars_, depth + 1)
        if name == "CLAUDE_JOB_DIR":
            return os.environ.get(name) or HOME + "/.claude/jobs/_job"
        if name in os.environ and os.environ[name].startswith("/"):
            return os.environ[name]
        raise Unresolved(t)
    t = re.sub(r"\$\{(\w+)[^}]*\}|\$(\w+)", rep, t)
    if not t.startswith("/"):
        if not cwd:
            raise Unresolved(t)
        t = os.path.join(cwd, t)
    return fold_case(os.path.normpath(t))


def in_zone(p, zone):
    return p == zone or p.startswith(zone.rstrip("/") + "/")


def protected_hit(p):
    """The protected root that p is, or holds."""
    if p == "/":
        return "/"
    for d in PROTECTED:
        if p == d or d.startswith(p.rstrip("/") + "/"):
            return d
    return None


def sealed_hit(p):
    if "/__pycache__" in p or in_zone(p, STATE + "/pycache"):
        return None
    for s in SEALED:
        if in_zone(p, s):
            return s
    return p if p in SEALED_TOP else None


def rm_check(p, cwd, what, full=True):
    parts = p.split("/")
    gi = next((k for k, x in enumerate(parts) if GLOB.search(x)), None)
    if gi is not None:
        p = "/".join(parts[:gi]) or "/"
    for q in (p, _real(p)):
        d = protected_hit(q)
        if d:
            raise Deny("e-rm", "%s would hit a protected folder (%s)" % (what, "/" if q == "/" else tilde(d)))
        s = sealed_hit(q)
        if s:
            raise Deny("e-rm", "%s reaches the brain's own files (%s)" % (what, tilde(s)))
    if full:
        ok = any(in_zone(p, z) for z in TMP_ZONES) or bool(JOB_TMP.match(p + "/"))
        if not ok and cwd and cwd != "/":
            ok = in_zone(p, cwd)
        if not ok:
            raise Deny("e-rm", "%s outside the working folder and tmp (%s)" % (what, tilde(p)))


def rule_rm(cmd, args, cwd, vars_):
    if cmd != "rm":
        return
    flags, targets, end = set(), [], False
    for t in args:
        if not end and t == "--":
            end = True
        elif not end and t == "--recursive":
            flags.add("r")
        elif not end and t.startswith("--"):
            continue
        elif not end and t.startswith("-") and len(t) > 1:
            flags.update(t[1:].lower())
        else:
            targets.append(t)
    if "r" not in flags:
        return
    for t in targets:
        try:
            p = resolve(t, cwd, vars_)
        except Unresolved:
            raise Deny("e-rm", "rm -r on a path that cannot be resolved (%s); use a literal path" % t[:40])
        rm_check(p, cwd, "rm -r")


def rule_side_doors(cmd, args, seg, cwd, vars_):
    """Deletes that do not say rm: moving, emptying or syncing a folder away."""
    def ab(t):
        p = resolve_abs(t, cwd, vars_)
        if p is None and "manas" in t.lower():
            raise Deny("e-rm", "%s on a brain path that cannot be resolved (%s)" % (cmd, t[:40]))
        return p
    if cmd == "mv":
        pos, vals = split_opts("mv", args)
        srcs = pos if any(n == "-t" for n, _ in vals) else pos[:-1]
        for t in srcs:
            p = ab(t)
            if p:
                rm_check(p, cwd, "mv", full=False)
    elif cmd == "rsync" and any(a.startswith("--del") or a == "--remove-source-files" for a in args):
        pos, _ = split_opts("rsync", args)
        if len(pos) > 1 and not re.match(r"^[A-Za-z0-9_.@-]+:", pos[-1]):
            p = ab(pos[-1])
            if p:
                rm_check(p, cwd, "rsync --delete")
        if "--remove-source-files" in args:
            for t in pos[:-1]:
                p = None if re.match(r"^[A-Za-z0-9_.@-]+:", t) else ab(t)
                if p:
                    rm_check(p, cwd, "rsync --remove-source-files", full=False)
    elif cmd in ("truncate", "shred", "srm"):
        pos, _ = split_opts(cmd, args)
        for t in pos:
            p = ab(t)
            if p:
                rm_check(p, cwd, cmd, full=False)
    elif cmd == "dd":
        for a in args:
            if a.startswith("of="):
                p = ab(a[3:])
                if p and sealed_hit(p):
                    raise Deny("e-rm", "dd overwrites the brain's own files (%s)" % tilde(p))
    for op, tgt in seg["redir"]:
        if op in (">", ">|", "&>"):
            p = resolve_abs(tgt, cwd, vars_)
            if p and (sealed_hit(p) or sealed_hit(_real(p))):
                raise Deny("e-rm", "empties a file in the brain's own folders (%s)" % tilde(p))


_FW, _ME = [], []


def load_source(name, path):
    """Run a module from its source text. A bytecode cache is a file any shell can replace; the sources are sealed."""
    import types
    with open(path, "rb") as f:
        code = compile(f.read(), path, "exec")
    m = types.ModuleType(name)
    m.__file__ = path
    exec(code, m.__dict__)
    return m


def _fw():
    """forget_watch's delete parser, loaded once per process; without it the find/xargs/trash rules stand down."""
    if not _FW:
        try:
            _FW.append(load_source("manas_forget_watch", os.path.join(HERE, "forget_watch.py")))
        except Exception as e:
            log("%s\tERROR-FW\t%s: %s" % (stamp(), type(e).__name__, e))
            _FW.append(None)
    return _FW[0]


def _me():
    if not _ME:
        import types
        _ME.append(types.SimpleNamespace(**globals()))
    return _ME[0]


_NAMED = []
# what a find in "find -exec" may hand on without changing anything
FIND_SAFE = READERS - {"cp", "mv", "rsync", "ditto", "dd", "install", "open", "source", "."} | GREPS | {
    "echo", "printf", "ls", "stat", "file", "du", "basename", "dirname", "test", "[", "md5", "shasum", "realpath",
    "readlink", "mdls"}
DESTRUCT = {"rm", "mv", "trash", "unlink", "rmdir", "shred", "srm", "truncate", "chflags", "chmod", "chown", "rsync",
            "ditto", "cp", "ln", "dd", "tee"}


def named_hits(base, raw, names):
    """The protected folder or brain file that a find name filter under base would pick out."""
    if not base or not names:
        return None
    if not _NAMED:
        _NAMED.extend(PROTECTED + list(SEALED) + sorted(SEALED_TOP) + GUARDED_SAMPLES + STATE_SAMPLES +
                      [STATE + "/" + b for b in BRAIN_NAMES] +
                      [HOME + "/Manas/hooks/" + b for b in ("guard.py", "guard_core.py", "forget_watch.py")])
    root = base.rstrip("/")
    for t in _NAMED:
        if not covers(base, t):
            continue
        b = os.path.basename(t).lower()
        typed = (raw.rstrip("/") or "/") + t[len(root):] if raw else t
        for n in names:
            if fnmatch.fnmatchcase(b, n.lower()) or fnmatch.fnmatchcase(t, n) or fnmatch.fnmatchcase(typed, n):
                return t
    return None


def find_named(args, cwd, vars_, what, full):
    """A find that hands what it finds to something that changes it: judge its roots and name filters."""
    roots, names = find_split(args)
    narrow = names and not any(broad_name(n) for n in names)
    for r in roots[:8]:
        p = resolve_abs(r, cwd, vars_)
        if p is None:
            raise Deny("e-rm", "%s on a path that cannot be resolved (%s); use a literal path" % (what, r[:40]))
        if narrow:
            hit = sealed_hit(p) or named_hits(p, expand_home(r), names)
            if hit:
                raise Deny("e-rm", "%s picks out a protected folder or the brain's own files (%s)" % (what, tilde(hit)))
        else:
            rm_check(p, cwd, what, full=full)


DEL_HINT = re.compile(r"\b(?:find|xargs|trash|mv)\b")
BRAIN_NAMES = STATE_NAMES + ("actions.json", "forget-rules.json", "forget-proposals.json", "guard_core.py", "guard.py",
                             "guard-allow.json", "guard.log", "forget.jsonl")


def rule_delete(text, cwd, vars_, depth=0):
    """find -delete / -exec rm, xargs rm, trash: the watcher's parser finds them, the rm -r test judges them."""
    if not DEL_HINT.search(text):
        return
    fw = _fw()
    if fw is None:
        # the text names a delete and the parser that judges it did not load: refuse rather than wave it through
        raise Deny("a-error", "the delete checker could not load; nothing that deletes runs until it does")
    for host, via, raw, path, kind in fw.deletes(_me(), text, cwd, "mac", depth, dict(vars_)):
        if host != "mac" or raw == "(piped list)" or not via.startswith(("trash", "mv to Trash", "find", "xargs")):
            continue
        if path is None:
            raise Deny("e-rm", "%s on a path that cannot be resolved (%s); use a literal path" % (via, raw[:40]))
        base, _, name = path.partition("/**/")
        if tamper_hit(base, cwd, {}):
            raise Deny("t-tamper", "%s on a sealed file (guard, keys, settings or start-up files)" % via)
        if via.startswith(("trash", "mv to Trash")):
            rm_check(base, cwd, via, full=False)
        elif name and not broad_name(name):
            # a name filter only reaches matching files; it still may not pick out a protected folder or brain file
            hit = sealed_hit(base) or named_hits(base, expand_home(raw.partition("/**/")[0]), [name])
            if hit:
                raise Deny("e-rm", "%s reaches a protected folder or the brain's own files (%s)" % (via, tilde(hit)))
        else:
            rm_check(base, cwd, via)


# ---------- code handed to an interpreter
DEL_API = re.compile(r"rmtree|\bos\.(?:remove|unlink|rmdir|removedirs)\b|\.unlink\(|\.rmdir\(|\bfs\.(?:rm|rmdir|unlink)|"
                     r"rmSync|rmdirSync|unlinkSync|FileUtils\.rm|\brm_rf\b|\brm_r\b|\bunlink\b|remove_tree|send2trash|"
                     r"trashItem|move_to_trash|removeItem")
OSA_DEL = re.compile(r"(?i)\bdelete\b|\bmove\b.*\btrash\b|empty\s+trash")
EXEC_API = re.compile(r"\bos\.(?:system|popen|exec\w*|spawn\w*)|subprocess|\bpty\.spawn|commands\.getoutput|"
                      r"child_process|execSync|spawnSync|execFile|\bexec\s*\(|\bspawn\s*\(|\bsystem\s*\(|\bsystem\s+['\"]|"
                      r"%x[\{(]|Open3|IO\.popen|do shell script|Process\.spawn|Deno\.(?:run|Command)|Bun\.spawn|"
                      r"shell_exec|passthru|proc_open|\bqx[\{(/]|`")
WRITE_API = re.compile(r"open\([^)]*['\"][wax]b?\+?['\"]|mode\s*=\s*['\"][wax]|write_text|write_bytes|\.write\(|"
                       r"writeFile|appendFile|createWriteStream|json\.dump\(|plistlib\.dump\(|shutil\.(?:copy\w*|move)|"
                       r"os\.(?:replace|rename|remove|unlink|truncate|chmod|symlink|link)\b|\.truncate\(|File\.write|"
                       r"IO\.write|copyfile|copyFile|\.rename\(|\.symlink_to\(|unlink|rmSync|file_put_contents|"
                       r"fopen\([^)]*['\"][wax]|\bopen\s*\(?\s*(?:my\s+)?\$?\w+\s*,\s*['\"]?\s*[>+]|sysopen|set eof|"
                       r"\bwrite\b.*\bto\b|symlinkSync|linkSync")
FORGET_CODE = re.compile(r"manas_forget|forget-rules\.json|forget-proposals|MANAS_DESK_GRANT")
FORGET_ACT = re.compile(r"confirm|reject|forget.rule|cmd_|save_json|\bRULES\b")
LIST_LIT = re.compile(r"\[([^\[\]]{0,800})\]")


def rule_code(cmd, code, cwd, remote, depth, sess):
    """A script given on the command line or through stdin: what it deletes, runs or overwrites."""
    lits = code_literals(code)
    paths = [x for x in lits if PATHISH.match(x)]
    if not remote and (DEL_API.search(code) or cmd == "osascript" and OSA_DEL.search(code)):
        for x in paths:
            if x.startswith(("/", "~", "$")) or x in (".", ".."):
                p = resolve_abs(x, cwd, {})
                if p:
                    rm_check(p, cwd, "%s delete" % cmd, full=False)
    if WRITE_API.search(code) and any(tamper_hit(x, cwd, {}) for x in paths if x.startswith(("/", "~", "$", "."))
                                      or "/" in x):
        raise Deny("t-tamper", "%s script writes a sealed file" % cmd)
    if sess and FORGET_CODE.search(code) and FORGET_ACT.search(code):
        raise Deny("h-forget", "forget rules change only at your own terminal")
    if EXEC_API.search(code):
        runs = list(lits)
        for m in LIST_LIT.finditer(code):
            words = [m2.group(1) if m2.group(1) is not None else m2.group(2) for m2 in QUOTED.finditer(m.group(1))]
            if len(words) > 1:
                runs.append(" ".join(shlex.quote(w) for w in words))
        for r in runs[:30]:
            if r.strip():
                # os.system and friends hand the text to /bin/sh
                analyse(r, cwd, remote, depth + 1, {}, sess, "sh")


# ---------- the forget lock: rules change only by you at your own terminal
FORGET_LOCKED = {"confirm", "reject", "forget-rule"}


def rule_forget_lock(argv):
    for k, w in enumerate(argv):
        b = os.path.basename(w).lower()
        if b == "manas":
            rest = [x for x in argv[k + 1:] if not x.startswith("-")]
            if rest[:1] == ["forget"] and len(rest) > 1 and rest[1] in FORGET_LOCKED:
                raise Deny("h-forget", "forget %s runs only at your own terminal" % rest[1])
            if rest[:1] == ["learn"] and any(x.split("=", 1)[0] in ("--confirm", "--reject") for x in argv[k + 1:]):
                raise Deny("h-forget", "learn --confirm/--reject runs only at your own terminal")
        if b.startswith("manas_forget") and any(x in FORGET_LOCKED for x in argv[k + 1:]):
            raise Deny("h-forget", "forget rules change only at your own terminal")


# ---------- what else a command runs: shell bodies, piped-in text, ssh, xargs, find -exec
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "0.0.0.0", "0", "127.1", "ip6-localhost"}
_HOSTS, _ADDRS = [], []


def run_quiet(argv):
    """Output of a system tool named by full path, or "" when it cannot answer in time."""
    import subprocess
    try:
        return subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              timeout=2, env={"PATH": "/usr/bin:/bin:/usr/sbin:/sbin"}).stdout.decode("utf-8", "replace")
    except Exception:
        return ""


def addr_key(h):
    """One spelling for an address literal, or None for a name: ssh also reads 2130706433, 0x7f.1 and
    ::ffff:127.0.0.1 as 127.0.0.1."""
    import socket
    h = h.split("%", 1)[0]
    try:
        return socket.inet_ntoa(socket.inet_aton(h))
    except (OSError, ValueError):
        pass
    try:
        b = socket.inet_pton(socket.AF_INET6, h)
    except (OSError, ValueError):
        return None
    if b[:12] == bytes(10) + b"\xff\xff":
        return socket.inet_ntoa(b[12:])
    return socket.inet_ntop(socket.AF_INET6, b)


def local_addrs():
    """This Mac's own addresses: a LAN address reaches the same machine as 127.0.0.1 does."""
    if not _ADDRS:
        found = set()
        for m in re.finditer(r"^\s*inet6?\s+(\S+)", run_quiet(["/sbin/ifconfig"]), re.M):
            k = addr_key(m.group(1))
            if k:
                found.add(k)
        try:
            import socket
            # no packet leaves: connecting a UDP socket only picks the address the route would use
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("192.0.2.1", 9))
            found.add(s.getsockname()[0])
            s.close()
        except OSError:
            pass
        _ADDRS.append(found)
    return _ADDRS[0]


def local_addr(h):
    k = addr_key(h)
    return bool(k) and (k.startswith("127.") or k in ("0.0.0.0", "::", "::1") or k in local_addrs())


def local_names():
    if not _HOSTS:
        names = set(LOCAL_HOSTS)
        try:
            import socket
            h = socket.gethostname().lower().rstrip(".")
            names |= {h, h.split(".")[0], h.split(".")[0] + ".local"}
        except Exception:
            pass
        # the Bonjour name answers as <name>.local on the LAN even when the host name says something else
        bonjour = run_quiet(["/usr/sbin/scutil", "--get", "LocalHostName"]).strip().lower()
        if bonjour:
            names |= {bonjour, bonjour + ".local"}
        try:
            with open("/etc/hosts") as f:
                for line in f:
                    w = line.split("#", 1)[0].split()
                    if len(w) > 1 and local_addr(w[0]):
                        names |= {x.lower().rstrip(".") for x in w[1:]}
        except OSError:
            pass
        aliases = {}
        try:
            with open(HOME + "/.ssh/config") as f:
                hosts = []
                for line in f:
                    kv = line.strip().split(None, 1)
                    if len(kv) < 2:
                        continue
                    if kv[0].lower() == "host":
                        hosts = kv[1].lower().split()
                    elif kv[0].lower() == "hostname":
                        for h in hosts:
                            aliases.setdefault(h, kv[1].strip().lower())
        except OSError:
            pass
        _HOSTS.append((names, aliases))
    return _HOSTS[0]


def is_local_host(h):
    if not h:
        return False
    h = h.lower()
    if h.startswith("ssh://"):
        h = h[6:].split("/", 1)[0].split("@")[-1]
        h = h[1:].split("]", 1)[0] if h.startswith("[") else h.rsplit(":", 1)[0] if h.count(":") == 1 else h
    h = h.split("@")[-1].strip("[]").rstrip(".")
    names, aliases = local_names()
    if h in names or h.startswith("127.") or h.startswith("localhost.") or local_addr(h):
        return True
    a = aliases.get(h)
    return bool(a) and (a in names or a.startswith("127.") or a.startswith("localhost") or local_addr(a))


COPY_HOST = re.compile(r"^((?:[^@:/\s]+@)?(?:\[[^\]]*\]|[A-Za-z0-9_.-]+)):(?!:)(.*)$", re.S)


def local_copy_path(w):
    """An scp/rsync host:path on this Mac, as the local path it reaches (a relative one starts at home)."""
    if w.startswith("-"):
        return w
    if w.lower().startswith("scp://"):
        host, _, p = w[6:].partition("/")
        if not is_local_host("ssh://" + host):
            return w
    else:
        m = COPY_HOST.match(w)
        if not m or not is_local_host(m.group(1)):
            return w
        p = m.group(2)
    return p if p.startswith(("/", "~")) else HOME + "/" + p if p else HOME


def ssh_target(args):
    i = 0
    while i < len(args):
        t = args[i]
        if t.startswith("-") and len(t) > 1:
            if t[-1] in SSH_VAL and len(t) == 2:
                i += 1
            i += 1
            continue
        break
    if i >= len(args):
        return None, ""
    return args[i], " ".join(args[i + 1:])


def shell_code(args):
    """The -c text of a shell call, or None."""
    k = 0
    while k < len(args):
        a = args[k]
        if a in ("-o", "+o", "-O", "+O", "--rcfile", "--init-file"):
            k += 2
            continue
        if a == "--command" or a.startswith("--command="):
            return a.split("=", 1)[1] if "=" in a else (args[k + 1] if k + 1 < len(args) else None)
        if a.startswith(("-", "+")) and len(a) > 1:
            if not a.startswith("--") and "c" in a[1:]:
                return args[k + 1] if k + 1 < len(args) else None
            k += 1
            continue
        return None
    return None


VAR = re.compile(r"\$\{(\w+)\}|\$(\w+)")


def subst_vars(text, vars_):
    """Put known values in for $NAME: what the shell will really run."""
    def rep(m):
        n = m.group(1) or m.group(2)
        v = vars_.get(n)
        if v is not None and not v.startswith("__TMP__"):
            return v
        if n == "HOME":
            return HOME
        return m.group(0)
    return VAR.sub(rep, text) if "$" in text else text


def names_home(words, cwd, vars_):
    """A word that names the home folder, the brain, or a protected root."""
    for w in words:
        if "manas" in w.lower():
            return w
        p = resolve_abs(w, cwd, vars_) if w.startswith(("~", "/", "$")) else None
        if p and (protected_hit(p) or sealed_hit(p)):
            return w
    return None


PRINTERS = {"echo", "printf", "print"}
# whatever prints these writes a program on the fly; nothing in it can be read ahead of time
GEN_OK = {("brew", "shellenv"), ("ssh-agent", None), ("pyenv", "init"), ("rbenv", "init"), ("nodenv", "init"),
          ("fnm", "env"), ("direnv", "hook"), ("starship", "init"), ("zoxide", "init")}


def printed(a):
    c = os.path.basename(a[0])
    words = a[1:]
    if c == "echo":
        while words and re.fullmatch(r"-[neE]+", words[0]):
            words = words[1:]
    return ansi_c(" ".join(words))


def producer_text(a, seg, docs, cwd, vars_):
    """What a producer writes into a shell's stdin, when it can be read; raises when it cannot be trusted."""
    if not a:
        return list(docs)
    c = os.path.basename(a[0])
    if c in PRINTERS:
        return [subst_vars(printed(a), vars_)]
    if c in DECODERS:
        raise Deny("a-hidden", "pipes decoded or generated text into a shell (%s)" % c)
    w = names_home(a[1:] + [t for op, t in seg["redir"] if op == "<"], cwd, vars_)
    if w:
        raise Deny("a-hidden", "pipes text from the home or brain folders into a shell (%s)" % tilde(w)[:40])
    return list(docs)


def fed_text(i, segs, argvs, docs_at, cwd, vars_):
    """Everything a stdin-reading program in segment i is given to run."""
    s = segs[i]
    out = list(docs_at[i]) + [t for op, t in s["redir"] if op == "<<<"]
    for op, t in s["redir"]:
        if op == "<":
            w = names_home([t], cwd, vars_)
            if w:
                raise Deny("a-hidden", "feeds a file from the home or brain folders into a shell (%s)" % tilde(w)[:40])
    for k in producers(segs, i):
        out += producer_text(argvs[k], segs[k], docs_at[k], cwd, vars_)
    return out


def proc_sub_text(word, cwd, vars_):
    """`bash <(...)`: the inner commands write the program."""
    toks, subs, docs = lex(word[2:-1])
    ss = segments(toks)
    da = seg_docs(ss, docs)
    out = []
    for k, sg in enumerate(ss):
        out += producer_text(strip_wrappers(sg["argv"], {}), sg, da[k], cwd, vars_)
    return out


def find_execs(args):
    out, k = [], 0
    while k < len(args):
        if args[k] in ("-exec", "-execdir", "-ok", "-okdir"):
            j = k + 1
            while j < len(args) and args[j] not in (";", "+", "\\;"):
                j += 1
            if j > k + 1:
                out.append(args[k + 1:j])
            k = j
        k += 1
    return out


def xargs_split(args):
    fw = _fw()
    if fw is not None:
        return fw.xargs_inner(args)
    i = 0
    while i < len(args) and args[i].startswith("-"):
        i += 2 if len(args[i]) == 2 and args[i][1] in "nIPLsEdJRS" else 1
    return args[i:]


def producer_words(segs, argvs, idx):
    """Words of the non-find producers (find is judged by its roots and names)."""
    words = []
    for k in idx:
        a = argvs[k]
        if a and os.path.basename(a[0]) != "find":
            words += [x for x in a[1:] if not x.startswith("-")]
            words += [t for op, t in segs[k]["redir"] if op == "<"]
    return words


def gen_ok(sub):
    a = strip_wrappers(split_words(sub), {})
    if not a:
        return False
    c, rest = os.path.basename(a[0]), [x for x in a[1:] if not x.startswith("-")]
    return (c, None) in GEN_OK or (c, rest[0] if rest else None) in GEN_OK


def dynamic_body(code, subs):
    """True when text handed to eval / sh -c is (partly) the output of a $(...) the outer shell runs first."""
    return any(("$(" + sb + ")") in code or ("`" + sb + "`") in code for sb in subs if not gen_ok(sb))


def inner_cmds(i, segs, argvs, cmds, docs_at, subs, cwd, remote, vars_):
    """(text, cwd, remote) for every command this segment hands to something else to run."""
    a, cmd, s = argvs[i], cmds[i], segs[i]
    args = a[1:]
    out = []
    if not a:
        return out
    if cmd in SHELLS:
        code = shell_code(args)
        if code is not None:
            if dynamic_body(code, subs):
                raise Deny("a-dynamic", "%s -c runs text made by another command; the guard cannot read it" % cmd)
            return [(subst_vars(code, vars_), cwd, remote)]
        pos = [x for x in args if not x.startswith(("-", "+"))]
        if not pos or pos[0] in ("/dev/stdin", "/dev/fd/0", "-") or args[:1] == ["-s"]:
            out += [(t, cwd, remote) for t in fed_text(i, segs, argvs, docs_at, cwd, vars_)]
        if pos and pos[0].startswith(("<(", "=(")):
            out += [(t, cwd, remote) for t in proc_sub_text(pos[0], cwd, vars_)]
        return out
    if cmd in ("source", ".") and args and args[0].startswith(("<(", "=(", "/dev/stdin", "/dev/fd/")):
        if args[0].startswith(("<(", "=(")):
            return [(t, cwd, remote) for t in proc_sub_text(args[0], cwd, vars_)]
        return [(t, cwd, remote) for t in fed_text(i, segs, argvs, docs_at, cwd, vars_)]
    if cmd == "eval":
        code = " ".join(args)
        m = re.fullmatch(r"\s*\$\((.*)\)\s*", code, re.S)
        if m and m.group(1) in subs and gen_ok(m.group(1)):
            return out
        if dynamic_body(code, subs):
            raise Deny("a-dynamic", "eval runs text made by another command; the guard cannot read it")
        code = subst_vars(code, vars_)
        if VAR.search(code.replace("$HOME", "")) and re.match(r"^\s*\$", code):
            raise Deny("a-dynamic", "eval of a variable the guard cannot see")
        return [(code, cwd, remote)]
    if cmd == "su":
        for k, x in enumerate(args):
            if x in ("-c", "--command") and k + 1 < len(args):
                return [(args[k + 1], cwd, remote)]
        return out
    if cmd in ("ssh", "autossh"):
        host, rcmd = ssh_target(args)
        if not host:
            return out
        here = is_local_host(host) and not remote
        where = (HOME, False) if here else (None, True)
        if rcmd:
            out.append((rcmd, where[0], where[1]))
        rw = rcmd.split()
        if not rcmd or rw and os.path.basename(rw[-1] if rw[-1] != "-s" else rw[0]) in SHELLS:
            out += [(t, where[0], where[1]) for t in fed_text(i, segs, argvs, docs_at, cwd, vars_)]
        return out
    if cmd == "script":
        k = 0
        while k < len(args) and args[k].startswith("-"):
            k += 2 if args[k] in ("-t", "-T") else 1
        if len(args) > k + 1:
            return [(" ".join(shlex.quote(x) for x in args[k + 1:]), cwd, remote)]
        return out
    if cmd == "watch":
        k = 0
        while k < len(args) and args[k].startswith("-"):
            k += 2 if args[k] in ("-n", "--interval", "-d") and k + 1 < len(args) and not args[k + 1].startswith("-") \
                else 1
        if k < len(args):
            return [(" ".join(args[k:]) if len(args) - k == 1 else " ".join(shlex.quote(x) for x in args[k:]), cwd,
                     remote)]
        return out
    if cmd == "xargs":
        inner = xargs_split(args)
        if inner:
            out.append((" ".join(shlex.quote(x) for x in inner), cwd, remote))
        ib = os.path.basename(inner[0]) if inner else "echo"
        idx = producers(segs, i)
        words = producer_words(segs, argvs, idx) + [t for op, t in s["redir"] if op == "<"]
        ctx = {"cwd": cwd, "vars": vars_, "remote": remote}
        if not remote and (ib in ("rm", "mv", "trash", "unlink", "rmdir", "shred", "srm", "truncate") or ib in SHELLS):
            for w in words:
                p = resolve_abs(w, cwd, vars_)
                if p and (protected_hit(p) or sealed_hit(p)):
                    raise Deny("e-rm", "xargs %s on a list naming a protected folder (%s)" % (ib, tilde(p)))
        if not remote and (ib in DESTRUCT or ib in SHELLS) and any(tamper_hit(w, cwd, vars_) for w in words):
            raise Deny("t-tamper", "xargs %s on a list naming a sealed file" % ib)
        if not remote and (ib in DESTRUCT or ib in SHELLS or ib in INTERP):
            for k in idx:
                if argvs[k] and os.path.basename(argvs[k][0]) == "find":
                    find_named(argvs[k][1:], cwd, vars_, "find | xargs %s" % ib, ib == "rm")
        if ib in READERS | INTERP | SHELLS | GREPS:
            for w in words:
                if secret_arg(w, ctx) or not remote and in_state(w, ctx):
                    raise Deny("a-secret", "xargs %s on a list naming the brain's keys" % ib)
            for k in idx:
                if argvs[k] and os.path.basename(argvs[k][0]) == "find" and not remote and \
                        find_reaches_state(argvs[k][1:], ctx):
                    raise Deny("a-secret", "find feeds the brain's key folder to xargs %s" % ib)
        return out
    if cmd == "find":
        roots, names = find_split(args)
        broad = not names or any(broad_name(n) for n in names)
        for ex in find_execs(args)[:4]:
            c = os.path.basename(ex[0])
            if not remote and c not in FIND_SAFE:
                find_named(args, cwd, vars_, "find -exec %s" % c, c in ("rm", "unlink", "rmdir", "shred", "srm"))
            for r in roots[:4]:
                put = r if broad else r.rstrip("/") + "/_"
                out.append((" ".join(shlex.quote(x.replace("{}", put)) for x in ex), cwd, remote))
        return out
    return out


def cmd_word(a, cwd, vars_):
    """Turn a command word made of variables into the command it names; deny when it stays unknown."""
    w = a[0]
    if "$(" in w or "`" in w or "<(" in w:
        raise Deny("a-dynamic", "command name comes from another command's output; the guard cannot read it")
    if "$" not in w:
        return a

    def rep(m):
        n = m.group(1) or m.group(2)
        v = vars_.get(n)
        if v is not None and not v.startswith("__TMP__"):
            return v
        if n == "HOME":
            return HOME
        if n in ("TMPDIR", "PWD") or os.environ.get(n, "").startswith("/"):
            return {"TMPDIR": TMPDIR or "/tmp", "PWD": cwd or ""}.get(n) or os.environ.get(n, "")
        raise Deny("a-dynamic", "command name comes from a variable the guard cannot see ($%s)" % n)
    w2 = re.sub(r"\$\{(\w+)[^}]*\}|\$(\w+)", rep, w)
    if "$" in w2:
        raise Deny("a-dynamic", "command name the guard cannot read (%s)" % w[:40])
    return split_words(w2) + a[1:]


# ---------- server-side DB idiom: VAR=$(grep KEY secret | cut ..); psql "$VAR" ..
DB_CLIENTS = {"psql", "pg_dump", "pg_dumpall", "pg_restore", "pg_isready", "mysql", "mysqldump", "mariadb",
              "redis-cli", "mongosh", "mongo", "mongodump", "clickhouse-client"}
EXTRACT = {"grep", "egrep", "cut", "sed", "tr", "head", "tail"}
LEAKY = re.compile(r"(?:^|[\s;&|(])(?:set\s+-[a-zA-Z]*x|set\s+-o\s+xtrace|(?:ba|z|da|k)?sh\s+-[a-zA-Z]*x|env|printenv|"
                   r"declare\s+-p|typeset\s+-p|export\s+-p|compgen|set(?=\s*(?:$|[;&|)])))(?=$|[\s;&|)])")


def strip_subs(tok):
    out, i, n = [], 0, len(tok)
    while i < n:
        if tok.startswith("$(", i):
            i = _balanced(tok, i + 1)
        elif tok[i] == "`":
            j = tok.find("`", i + 1)
            i = n if j < 0 else j + 1
        else:
            out.append(tok[i])
            i += 1
    return "".join(out)


def extract_reads_secret(sub):
    toks, subs, docs = lex(sub)
    if subs or docs:
        return False
    reads = False
    for sg in segments(toks):
        a = strip_wrappers(sg["argv"], {})
        if not a or os.path.basename(a[0]) not in EXTRACT:
            return False
        if any(op in WRITE_REDIR or op in (">&", "<<", "<<<") for op, _ in sg["redir"]):
            return False
        if os.path.basename(a[0]) == "sed" and any(x.startswith("-i") or x == "--in-place" for x in a[1:]):
            return False
        if any(op == "<" and is_secret(t) for op, t in sg["redir"]) or any(
                is_secret(x) for x in a[1:] if not x.startswith("-")):
            reads = True
    return reads


def walk_segments(text, depth=0):
    toks, subs, docs = lex(text)
    for sg in segments(toks):
        yield sg, docs
    if depth < 4:
        for sub in subs:
            for item in walk_segments(sub, depth + 1):
                yield item


def vet_db_vars(text):
    """Secret subs that are allowed because their variable only feeds a DB client. Raises Deny on a leak."""
    toks, subs, docs = lex(text)
    found = {}
    for sg in segments(toks):
        a = sg["argv"]
        if a and all(ASSIGN.match(x) for x in a):
            for x in a:
                k, v = x.split("=", 1)
                if v.startswith("$(") and _balanced(v, 1) == len(v) and extract_reads_secret(v[2:-1]):
                    found[k] = v[2:-1]
    if not found or LEAKY.search(text):
        return set()
    for k in found:
        ref = re.compile(r"\$(?:\{%s\}|%s\b)" % (k, k))
        ok_forms = {"$" + k, "${%s}" % k, "--dbname=$" + k, "--dbname=${%s}" % k}
        for sg, sdocs in walk_segments(text):
            a = strip_wrappers(sg["argv"], {})
            cmd = os.path.basename(a[0]) if a else ""
            for t in sg["argv"]:
                t = strip_subs(t)
                if ref.search(t) and not (cmd in DB_CLIENTS and t in ok_forms):
                    raise Deny("a-secret", "secret from %s leaves the DB client ($%s)" % ("server env", k))
            if any(ref.search(strip_subs(t)) for _, t in sg["redir"]):
                raise Deny("a-secret", "secret variable $%s is redirected" % k)
            if any(ref.search(d) for d in sdocs):
                raise Deny("a-secret", "secret variable $%s is expanded in a heredoc" % k)
    return set(found.values())


# ---------- production data stays in production: counts and technical tables may come out, never rows.
# On only when config.json names "prod_hosts".
_PH = [str(h).strip() for h in (CFG.get("prod_hosts") or []) if str(h).strip()]
PROD_HOSTS = re.compile(r"(?<![\w.@-])(?:%s)(?![\w-])" % "|".join(re.escape(h) for h in _PH)) if _PH else None
DB_TOOLS = re.compile(r"\b(?:psql|pg_dump|pg_dumpall|prisma\s+studio)\b|DATABASE_URL")
TECH_TABLES = re.compile(r"^(?:ticket|_prisma_migrations|setting|pg_\w+|information_schema\.\w+|pg_catalog\.\w+)$")
SQL_SELECT = re.compile(r"\bselect\b(.*?)\bfrom\b\s+(.*?)(?=\bwhere\b|\bgroup\b|\border\b|\blimit\b|\bhaving\b|"
                        r"\bunion\b|\boffset\b|;|\)|'|$)", re.I | re.S)
SQL_TABLE = re.compile(r'(?:^|\bjoin\b|,)\s*"?([\w.]+)"?', re.I)
SQL_COPY = re.compile(r'(?:\\copy|\bcopy|\btable)\s+"?([\w.]+)"?', re.I)
AGG_ITEM = re.compile(r'(?:count\s*\((?:\*|distinct\s+)?[^()]*\)|(?:min|max)\s*\(\s*"?\w*At"?\s*\)|"?(?:status|state|kind|type|'
                      r'role)"?|\d+|now\(\))(?:\s*::\s*\w+)?(?:\s+as\s+"?\w+"?)?', re.I)


def _top_split(s):
    out, depth, cur = [], 0, ""
    for ch in s:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == "," and depth == 0:
            out.append(cur)
            cur = ""
        else:
            cur += ch
    return out + [cur]


def _tech(t):
    t = t.lower()
    return bool(TECH_TABLES.match(t if t.startswith(("information_schema.", "pg_catalog.")) else t.split(".")[-1]))


def rule_prod_data(text):
    if not (PROD_HOSTS and PROD_HOSTS.search(text) and DB_TOOLS.search(text)):
        return
    if re.search(r"\b(?:pg_dump|pg_dumpall)\b", text):
        raise Deny("p-data", "a dump of the production database is all of its data; it never leaves the server")
    if re.search(r"\bprisma\s+studio\b", text):
        raise Deny("p-data", "Prisma Studio shows production rows; only counts and technical tables may come out")
    sql = text.replace('\\"', '"').replace('\\"', '"')
    for m in SQL_COPY.finditer(sql):
        if not _tech(m.group(1)) and m.group(1).lower() not in ("to", "from", "stdout", "stdin", "select"):
            raise Deny("p-data", "copies the %s table out of production; only counts and technical tables may come out" % m.group(1))
    for m in SQL_SELECT.finditer(sql):
        proj, frm = m.group(1).strip(), m.group(2)
        tables = [t for t in SQL_TABLE.findall(frm) if t.lower() not in ("as", "on", "lateral")]
        if not tables or all(_tech(t) for t in tables):
            continue
        items = [x.strip() for x in _top_split(proj) if x.strip()]
        if items and all(AGG_ITEM.fullmatch(x) for x in items):
            continue
        raise Deny("p-data", "reads %s rows out of production; production data stays there. Ask for counts "
                   "(count(*), status) instead" % ", ".join(tables[:3]))

# ---------- driver
MAX_DEPTH = 4


def analyse(cmd_text, cwd, remote=False, depth=0, vars_=None, sess=False, shell=None):
    """sess: the text comes from a session's Bash call (decide), not from a Desk card the app runs.
    shell: the shell that reads cmd_text; bash and sh treat $(( )) differently from zsh."""
    shell = shell or LOGIN
    if depth > MAX_DEPTH:
        raise Deny("a-depth", "commands nested too deep for the guard to read; run them one at a time")
    vars_ = {} if vars_ is None else vars_
    arith = []
    toks, subs, docs = lex(cmd_text, arith)
    if arith and not remote and shell != "zsh":
        # proven: bash evaluates the printed text as arithmetic, and a printed a[$(cmd)] runs cmd
        raise Deny("a-dynamic", "%s evaluates what a command prints inside $(( )), and a printed a[$(..)] runs it; "
                                 "the guard cannot read that" % shell)
    segs = segments(toks)
    docs_at = seg_docs(segs, docs)
    hint = bool(SECRET_HINT.search(cmd_text))
    vetted = vet_db_vars(cmd_text) if remote and hint else set()
    ctx = {"docs": docs}
    cmds, argvs = [], []
    for s in segs:
        before = dict(vars_)
        a = strip_wrappers(s["argv"], vars_)
        lead = list(s["argv"])
        while lead and lead[0] in KEYWORDS:
            lead.pop(0)
        if lead and not a and all(ASSIGN.match(x) for x in lead):
            for x in lead:
                k, v = x.split("=", 1)
                vars_[k] = "__TMP__" if "mktemp" in v else v
        if a and a[0] in ("export", "local", "declare", "readonly", "typeset"):
            for x in a[1:]:
                if ASSIGN.match(x):
                    k, v = x.split("=", 1)
                    vars_[k] = "__TMP__" if "mktemp" in v else v
        if a and ("$" in a[0] or "`" in a[0]):
            # the shell expands the name before a prefix assignment takes effect, so read it with the older values
            a = strip_wrappers(cmd_word(a, cwd, before), vars_)
        if a and os.path.basename(a[0]) in ("scp", "rsync") and not remote:
            # a copy to or from this Mac by its own name or address lands on the same disk as a local one
            a = a[:1] + [local_copy_path(x) for x in a[1:]]
        argvs.append(a)
        # RM finds /bin/rm on this disk just as rm does
        cmds.append(os.path.basename(a[0]).lower() if a else "")
    inner = []
    for i, s in enumerate(segs):
        a, cmd = argvs[i], cmds[i]
        args = a[1:]
        ctx["next_cmd"] = cmds[i + 1] if s["pipe"] and i + 1 < len(cmds) else None
        ctx["cwd"], ctx["vars"], ctx["remote"] = cwd, vars_, remote
        ctx["fed"] = []
        if cmd in INTERP and (s["in"] or docs_at[i] or any(op in ("<<<", "<") for op, _ in s["redir"])) and \
                stdin_program(cmd, args):
            ctx["fed"] = fed_text(i, segs, argvs, docs_at, cwd, vars_)
        rule_secrets(cmd, args, s, ctx)
        if "known_hosts" in cmd_text or cmd == "ssh-keygen":
            rule_known_hosts(cmd, args, s)
        rule_tamper(cmd, args, s, cwd, vars_)
        if not remote:
            rule_git(cmd, args)
            rule_trace(cmd, args, s, ctx, cwd)
            rule_skills(cmd, args)
            rule_rm(cmd, args, cwd, vars_)
            rule_side_doors(cmd, args, s, cwd, vars_)
            if sess:
                rule_forget_lock(a)
        if cmd in INTERP:
            for code in interp_codes(cmd, args)[0] + ctx["fed"]:
                rule_code(cmd, code, cwd, remote, depth, sess)
        ish = cmd if cmd in SHELLS else "sh" if cmd == "watch" else LOGIN if cmd in ("ssh", "autossh", "su") else shell
        inner += [t + (ish,) for t in inner_cmds(i, segs, argvs, cmds, docs_at, subs, cwd, remote, vars_)]
        if cmd in ("cd", "pushd"):
            tgt = [x for x in args if not x.startswith("-") or x == "-"]
            if not tgt:
                cwd = HOME
            elif tgt[0] == "-":
                cwd = None
            else:
                try:
                    cwd = resolve(tgt[0], cwd, vars_)
                except Unresolved:
                    cwd = None
            if cwd and not remote and in_zone(cwd, STATE):
                raise Deny("a-secret", "steps into the brain's key folder; name state files by their full path")
    rule_fetch_pipe(segs, cmds, argvs)
    if PROC_SUB.search(cmd_text):
        raise Deny("d-pipe-sh", "runs a download straight through a shell")
    if not remote:
        rule_delete(cmd_text, cwd, vars_, depth)
    for sub in subs:
        if sub in vetted:
            continue
        analyse(sub, cwd, remote, depth + 1, vars_, sess, shell)
    for text, icwd, irem, ish in inner:
        analyse(text, icwd, irem, depth + 1, dict(vars_) if not irem else {}, sess, ish)


MASKS = [
    (re.compile(r"(?i)(authorization:\s*(?:bearer|basic|token)?\s*)\S+"), r"\1***"),
    (re.compile(r"(?i)((?:token|secret|password|passwd|pass|apikey|api_key|key|auth|pat)[\"']?\s*[=:]\s*[\"']?)[^\s\"'&]+"),
     r"\1***"),
    (re.compile(r"(://[^/\s:@]+:)[^@\s/]+@"), r"\1***@"),
    (re.compile(r"\b(?:sk|pk|ghp|gho|github_pat|xox[abp]|AKIA)[-_A-Za-z0-9]{8,}"), "***"),
    (re.compile(r"(?<![\w/.-])[A-Za-z0-9+=_-]{32,}"), "***"),
    # one pass over each long run; three look-aheads per start position made this quadratic on long words
    (re.compile(r"[A-Za-z0-9+/=]{40,}"),
     lambda m: "***" if re.search(r"[0-9]", m.group(0)) and re.search(r"[A-Z]", m.group(0)) and
     re.search(r"[a-z]", m.group(0)) else m.group(0)),
    (re.compile(r"(?<![\w-])(-p)(?!(?:ath|erm|rint|rune)|(?:e|ie|i|ne|le|lne)(?=[\s'\"]|$)|\d)([^\s'\"]+)"), r"\1***"),
    (re.compile(r"(?<![\w-])(-u\s*|--user[=\s]+)([^\s:'\"]+):[^\s'\"]+"), r"\1\2:***"),
    (re.compile(r"(?i)(sshpass\s+-p\s*)\S+"), r"\1***"),
    (re.compile(r"(?i)(password\s+is\s*:?\s*)\S+"), r"\1***"),
]


def mask(s):
    for rx, rep in MASKS:
        s = rx.sub(rep, s)
    return s


def stamp():
    """Local wall-clock time for the log."""
    return time.strftime("%Y-%m-%d %H:%M:%S %Z")


def log(line):
    try:
        os.makedirs(STATE, exist_ok=True)
        with open(LOG, "a") as f:
            f.write(line.replace("\n", " ")[:600] + "\n")
    except OSError:
        pass


def allowed(cmd):
    try:
        with open(ALLOW) as f:
            data = json.load(f)
    except (OSError, ValueError):
        return False
    prefixes = data.get("prefixes", []) if isinstance(data, dict) else data
    c = cmd.strip()
    for p in prefixes:
        if isinstance(p, str) and p and c.startswith(p):
            rest = c[len(p):]
            if not re.search(r"[;&|`$<>()\n]", rest):
                return True
    return False


# a command the guard could not read is let through only when it touches nothing the guard protects
RISKY = re.compile(r"(?i)\b(?:rm|rmdir|unlink|find|dd|mv|cp|ln|tee|truncate|shred|srm|chflags|chmod|chown|git|trash|"
                   r"rsync|ditto|xargs|eval|osascript|sqlite3|mdfind|ssh|install)\b|>|~|\$HOME|manas|\.claude|\.zsh|"
                   r"\.bash|\.profile|launchagents|/users|/system|/applications|/private|/var|/etc|/usr|/opt|/volumes|"
                   r"\.local/bin")


def risky(cmd):
    return bool(SECRET_HINT.search(cmd) or RISKY.search(cmd))


# the shell tool by name in each agent that speaks this hook format: Claude Code and Codex call it Bash,
# Gemini CLI and Qwen Code call it run_shell_command, Augment calls it bash
SHELL_TOOLS = ("Bash", "run_shell_command", "bash")


def decide(payload):
    if payload.get("tool_name") not in SHELL_TOOLS:
        return None
    cmd = (payload.get("tool_input") or {}).get("command") or ""
    if not cmd.strip():
        return None
    cwd = payload.get("cwd") or os.getcwd()
    if allowed(cmd):
        return None
    try:
        rule_prod_data(cmd)
        analyse(cmd, os.path.normpath(expand_home(cwd)), sess=True, shell=LOGIN)
    except Deny as d:
        return d
    except Exception as e:
        if risky(cmd):
            log("%s\tERROR-CLOSED\t%s: %s\t%s" % (stamp(), type(e).__name__, e, mask(cmd[:120])))
            return Deny("a-error", "guard could not read this command and it touches protected paths or deletes; "
                                   "split it into simpler commands")
        log("%s\tERROR-OPEN\t%s: %s\t%s" % (stamp(), type(e).__name__, e, mask(cmd[:120])))
    return None


def main():
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw or "{}")
    except ValueError as e:
        log("%s\tERROR-OPEN\tbad json: %s" % (stamp(), e))
        return 0
    try:
        d = decide(payload)
    except Exception as e:
        cmd = str((payload.get("tool_input") or {}).get("command") or "")
        log("%s\tERROR\t%s: %s\t%s" % (stamp(), type(e).__name__, e, mask(cmd[:120])))
        if risky(cmd):
            sys.stderr.write("Manas guard: could not check a command that touches protected paths\n")
            return 2
        return 0
    if d is None:
        return 0
    cmd = (payload.get("tool_input") or {}).get("command") or ""
    log("%s\t%s\t%s" % (stamp(), d.rule, mask(cmd[:120])))
    sys.stderr.write("Manas guard [%s]: %s\n" % (d.rule, d.reason))
    return 2


if __name__ == "__main__":
    sys.exit(main())
