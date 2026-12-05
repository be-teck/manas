"""manas spend: where the token bill went, from the session transcripts on this Mac. Read only, no network.

Every number comes from the usage lines already stored in the session transcripts. Prices live in state/rates.json
(USD per million tokens) so you can correct them; a rate nobody confirmed is printed as unconfirmed. The replay
re-prices the same calls as if the session had been summarised whenever its context passed a ceiling.
"""
import calendar
import collections
import glob
import json
import os
import re
import time

PROJECTS = "~/.claude/projects"
TZ_OFFSET = time.localtime().tm_gmtoff  # local UTC offset in seconds
TZ = time.strftime("%Z")
DAYS = 30
CEILINGS = (150000, 200000, 250000, 300000, 400000)
BANDS = ((50000, "under 50k"), (100000, "50-100k"), (200000, "100-200k"), (400000, "200-400k"), (700000, "400-700k"),
         (None, "700k and over"))
SUMMARY_OUT = 12000    # tokens a summary reply costs (measured on real sessions)
SUMMARY_KEEP = 50000   # context left after a summary; it is written to the cache again
WINDOW_7D = 7
OVER = 200000          # the ceiling the brief line reports against

RATE_KEYS = ("input", "output", "cache_write_5m", "cache_write_1h", "cache_read")
RATES_SOURCE = "API reference 2026-11-03"
# list prices from the API reference; cache writes are not listed there (assumed 1.25x / 2x input) and haiku's cache
# read is assumed at 5% of input like the other two, so every row stays marked check until you confirm
DEFAULT_RATES = {
    "usd_inr": 88.0,
    "usd_inr_check": True,
    "source": RATES_SOURCE,
    "models": {
        "opus": {"input": 4, "output": 20, "cache_write_5m": 5, "cache_write_1h": 8, "cache_read": 0.2, "check": True},
        "sonnet": {"input": 2, "output": 10, "cache_write_5m": 2.5, "cache_write_1h": 4, "cache_read": 0.1,
                   "check": True},
        "fable": {"input": 8, "output": 40, "cache_write_5m": 10, "cache_write_1h": 16, "cache_read": 0.2,
                  "check": True},
        "haiku": {"input": 0.1, "output": 0.5, "cache_write_5m": 0.125, "cache_write_1h": 0.2, "cache_read": 0.005,
                  "check": True},
    },
}
LANES = ("sonnet", "opus-hard", "opus-ui", "opus-bounce")
VERDICTS = ("pass", "fixed", "bounce")
KILL_MIN = 20
KILL_BOUNCE_PCT = 30.0
KILL_ADVISOR_PCT = 50.0
LANE_RE = re.compile(r"^\s*LANE:\s*(sonnet|opus-hard|opus-ui|opus-bounce)\b", re.M)  # first 5 lines only
VERDICT_RE = re.compile(r"^\s*VERDICT:\s*(pass|fixed|bounce)\b", re.M)  # first 3 lines only
LEAK_RE = re.compile(r"^\s*(PLAN|CORRECTION|STOP):", re.M)  # the advisor's card opening a line, not its name
SECRETISH = re.compile(r"[A-Za-z0-9_\-]{28,}")


def rates_path(root):
    return os.path.join(root, "state", "rates.json")


def load_rates(root):
    p = rates_path(root)
    if not os.path.exists(p):
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            json.dump(DEFAULT_RATES, f, indent=2)
            f.write("\n")
        return json.loads(json.dumps(DEFAULT_RATES))
    try:
        with open(p, encoding="utf-8") as f:
            r = json.load(f)
        ok = isinstance(r.get("usd_inr"), (int, float)) and all(
            isinstance(r["models"][fam].get(k), (int, float)) for fam in ("opus", "sonnet", "haiku") for k in RATE_KEYS)
        if ok:
            r["models"].setdefault("fable", dict(DEFAULT_RATES["models"]["fable"]))  # optional row, shown unconfirmed
    except (OSError, ValueError, KeyError, AttributeError):
        ok = False
    if not ok:
        raise SystemExit("%s is not valid: need usd_inr and models.opus/sonnet/haiku with %s" %
                         (p, ", ".join(RATE_KEYS)))
    return r


def family(model):
    m = (model or "").lower()
    if "fable" in m:
        return "fable"
    if "opus" in m:
        return "opus"
    if "haiku" in m:
        return "haiku"
    return "sonnet"


def parse_lane(brief):
    """The lane a builder (or the builder a checker checks) was dealt: its LANE line, within the brief's first 5."""
    m = LANE_RE.search("\n".join(str(brief or "").splitlines()[:5]))
    return m.group(1) if m else "none"


def parse_verdict(reply):
    """The checker's verdict line, within the reply's first 3 lines."""
    m = VERDICT_RE.search("\n".join(str(reply or "").splitlines()[:3]))
    return m.group(1) if m else "none"


def ist_week(ts):
    """The Monday (local time) of the week holding epoch `ts`, as YYYY-MM-DD."""
    t = time.gmtime(ts + TZ_OFFSET)
    return time.strftime("%Y-%m-%d", time.gmtime(ts + TZ_OFFSET - t.tm_wday * 86400))


def run_model(costs):
    """The family that spent the most dollars in one run."""
    return max(costs, key=costs.get) if costs else "none"


def leaks_advisor(brief):
    """True when a checker brief carries advisor output: a line opening PLAN:, CORRECTION: or STOP:."""
    return bool(LEAK_RE.search(str(brief or "")))


def short_model(model):
    """The model name from its family word on (opus-5-5), which is all that matters on a report."""
    m = re.search(r"(opus|sonnet|haiku|fable).*", model or "")
    return m.group(0) if m else model


def epoch(ts):
    try:
        return calendar.timegm((int(ts[0:4]), int(ts[5:7]), int(ts[8:10]), int(ts[11:13]), int(ts[14:16]),
                                int(ts[17:19])))
    except (TypeError, ValueError):
        return 0


def ist_date(t):
    return time.strftime("%d %b %Y", time.gmtime(t + TZ_OFFSET))


def cutoff_for(days, since):
    if since:
        try:
            return calendar.timegm(time.strptime(since, "%Y-%m-%d")) - TZ_OFFSET
        except ValueError:
            raise SystemExit("--since wants YYYY-MM-DD, got %r" % since)
    return time.time() - days * 86400


def band_of(ctx):
    for i, (top, _) in enumerate(BANDS):
        if top is None or ctx < top:
            return i


def read_calls(cut):
    """One record per model reply made since `cut`, plus the files that held them.

    Transcripts are pre-filtered by modification time for speed, but a long session resumed today still holds old
    replies, so each reply is kept only if its own timestamp is in the window. A reply with no readable time is kept
    and counted in the third value.

    A reply is written on several lines, and a resumed or copied session repeats whole replies in another file; one
    usage per (message id, request id) across all files. The reply belongs to the first file that holds it, unless a
    later copy sits in a helper's transcript: then it is the helper's, so the helper share stays true."""
    root = os.path.expanduser(PROJECTS)
    calls, held, seen, untimed = [], set(), {}, 0
    for f in glob.glob(root + "/**/*.jsonl", recursive=True):
        try:
            if os.path.getmtime(f) < cut:
                continue
            fh = open(f, encoding="utf-8", errors="replace")
        except OSError:
            continue
        rel = f[len(root) + 1:].split("/")
        helper = len(rel) >= 3 and rel[-2] == "subagents"
        sid = (rel[0], rel[1] if helper else rel[-1][:-6])
        agent = ""
        if helper:
            try:
                with open(f[:-6] + ".meta.json", encoding="utf-8") as mf:
                    agent = str(json.load(mf).get("agentType") or "?")
            except (OSError, ValueError):
                agent = "?"
        with fh:
            for line in fh:
                if '"usage"' not in line:
                    continue
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                m = d.get("message")
                u = m.get("usage") if isinstance(m, dict) else None
                if not u or d.get("type") != "assistant" or str(m.get("model", "")).startswith("<"):
                    continue
                k = (m.get("id"), d.get("requestId"))
                if k != (None, None) and k in seen:
                    first = seen[k]
                    if helper and not first["helper"]:
                        first.update(file=f, sid=sid, helper=True, agent=agent)
                    continue
                ts = epoch(d.get("timestamp") or "")
                if ts and ts < cut:
                    continue
                inp, cw = u.get("input_tokens") or 0, u.get("cache_creation_input_tokens") or 0
                cc = u.get("cache_creation")
                w1 = min(cw, (cc.get("ephemeral_1h_input_tokens") or 0) if isinstance(cc, dict) else 0)
                c = {"file": f, "sid": sid, "helper": helper, "agent": agent, "model": m.get("model") or "?",
                     "ts": ts, "in": inp, "w5": cw - w1, "w1": w1,
                     "cr": u.get("cache_read_input_tokens") or 0, "out": u.get("output_tokens") or 0}
                seen[k] = c
                calls.append(c)
                held.add(f)
                untimed += not ts
    return calls, len(held), untimed


def price(c, r):
    """Dollars for one call at family rates `r`."""
    return (c["in"] * r["input"] + c["w5"] * r["cache_write_5m"] + c["w1"] * r["cache_write_1h"] +
            c["cr"] * r["cache_read"] + c["out"] * r["output"]) / 1e6


def replay(calls, rates):
    """Cost of the same calls if a session were summarised each time its context passed `ceiling`.

    Per transcript, in time order. A fall of more than 40% in context means the real session already summarised, so the
    simulated trim is dropped there. Each simulated summary reads the whole context, writes a reply and puts the kept
    context into the cache again. With no ceiling the sum is exactly the actual bill."""
    by_file = collections.OrderedDict()
    for c in calls:
        by_file.setdefault(c["file"], []).append(c)
    for seq in by_file.values():
        seq.sort(key=lambda c: c["ts"])  # a reply handed to a helper's file arrives out of order; the sort is stable
    out = {}
    for ceiling in (None,) + CEILINGS:
        total, summaries = 0.0, 0
        for seq in by_file.values():
            off, prev = 0, None
            for c in seq:
                r = rates["models"][family(c["model"])]
                w = c["w5"] + c["w1"]
                ctx = c["in"] + w + c["cr"]
                if prev is not None and ctx < prev * 0.6:
                    off = 0
                prev = ctx
                sim = ctx - off
                if ceiling and sim > ceiling:
                    total += (sim * r["cache_read"] + SUMMARY_OUT * r["output"] +
                              SUMMARY_KEEP * r["cache_write_5m"]) / 1e6
                    summaries += 1
                    off = ctx - SUMMARY_KEEP
                    sim = SUMMARY_KEEP
                w_sim = min(w, sim)
                wrate = (c["w5"] * r["cache_write_5m"] + c["w1"] * r["cache_write_1h"]) / w if w else 0
                total += (c["in"] * r["input"] + w_sim * wrate + max(0, sim - w_sim - c["in"]) * r["cache_read"] +
                          c["out"] * r["output"]) / 1e6
        out[ceiling] = (total, summaries)
    return out


def first_line(sid):
    """The first thing you typed in a session, 60 characters, with anything key-shaped masked."""
    path = os.path.join(os.path.expanduser(PROJECTS), sid[0], sid[1] + ".jsonl")
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                if '"user"' not in line:
                    continue
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                m = d.get("message")
                if d.get("type") != "user" or d.get("isMeta") or not isinstance(m, dict):
                    continue
                c = m.get("content")
                if isinstance(c, list):
                    c = " ".join(x.get("text", "") for x in c if isinstance(x, dict) and x.get("type") == "text")
                text = " ".join(str(c or "").split())
                if text and not text.startswith("<"):
                    return SECRETISH.sub("...", text)[:60]
    except OSError:
        pass
    return "(no typed line)"


def share(x, total):
    return round(100.0 * x / total, 1) if total else 0.0


def _text(content):
    if isinstance(content, list):
        content = " ".join(x.get("text", "") for x in content if isinstance(x, dict) and x.get("type") == "text")
    return content if isinstance(content, str) else ""


def _handback(content):
    """The report a helper hands back through its SubagentHandback tool call: most helpers reply this way, not in
    plain text."""
    t = ""
    for x in content if isinstance(content, list) else []:
        if isinstance(x, dict) and x.get("type") == "tool_use" and x.get("name") == "SubagentHandback":
            msg = x.get("input", {}).get("message") if isinstance(x.get("input"), dict) else None
            t = msg if isinstance(msg, str) else t
    return t


def run_texts(path):
    """(first user text = the brief, last assistant text or handed-back report = the reply) of one subagent
    transcript."""
    brief, reply = "", ""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                kind = '"user"' if not brief else '"assistant"'
                if kind not in line:
                    continue
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                m = d.get("message")
                if not isinstance(m, dict):
                    continue
                if d.get("type") == "user" and not brief:
                    brief = _text(m.get("content"))
                elif d.get("type") == "assistant":
                    t = _handback(m.get("content")) or _text(m.get("content"))
                    if t.strip():
                        reply = t
    except OSError:
        pass
    return brief, reply


def main_spawns(cut):
    """Agent spawns in main transcripts that produced a subagent file, and how many named no model.

    A spawn the guard denied leaves no subagent file, so it is not counted; the join is the tool_use id that every
    subagent's meta file carries."""
    root = os.path.expanduser(PROJECTS)
    made = set()
    for meta in glob.glob(root + "/*/*/subagents/*.meta.json"):
        try:
            with open(meta, encoding="utf-8") as f:
                made.add(json.load(f).get("toolUseId"))
        except (OSError, ValueError, AttributeError):
            continue
    total = no_model = 0
    seen = set()
    for f in glob.glob(root + "/*/*.jsonl"):
        try:
            if os.path.getmtime(f) < cut:
                continue
            fh = open(f, encoding="utf-8", errors="replace")
        except OSError:
            continue
        with fh:
            for line in fh:
                if '"Agent"' not in line:
                    continue
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                m = d.get("message")
                if d.get("type") != "assistant" or not isinstance(m, dict) or not isinstance(m.get("content"), list):
                    continue
                ts = epoch(d.get("timestamp") or "")
                if ts and ts < cut:
                    continue
                for b in m["content"]:
                    if not (isinstance(b, dict) and b.get("type") == "tool_use" and b.get("name") == "Agent"):
                        continue
                    if b.get("id") in seen or b.get("id") not in made:
                        continue
                    seen.add(b.get("id"))
                    total += 1
                    inp = b.get("input")
                    no_model += not (isinstance(inp, dict) and inp.get("model"))
    return {"total": total, "no_model": no_model}


def report(root, days=DAYS, since=None):
    rates = load_rates(root)
    cut = cutoff_for(days, since)
    calls, files, untimed = read_calls(cut)
    cost = [price(c, rates["models"][family(c["model"])]) for c in calls]
    total = sum(cost)
    tok = collections.Counter()
    kind = collections.Counter()
    for c, usd in zip(calls, cost):
        r = rates["models"][family(c["model"])]
        tok["input"] += c["in"]
        tok["cache_write"] += c["w5"] + c["w1"]
        tok["cache_read"] += c["cr"]
        tok["output"] += c["out"]
        kind["input"] += c["in"] * r["input"] / 1e6
        kind["cache_write"] += (c["w5"] * r["cache_write_5m"] + c["w1"] * r["cache_write_1h"]) / 1e6
        kind["cache_read"] += c["cr"] * r["cache_read"] / 1e6
        kind["output"] += c["out"] * r["output"] / 1e6
    models, helpers, agents, bands, sessions = (collections.OrderedDict(), collections.Counter(),
                                                collections.defaultdict(lambda: [0, 0.0, set()]),
                                                [[0, 0.0] for _ in BANDS], {})
    for c, usd in zip(calls, cost):
        row = models.setdefault(c["model"], [0, 0.0])
        row[0] += 1
        row[1] += usd
        helpers["helpers" if c["helper"] else "main"] += usd
        if c["helper"]:
            a = agents[c["agent"]]
            a[0] += 1
            a[1] += usd
            a[2].add(c["file"])
        b = bands[band_of(c["in"] + c["w5"] + c["w1"] + c["cr"])]
        b[0] += 1
        b[1] += usd
        s = sessions.setdefault(c["sid"], {"calls": 0, "usd": 0.0, "first": c["ts"] or None})
        s["calls"] += 1
        s["usd"] += usd
        if c["ts"] and (s["first"] is None or c["ts"] < s["first"]):
            s["first"] = c["ts"]
    top = sorted(sessions.items(), key=lambda kv: -kv[1]["usd"])[:5]
    sim = replay(calls, rates)
    actual = sim[None][0]
    span = max(1.0, (time.time() - cut) / 86400)
    unconfirmed = sorted(f for f, m in rates["models"].items() if m.get("check") and
                         any(family(mod) == f for mod in models))
    r = {
        "window": {"days": days if not since else None, "since": since, "from": ist_date(cut), "files": files,
                   "calls": len(calls), "untimed": untimed, "at": time.strftime("%Y-%m-%d %H:%M %Z")},
        "total": {"usd": round(total, 2), "inr": round(total * rates["usd_inr"]), "usd_inr": rates["usd_inr"],
                  "usd_inr_unconfirmed": bool(rates.get("usd_inr_check")), "show_inr": bool(rates.get("show_inr"))},
        "tokens": dict(tok),
        "kinds": {k: {"tokens": tok[k], "usd": round(kind[k], 2), "share": share(kind[k], total)}
                  for k in ("cache_read", "cache_write", "output", "input")},
        "models": [{"model": short_model(m), "family": family(m), "calls": v[0], "usd": round(v[1], 2),
                    "share": share(v[1], total), "rate_unconfirmed": family(m) in unconfirmed}
                   for m, v in models.items()],
        "main_vs_helpers": {k: {"usd": round(helpers[k], 2), "share": share(helpers[k], total)}
                            for k in ("main", "helpers")},
        "helper_types": [{"type": t, "runs": len(v[2]), "calls": v[0], "usd": round(v[1], 2),
                          "share": share(v[1], total)} for t, v in sorted(agents.items(), key=lambda kv: -kv[1][1])],
        "bands": [{"band": BANDS[i][1], "calls": b[0], "usd": round(b[1], 2), "share": share(b[1], total)}
                  for i, b in enumerate(bands)],
        "top_sessions": [{"first_line": first_line(sid), "date": ist_date(v["first"]) if v["first"] else "?",
                          "calls": v["calls"], "usd": round(v["usd"], 2)} for sid, v in top],
        "replay": {"actual_usd": round(actual, 2),
                   "ceilings": [{"ceiling": w, "usd": round(sim[w][0], 2),
                                 "saving_pct": round(100.0 * (1 - sim[w][0] / actual), 1) if actual else 0.0,
                                 "summaries": sim[w][1], "per_day": round(sim[w][1] / span, 1)} for w in CEILINGS]},
        "unconfirmed_models": unconfirmed,
    }
    if cut <= time.time() - WINDOW_7D * 86400:
        write_7d(root, calls, cost, rates)
    return r


def write_7d(root, calls, cost, rates):
    """The one line the session brief shows. Computed here, never inside the hook."""
    now = time.time()
    week = [(c, usd) for c, usd in zip(calls, cost) if c["ts"] >= now - WINDOW_7D * 86400]
    usd = sum(u for _, u in week)
    big = sum(u for c, u in week if c["in"] + c["w5"] + c["w1"] + c["cr"] > OVER)
    p = os.path.join(root, "state", "spend-7d.json")
    tmp = p + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"at": int(now), "days": WINDOW_7D, "usd": round(usd, 2), "pct_over_200k": round(share(big, usd)),
                       "calls": len(week)}, f)
            f.write("\n")
        os.replace(tmp, p)
    except OSError:
        pass


def big(n):
    for div, unit in ((1e9, "B"), (1e6, "M"), (1e3, "k")):
        if n >= div:
            return "%.2f %s" % (n / div, unit) if unit == "B" else "%.0f %s" % (n / div, unit)
    return str(int(n))


def render(r):
    w, t = r["window"], r["total"]
    head = "last %d days" % w["days"] if w["days"] else "since %s" % w["since"]
    L = ["Spend, %s (%s calls since %s %s, in %d session files)" %
         (head, format(w["calls"], ","), w["from"], TZ, w["files"])]
    if w["untimed"]:
        L.append("%s calls without a time (kept)" % format(w["untimed"], ","))
    if t.get("show_inr"):  # rupees only when rates.json says "show_inr": true
        L.append("Total: $%s = Rs %s%s" % (format(t["usd"], ",.2f"), format(t["inr"], ","),
                                           " (Rs at %.2f per $, rate unconfirmed)" % t["usd_inr"]
                                           if t["usd_inr_unconfirmed"] else ""))
    else:
        L.append("Total: $%s" % format(t["usd"], ",.2f"))
    names = (("cache_read", "re-reading context"), ("cache_write", "writing context"), ("output", "replies"),
             ("input", "new input"))
    for k, label in names:
        x = r["kinds"][k]
        L.append("  %-20s %10s tokens  %5.1f%% of cost  $%s" % (label, big(x["tokens"]), x["share"],
                                                               format(x["usd"], ",.2f")))
    L += ["", "By model"]
    for m in r["models"]:
        L.append("  %-26s %7s calls  %5.1f%%  $%s%s" % (m["model"], format(m["calls"], ","), m["share"],
                                                       format(m["usd"], ",.2f"),
                                                       "  (rate unconfirmed)" if m["rate_unconfirmed"] else ""))
    h = r["main_vs_helpers"]
    L += ["", "Main chat %.1f%%  ($%s)   Helpers %.1f%%  ($%s)" % (h["main"]["share"], format(h["main"]["usd"], ",.2f"),
                                                                 h["helpers"]["share"],
                                                                 format(h["helpers"]["usd"], ",.2f"))]
    for a in r["helper_types"]:
        L.append("  %-22s %4d runs  %5.1f%%  $%s" % (a["type"], a["runs"], a["share"], format(a["usd"], ",.2f")))
    L += ["", "Context size per call (what it re-reads)"]
    for b in r["bands"]:
        L.append("  %-14s %7s calls  %5.1f%% of cost" % (b["band"], format(b["calls"], ","), b["share"]))
    L += ["", "Top 5 sessions"]
    for s in r["top_sessions"]:
        L.append("  %s  %5d calls  $%-9s %s" % (s["date"], s["calls"], format(s["usd"], ",.2f"), s["first_line"]))
    p = r["replay"]
    L += ["", "Replay: the same calls with a summary whenever context passes a ceiling (actual $%s)" %
          format(p["actual_usd"], ",.2f")]
    for c in p["ceilings"]:
        L.append("  %3dk  $%-10s saves %5.1f%%   +%s summaries (%.1f a day)" %
                 (c["ceiling"] // 1000, format(c["usd"], ",.2f"), c["saving_pct"], format(c["summaries"], ","),
                  c["per_day"]))
    if r["unconfirmed_models"]:
        L.append("")
        L.append("Rates for %s are list-price guesses; correct them in ~/Manas/state/rates.json." %
                 ", ".join(r["unconfirmed_models"]))
    return "\n".join(L)


def kill_line(line, value, n, tripped, unit="runs"):
    state = "needs %d+ %s" % (KILL_MIN, unit) if n < KILL_MIN else "tripped" if tripped else "holds"
    return {"line": line, "value": round(value, 1), "n": n, "unit": unit, "state": state}


def board(root, days=DAYS, since=None):
    """Agent x model runs, lanes, verdicts, spawns and the weekly strip, from the same calls as report()."""
    rates = load_rates(root)
    cut = cutoff_for(days, since)
    calls, _files, _untimed = read_calls(cut)
    cost = [price(c, rates["models"][family(c["model"])]) for c in calls]
    total = sum(cost)
    main_usd = sum(u for c, u in zip(calls, cost) if not c["helper"])
    chat = collections.Counter()
    runs = collections.OrderedDict()   # file -> one subagent run
    weeks = collections.defaultdict(lambda: {"usd": 0.0, "main": 0.0, "main_sonnet": 0.0, "calls": 0, "big": 0})
    for c, usd in zip(calls, cost):
        fam = family(c["model"])
        if not c["helper"]:
            chat[fam] += usd
        if c["ts"]:
            w = weeks[ist_week(c["ts"])]
            w["usd"] += usd
            w["calls"] += 1
            w["big"] += c["in"] + c["w5"] + c["w1"] + c["cr"] > 100000
            if not c["helper"]:
                w["main"] += usd
                w["main_sonnet"] += usd if fam == "sonnet" else 0
        if c["helper"]:
            run = runs.setdefault(c["file"], {"agent": c["agent"], "sid": c["sid"], "costs": collections.Counter(),
                                              "first": c["ts"] or None})
            run["costs"][fam] += usd
            if c["ts"] and (run["first"] is None or c["ts"] < run["first"]):
                run["first"] = c["ts"]
    rows = collections.OrderedDict()
    lanes = collections.Counter({k: 0 for k in LANES + ("none",)})
    verdicts = collections.Counter({k: 0 for k in VERDICTS + ("none",)})
    by_lane = {k: {"runs": 0, "bounce": 0, "pct": 0.0} for k in LANES + ("none",)}
    adv = {"runs": 0, "usd": 0.0, "sids": set()}
    bounce_sids, leaks = set(), 0
    wk_run = collections.defaultdict(lambda: {"builder_usd": 0.0, "builder": 0, "checks": 0, "bounce": 0})
    for f, run in runs.items():
        run["model"], run["usd"] = run_model(run["costs"]), sum(run["costs"].values())
        row = rows.setdefault((run["agent"], run["model"]), [0, 0.0])
        row[0] += 1
        row[1] += run["usd"]
        wk = wk_run[ist_week(run["first"])] if run["first"] else None
        if run["agent"] == "builder":
            lane = parse_lane(run_texts(f)[0])
            lanes[lane] += 1
            if lane == "opus-bounce":
                bounce_sids.add(run["sid"])
            if wk:
                wk["builder"] += 1
                wk["builder_usd"] += run["usd"]
        elif run["agent"] == "checker":
            brief, reply = run_texts(f)
            verdict, lane = parse_verdict(reply), parse_lane(brief)
            verdicts[verdict] += 1
            by_lane[lane]["runs"] += 1
            by_lane[lane]["bounce"] += verdict == "bounce"
            leaks += leaks_advisor(brief)
            if wk:
                wk["checks"] += 1
                wk["bounce"] += verdict == "bounce"
        elif run["agent"] == "advisor":
            adv["runs"] += 1
            adv["usd"] += run["usd"]
            adv["sids"].add(run["sid"])
    for v in by_lane.values():
        v["pct"] = share(v["bounce"], v["runs"])
    then = len(adv["sids"] & bounce_sids)
    adv_pct = share(then, len(adv["sids"]))
    lane_s = by_lane["sonnet"]
    unconfirmed = sorted(f for f, m in rates["models"].items() if m.get("check") and
                         any(family(c["model"]) == f for c in calls))
    strip = []
    for wk in sorted(weeks):
        w, r = weeks[wk], wk_run.get(wk, {"builder_usd": 0.0, "builder": 0, "checks": 0, "bounce": 0})
        strip.append({"week": wk, "usd": round(w["usd"], 2), "chat_sonnet_pct": share(w["main_sonnet"], w["main"]),
                      "bounce_pct": share(r["bounce"], r["checks"]),
                      "builder_per_run": round(r["builder_usd"] / r["builder"], 2) if r["builder"] else 0.0,
                      "ctx_over_100k_pct": share(w["big"], w["calls"])})
    return {
        "window": {"from": ist_date(cut), "since": since, "calls": len(calls),
                   "at": time.strftime("%Y-%m-%d %H:%M %Z")},
        "rates_source": rates.get("source") or "rates.json",
        "total": {"usd": round(total, 2), "main_usd": round(main_usd, 2), "helpers_usd": round(total - main_usd, 2)},
        "chat_share": [{"family": f, "usd": round(u, 2), "share": share(u, main_usd)}
                       for f, u in sorted(chat.items(), key=lambda kv: -kv[1])],
        "runs": [{"agent": a, "model": m, "runs": v[0], "usd": round(v[1], 2), "per_run": round(v[1] / v[0], 2)}
                 for (a, m), v in sorted(rows.items(), key=lambda kv: (kv[0][0], -kv[1][1]))],
        "lanes": dict(lanes),
        "verdicts": dict(verdicts),
        "bounce_by_lane": by_lane,
        "advisor": {"runs": adv["runs"], "usd": round(adv["usd"], 2), "sessions": len(adv["sids"]),
                    "sessions_then_opus_bounce": then, "pct": adv_pct},
        "advisor_leaks": leaks,
        "spawns": main_spawns(cut),
        "weeks": strip,
        "kill": [kill_line("bounce rate, sonnet lane", lane_s["pct"], lane_s["runs"], lane_s["pct"] > KILL_BOUNCE_PCT),
                 kill_line("advisor sessions still opus-bounce", adv_pct, len(adv["sids"]), adv_pct >= KILL_ADVISOR_PCT,
                           "sessions")],
        "unconfirmed_models": unconfirmed,
    }


def render_board(b):
    w, t = b["window"], b["total"]
    L = ["Board, since %s (%s calls, at %s; rates: %s)" % (w["from"], format(w["calls"], ","), w["at"],
                                                         b["rates_source"]),
         "Total $%s   chat $%s   helpers $%s" % (format(t["usd"], ",.2f"), format(t["main_usd"], ",.2f"),
                                                 format(t["helpers_usd"], ",.2f")), "", "Chat model share"]
    L += ["  %-8s %5.1f%%  $%s" % (c["family"], c["share"], format(c["usd"], ",.2f")) for c in b["chat_share"]]
    L += ["", "Agent x model          runs   $ total   $ per run"]
    L += ["  %-16s %-8s %5d  %9s  %9s" % (r["agent"], r["model"], r["runs"], format(r["usd"], ",.2f"),
                                          format(r["per_run"], ",.2f")) for r in b["runs"]]
    L += ["", "Builder lanes   " + "  ".join("%s %d" % kv for kv in b["lanes"].items()),
          "Checker verdicts   " + "  ".join("%s %d" % kv for kv in b["verdicts"].items()), "Bounce by lane"]
    L += ["  %-12s %3d runs  %5.1f%% bounce" % (k, v["runs"], v["pct"]) for k, v in b["bounce_by_lane"].items()
          if v["runs"]]
    a, sp = b["advisor"], b["spawns"]
    L += ["", "Advisor: %d runs, $%s, %d sessions, %d then opus-bounce (%.1f%%), leaks %d" %
          (a["runs"], format(a["usd"], ",.2f"), a["sessions"], a["sessions_then_opus_bounce"], a["pct"],
           b["advisor_leaks"]),
          "Spawns: %d, of them %d with no model" % (sp["total"], sp["no_model"]), "", "Week strip"]
    L += ["  %s  $%-9s chat on sonnet %5.1f%%  bounce %5.1f%%  builder $%s/run  over 100k %5.1f%%" %
          (x["week"], format(x["usd"], ",.2f"), x["chat_sonnet_pct"], x["bounce_pct"],
           format(x["builder_per_run"], ",.2f"), x["ctx_over_100k_pct"]) for x in b["weeks"]]
    L += ["", "Kill lines"]
    L += ["  %s: %.1f%% over %d %s: %s" % (k["line"], k["value"], k["n"], k["unit"], k["state"]) for k in b["kill"]]
    if b["unconfirmed_models"]:
        L += ["", "Rates for %s include assumed values; confirm them in ~/Manas/state/rates.json." %
              ", ".join(b["unconfirmed_models"])]
    return "\n".join(L)
