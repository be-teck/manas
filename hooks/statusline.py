#!/usr/bin/python3 -ISB
"""Status line: how full this session's context is against the ceiling, what it has cost, and which model.

Reads the JSON the CLI pipes in. A field that is missing is left out, never guessed. One line on stdout, always exit 0;
anything unexpected prints a bare dot.
"""
import sys, os, json, time

CEILING = 200000   # the same number install.sh writes as autoCompactWindow
SAMPLE = os.path.join(os.path.expanduser("~"), "Manas", "state", "statusline-sample.json")
GREEN, AMBER, RED, DIM, OFF = "\033[32m", "\033[33m", "\033[31m", "\033[2m", "\033[0m"
PINK = "\033[95m"
SHAPE_KEYS = ("model", "context_window", "cost", "version")   # the fields this script reads; nothing else is kept


def num(x):
    return x if isinstance(x, (int, float)) and not isinstance(x, bool) else None


def context_tokens(cw):
    """Tokens now in the context: the CLI's own total, else the last call's usage, else its percentage."""
    n = num(cw.get("total_input_tokens"))
    if n:
        return n
    u = cw.get("current_usage")
    if isinstance(u, dict):
        parts = [num(u.get(k)) for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")]
        if any(p is not None for p in parts):
            return sum(p or 0 for p in parts)
    pct, size = num(cw.get("used_percentage")), num(cw.get("context_window_size"))
    return pct * size / 100.0 if pct is not None and size else None


def keep_sample(d):
    """First real input only: keeps the shape of what the CLI sends, without paths, names or ids."""
    try:
        if os.path.exists(SAMPLE):
            with open(SAMPLE, encoding="utf-8") as f:
                if json.load(f).get("_source") != "built from the CLI field list":
                    return
        slim = {k: d[k] for k in SHAPE_KEYS if k in d}
        if isinstance(slim.get("model"), dict):
            slim["model"] = {"display_name": slim["model"].get("display_name")}   # the id is not read, so not kept
        slim["_fields_seen"] = sorted(d)
        slim["_source"] = "first real input"
        os.makedirs(os.path.dirname(SAMPLE), exist_ok=True)
        with open(SAMPLE + ".tmp", "w", encoding="utf-8") as f:
            json.dump(slim, f, indent=2)
            f.write("\n")
        os.replace(SAMPLE + ".tmp", SAMPLE)
    except Exception:
        pass


def line(d):
    cw = d.get("context_window") if isinstance(d.get("context_window"), dict) else {}
    tokens = context_tokens(cw)
    cost = d.get("cost") if isinstance(d.get("cost"), dict) else {}
    usd = num(cost.get("total_cost_usd"))
    model = d.get("model") if isinstance(d.get("model"), dict) else {}
    name = model.get("display_name") if isinstance(model.get("display_name"), str) else ""
    colour, out = DIM, []
    red = False
    if tokens is not None:
        frac = tokens / float(CEILING)
        colour = GREEN if frac < 0.6 else AMBER if frac <= 0.85 else RED
        red = colour == RED
        out.append("%s%dk/%dk ctx%s" % (colour, round(tokens / 1000.0), CEILING // 1000, OFF))
    if usd is not None:
        out.append("$%.2f" % usd)
    if name:
        out.append(" ".join(name.split())[:40])
    if not out:
        return "●"
    return "%s●%s %s" % (colour, OFF, "  ".join(out)) + ("  → /compact at a clean break" if red else "")


def main():
    try:
        d = json.loads(sys.stdin.read() or "{}")
        if not isinstance(d, dict):
            raise ValueError
        sys.stdout.write(line(d).replace("\n", " ") + "\n")
        if d:
            keep_sample(d)
    except Exception:
        sys.stdout.write("●\n")


if __name__ == "__main__":
    main()
    sys.exit(0)
