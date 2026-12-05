#!/usr/bin/python3 -ISB
"""Checks for `manas spend` on made-up transcripts: one usage per reply, cache writes split by lifetime, helpers named,
the replay equals the bill with no ceiling and saves with one, and a key-shaped first line is masked."""
import json, os, shutil, sys, tempfile

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import manas_spend  # noqa: E402

FAILS = []


def check(name, ok):
    print("%s %s" % ("PASS" if ok else "FAIL", name))
    if not ok:
        FAILS.append(name)


def reply(mid, model, cr, cw=0, w1=0, out=10, ts="2026-10-20T10:00:00.000Z"):
    u = {"input_tokens": 2, "cache_creation_input_tokens": cw, "cache_read_input_tokens": cr, "output_tokens": out,
         "cache_creation": {"ephemeral_1h_input_tokens": w1, "ephemeral_5m_input_tokens": cw - w1}}
    return {"type": "assistant", "requestId": "r" + mid, "timestamp": ts, "message": {"id": mid, "model": model, "usage": u}}


def main():
    home = tempfile.mkdtemp(prefix="manas-spend-")
    try:
        proj = os.path.join(home, "projects", "-p")
        os.makedirs(os.path.join(proj, "s1", "subagents"))
        os.makedirs(os.path.join(home, "state"))
        ask = {"type": "user", "message": {"content": "fix the build sk-" + "a1" * 20 + " today"}}
        rows = [ask, reply("m1", "opus-5-5", 10000, 1000, 400, 100), reply("m1", "opus-5-5", 10000, 1000, 400, 100),
                reply("m2", "sonnet-5-5", 5000)]
        for i in range(200):  # a long session climbing past 200k, so a ceiling has something to trim
            rows.append(reply("g%d" % i, "opus-5-5", 20000 + 4000 * i, 3000, 0, 50))
        with open(os.path.join(proj, "s1.jsonl"), "w") as f:
            f.write("".join(json.dumps(r) + "\n" for r in rows))
        with open(os.path.join(proj, "s1", "subagents", "agent-1.jsonl"), "w") as f:
            f.write(json.dumps(reply("h1", "opus-5-5", 1000)) + "\n" + json.dumps(reply("m2", "sonnet-5-5", 5000)) + "\n")
        with open(os.path.join(proj, "s2.jsonl"), "w") as f:  # a resumed session repeats an earlier reply
            f.write(json.dumps(reply("m1", "opus-5-5", 10000, 1000, 400, 100)) + "\n")
        with open(os.path.join(proj, "s1", "subagents", "agent-1.meta.json"), "w") as f:
            json.dump({"agentType": "builder"}, f)
        manas_spend.PROJECTS = os.path.join(home, "projects")
        r = manas_spend.report(home, days=3650)
        opus = (2 * 5 + 600 * 6.25 + 400 * 10 + 10000 * 0.5 + 100 * 25) / 1e6
        check("one usage per reply across all files, tokens and cache lifetimes priced apart",
              r["window"]["calls"] == 203 and r["tokens"]["output"] == 100 + 10 + 200 * 50 + 10 and
              abs(manas_spend.price({"in": 2, "w5": 600, "w1": 400, "cr": 10000, "out": 100},
                                    {"input": 5, "output": 25, "cache_write_5m": 6.25, "cache_write_1h": 10,
                                     "cache_read": 0.5}) - opus) < 1e-9)
        check("helpers named by agent type, opus and sonnet rates marked unconfirmed",
              r["helper_types"][0]["type"] == "builder" and r["helper_types"][0]["runs"] == 1 and
              r["helper_types"][0]["calls"] == 2 and r["unconfirmed_models"] == ["opus", "sonnet"] and
              os.path.exists(os.path.join(home, "state", "rates.json")))
        c200 = next(c for c in r["replay"]["ceilings"] if c["ceiling"] == 200000)
        check("replay with no ceiling equals the bill; a 200k ceiling saves and adds summaries",
              abs(r["replay"]["actual_usd"] - r["total"]["usd"]) < 0.01 and c200["summaries"] >= 1 and
              0 < c200["saving_pct"] < 100)
        check("first line shown, anything key-shaped masked",
              r["top_sessions"][0]["first_line"].startswith("fix the build ...") and "a1a1" not in json.dumps(r))
        check("report renders in dollars by default", "Total: $" in manas_spend.render(r) and "Rs " not in
              manas_spend.render(r))
        os.makedirs(os.path.join(home, "projects", "-q"))
        undated = reply("u1", "opus-5-5", 3000)
        del undated["timestamp"]
        with open(os.path.join(home, "projects", "-q", "s3.jsonl"), "w") as f:
            f.write("".join(json.dumps(x) + "\n" for x in (reply("o1", "opus-5-5", 9000, ts="2026-09-01T10:00:00.000Z"),
                                                            reply("n1", "opus-5-5", 7000, ts="2026-10-29T10:00:00.000Z"),
                                                            undated)))
        w = manas_spend.report(home, since="2026-10-28")
        check("an old reply in a recently touched file is left out; one with no time is kept and counted",
              w["window"]["calls"] == 2 and w["window"]["untimed"] == 1 and w["tokens"]["cache_read"] == 10000 and
              "1 calls without a time" in manas_spend.render(w) and
              manas_spend.report(home, since="2026-08-30")["window"]["calls"] == 206)
    finally:
        shutil.rmtree(home)
    print("\n%s" % ("ALL PASS" if not FAILS else "%d FAILED" % len(FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
