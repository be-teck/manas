#!/usr/bin/python3 -ISB
"""Checks for Thulla on made-up chats: each colour from each tool, titles cleaned and keys masked, renames and pins
kept beside the transcript (never in it), tidy, the claude.ai import, the open command, and the local server's token."""
import json, os, shutil, sys, tempfile, threading, time, urllib.request, urllib.error, zipfile

sys.dont_write_bytecode = True
HOME = tempfile.mkdtemp(prefix="thulla-")
for k, sub in (("CLAUDE", "claude"), ("CODEX", "codex"), ("GEMINI", "gemini"), ("QWEN", "qwen")):
    os.environ["THULLA_" + k] = os.path.join(HOME, sub)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import thulla  # noqa: E402

FAILS = []


def check(name, ok):
    print("%s %s" % ("PASS" if ok else "FAIL", name))
    if not ok:
        FAILS.append(name)


def iso(age):
    return time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(time.time() - age))


def write(path, records, age, as_json=False):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(json.dumps(records) if as_json else "".join(json.dumps(r) + "\n" for r in records))
    os.utime(path, (time.time() - age, time.time() - age))


def user(text, age, **kw):
    return dict({"type": "user", "cwd": HOME, "timestamp": iso(age), "message": {"role": "user", "content": text}}, **kw)


def bot(content, age, **kw):
    c = [{"type": "text", "text": content}] if isinstance(content, str) else content
    return dict({"type": "assistant", "cwd": HOME, "timestamp": iso(age), "message": {"role": "assistant", "content": c}}, **kw)


def result(tid, age, err=False):
    return user([{"type": "tool_result", "tool_use_id": tid, "content": "boom" if err else "ok", "is_error": err}], age)


def main():
    root = os.path.join(HOME, "manas")
    os.makedirs(os.path.join(root, "vault"))
    with open(os.path.join(root, "vault", "launch.md"), "w") as f:
        f.write("# Launch\n- [ ] book the shoot\n- [x] done thing\n")
    c = os.path.join(HOME, "claude", "-proj")
    key = "sk-" + "ab" * 20
    write(os.path.join(c, "done1.jsonl"), [user("hey can you please fix the login bug %s. it breaks" % key, 300),
                                           bot("Fixed it and all tests pass.", 290)], 290)
    write(os.path.join(c, "ask1.jsonl"), [user("plan the launch", 900), bot("Two options.\nWhich one do you want?", 880)], 880)
    bash = {"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "git push origin main"}}
    write(os.path.join(c, "perm1.jsonl"), [user("ship it", 900), bot([bash], 880)], 880)
    write(os.path.join(c, "live1.jsonl"), [user("refactor", 20), bot([dict(bash, id="t2")], 10)], 10)
    write(os.path.join(c, "err1.jsonl"), [user("deploy", 900), bot("API Error: overloaded", 890, isApiErrorMessage=True)], 890)
    write(os.path.join(c, "stop1.jsonl"), [user("long job", 900), user("[Request interrupted by user]", 880)], 880)
    write(os.path.join(c, "dead1.jsonl"), [user("run tests", 900), bot([dict(bash, id="t3")], 890), result("t3", 885, True)], 885)
    todo = {"type": "tool_use", "id": "t4", "name": "TodoWrite", "input": {"todos": [
        {"content": "write docs", "status": "completed"}, {"content": "add tests", "status": "pending"}]}}
    write(os.path.join(c, "todo1.jsonl"), [user("build feature", 900), bot([todo], 899), result("t4", 898),
                                           bot("Feature built.", 897)], 897)
    write(os.path.join(c, "fail1.jsonl"), [user("fix ci", 900), bot("I couldn't get the build to pass.", 890)], 890)
    write(os.path.join(c, "old1.jsonl"), [user("old question", 3 * 86400), bot("What color?", 3 * 86400)], 3 * 86400)
    write(os.path.join(c, "named1.jsonl"), [user("x", 2 * 86400), bot("ok done", 2 * 86400),
                                            {"type": "custom-title", "customTitle": "My named chat"}], 2 * 86400)
    write(os.path.join(c, "side1.jsonl"), [user("main ask", 900), bot("all good", 890),
                                           user("helper ask", 880, isSidechain=True)], 880)
    write(os.path.join(HOME, "codex", "2026", "12", "06", "rollout-a.jsonl"), [
        {"type": "session_meta", "timestamp": iso(900), "payload": {"id": "cdx-1", "cwd": HOME}},
        {"type": "event_msg", "timestamp": iso(900), "payload": {"type": "user_message", "message": "<env>ctx</env>"}},
        {"type": "event_msg", "timestamp": iso(899), "payload": {"type": "user_message", "message": "add a readme"}},
        {"type": "event_msg", "timestamp": iso(890), "payload": {"type": "task_complete", "last_agent_message": "Added README."}}], 890)
    write(os.path.join(HOME, "codex", "2026", "12", "06", "rollout-b.jsonl"), [
        {"type": "session_meta", "timestamp": iso(900), "payload": {"id": "cdx-2", "cwd": HOME}},
        {"type": "event_msg", "timestamp": iso(899), "payload": {"type": "user_message", "message": "clean tmp"}},
        {"type": "event_msg", "timestamp": iso(890), "payload": {"type": "exec_approval_request", "command": ["rm", "-rf", "tmp"]}}], 890)
    write(os.path.join(HOME, "gemini", "h1", "chats", "session-g.json"), {"sessionId": "gem-1", "startTime": iso(900),
          "messages": [{"type": "user", "content": "summarise notes", "timestamp": iso(900)},
                       {"type": "error", "content": "quota exceeded", "timestamp": iso(890)}]}, 890, True)
    write(os.path.join(HOME, "qwen", "h2", "chats", "session-q.json"), {"sessionId": "qw-1", "messages": [
          {"type": "user", "content": "hello qwen", "timestamp": iso(900)}, {"type": "gemini", "content": "Hi, done.", "timestamp": iso(890)}]}, 890, True)
    write(os.path.join(root, "state", "thulla-feeds", "aider.json"), {"tool": "aider", "id": "a1", "title": "Port to Go",
          "state": "waiting", "detail": "needs review", "next": ["merge PR"], "updated": iso(60)}, 60, True)

    b = thulla.Board(root)
    snap = b.snapshot()
    by = {r["key"]: r for r in snap["chats"]}
    st = lambda k: by.get(k, {}).get("state")
    check("done reply is green", st("claude:done1") == "done")
    check("a question at the end is yellow", st("claude:ask1") == "waiting" and "Which one" in by["claude:ask1"]["why"])
    check("a tool call left unanswered is yellow and names the command",
          st("claude:perm1") == "waiting" and "git push origin main" in by["claude:perm1"]["why"])
    check("a fresh tool call is working", st("claude:live1") == "working")
    check("API error is red", st("claude:err1") == "failed")
    check("interrupted is red", st("claude:stop1") == "failed")
    check("a failed tool with no reply after is red", st("claude:dead1") == "failed" and "error" in by["claude:dead1"]["why"])
    check("a done reply with open to-dos is red", st("claude:todo1") == "failed" and "1 to-do left" == by["claude:todo1"]["why"])
    check("a reply that says it failed is red", st("claude:fail1") == "failed")
    check("a question untouched for days is idle", st("claude:old1") == "idle")
    check("Claude's own /rename title wins", by["claude:named1"]["title"] == "My named chat")
    check("helper (sidechain) turns don't change the chat", st("claude:side1") == "done" and by["claude:side1"]["turns"] == 1)
    t = by["claude:done1"]["title"]
    check("titles drop filler and mask keys", t.startswith("Fix the login bug") and key not in t and
          key not in json.dumps(snap))
    check("Codex done and approval request", st("codex:cdx-1") == "done" and st("codex:cdx-2") == "waiting" and
          "rm -rf tmp" in by["codex:cdx-2"]["why"] and by["codex:cdx-1"]["title"] == "Add a readme")
    check("Gemini error is red, Qwen reply is green", st("gemini:gem-1") == "failed" and st("qwen:qw-1") == "done")
    check("an open feed file shows as its own tool", st("aider:a1") == "waiting" and by["aider:a1"]["title"] == "Port to Go")
    order = [r["state"] for r in snap["chats"]]
    check("sorted waiting, not done, working, done, idle",
          order == sorted(order, key=lambda s: thulla.ORDER[s]))
    nxt = [n["text"] for n in snap["next"]]
    check("Next holds open to-dos and unchecked note boxes", "add tests" in nxt and "book the shoot" in nxt and
          "write docs" not in nxt and "done thing" not in nxt and "merge PR" in nxt)
    check("Past holds old done chats", by["claude:named1"]["tab"] == "past" and by["claude:done1"]["tab"] == "now")

    before = open(os.path.join(c, "done1.jsonl")).read()
    b.set_meta("claude:done1", title="Login fix", pin=True, group="BE Realty")
    by = {r["key"]: r for r in b.rows()}
    check("rename, pin and group are kept, transcript untouched", by["claude:done1"]["title"] == "Login fix" and
          by["claude:done1"]["pin"] and by["claude:done1"]["group"] == "BE Realty" and
          open(os.path.join(c, "done1.jsonl")).read() == before)
    check("a pinned chat sorts first", b.rows()[0]["key"] == "claude:done1")
    b.set_meta("claude:done1", pin=False, title="")
    n = b.tidy()
    by = {r["key"]: r for r in b.rows()}
    check("tidy archives old done chats only, reversibly", n >= 1 and by["claude:named1"]["archived"] and
          not by["claude:ask1"]["archived"] and not by["claude:done1"]["archived"])

    cmd = b.open_command("claude:done1")
    check("open resumes the chat in its folder", cmd == "cd %s && claude --resume done1" % HOME)
    check("open refuses unknown or odd ids", b.open_command("claude:nope") is None and b.open_command("x:y;rm") is None)

    z = os.path.join(HOME, "export.zip")
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("conversations.json", json.dumps([{"uuid": "11111111-2222", "name": "", "updated_at": iso(5000),
                    "chat_messages": [{"sender": "human", "text": "please draft an email to the bank"}]}]))
    check("claude.ai export import keeps title and link, not text", thulla.import_claude_ai(z, root) == 1 and
          b.snapshot()["claude_ai"][0]["title"] == "Draft an email to the bank" and
          b.snapshot()["claude_ai"][0]["link"] == "https://claude.ai/chat/11111111-2222" and
          "chat_messages" not in open(os.path.join(root, "state", "thulla-claude-ai.json")).read())
    check("terminal view renders", "WAITING ON YOU" in thulla.render(b.snapshot(), False))

    port = 7499
    threading.Thread(target=thulla.serve, args=(port, False, root), daemon=True).start()
    time.sleep(0.6)
    page = urllib.request.urlopen("http://127.0.0.1:%d/" % port).read().decode()
    tok = page.split('const TOKEN = "')[1].split('"')[0]

    def get(path, token, host=None):
        rq = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path), headers={"X-Thulla": token})
        if host:
            rq.add_header("Host", host)
        try:
            return urllib.request.urlopen(rq).status
        except urllib.error.HTTPError as e:
            return e.code
    check("server: page has a token, data needs it, a foreign Host is refused", len(tok) > 20 and
          get("/api/board", tok) == 200 and get("/api/board", "wrong") == 403 and get("/api/board", tok, "evil.com:%d" % port) == 403)
    shutil.rmtree(HOME)
    print("\n%s" % ("ALL PASS" if not FAILS else "%d FAILED" % len(FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
