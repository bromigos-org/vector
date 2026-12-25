#!/usr/bin/env python3
"""VECTOR's desktop console files a tracker item when Sir asks (holo/vector/intents.py, shift.py; vector#99).

    python3 tools/test-shift-file.py

Covers: the `file_item` intent ("file a ticket for ...", "add a tracker item ...", "log a bug ...",
"put ... on the backlog"), with the item's words and the company; filings that are money, a
secret or arming refused; questions and other sessions' words filing nothing; a bare "file a
ticket" asking one question, and its answer filing; two companies named asking which. Acting on
it: the words go to the company's lead over its documented contract (POST /v1/intake, the five
fields, `owner_desktop`), once within the dedupe window, kept apart from a `queue` of the same
words, recorded in the ledger as a filing, and said as a filed tracker item when the lead
proposes it; nothing is filed while he's switched off.

The lead here is a real HTTP server on 127.0.0.1 speaking the lead's documented contract
(docs/shift.md, "New work and the lead"; the control repository's docs/lead.md, "The HTTP
contract", which tools/test-shift.py and tools/test-shift-lead-async.py stand in for too). Like
the real one it refuses another path (404), another verb (405) and a missing or wrong token
(401); it also refuses a body that is not exactly the five documented fields (400), which is
stricter than the documented contract, never more generous. A desk's words are `owner_desktop`,
which the lead files as a proposal at most (docs/shift.md), so it answers `proposing` and never
`starting` for them. The request goes through shift._lead_post, the real client. Nothing here
reaches a lab or GitHub. Exit 1 on any failure.
"""
import http.server
import json
import os
import sys
import tempfile
import threading
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

TMP = tempfile.mkdtemp(prefix="vector-shift-file-")
os.environ.update(HOME=TMP, XDG_RUNTIME_DIR=TMP, XDG_CONFIG_HOME=os.path.join(TMP, ".config"),
                  XDG_STATE_HOME=os.path.join(TMP, ".local/state"),
                  BROMIGOS_GHOSTS_BIN=os.path.join(TMP, "no-ghosts"), BROMIGOS_LAB_BIN=os.path.join(TMP, "no-lab"))
os.makedirs(os.path.join(TMP, ".config/bromigos/vector"))
os.makedirs(os.path.join(TMP, ".local/state/bromigos"))

try:                                   # CI: no bromigos-core, so no private overlay module; an empty one
    import bromigos_private  # noqa: F401
except ImportError:
    with open(os.path.join(TMP, "bromigos_private.py"), "w") as f:
        f.write("def data(): return {}\ndef present(): return False\ndef get(key, default=None): return default\n"
                "def url(name, path='', default=''): return default\ndef vault(name, default=''): return default\n"
                "def vault_root(default=''): return default\ndef lan_domain(default=''): return default\n"
                "def path(name, default=''): return default\nPATH = ''\n")
    sys.path.insert(0, TMP)

BAD = [0]


def ok(cond, what, detail=""):
    print(f"{'pass' if cond else 'FAIL'}  {what}" + (f"  ({detail})" if detail and not cond else ""))
    BAD[0] += not cond


TOKEN = "t" * 40
FIELDS = {"text", "provenance", "channel", "ref", "received_at"}
SEEN = []


class Lead(http.server.BaseHTTPRequestHandler):
    """The lead's /v1/intake as documented; what the real one refuses, this refuses."""

    def _send(self, code, doc):
        raw = json.dumps(doc).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        self._send(405 if self.path == "/v1/intake" else 404, {"error": "not served"})

    def do_POST(self):
        if self.path != "/v1/intake":
            return self._send(404, {"error": "not served"})
        if self.headers.get("Authorization") != "Bearer " + TOKEN:
            return self._send(401, {"error": "unauthorized"})
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)))
        except ValueError:
            return self._send(400, {"error": "not json"})
        if not isinstance(body, dict) or set(body) != FIELDS or not all(isinstance(body[k], str) and body[k] for k in FIELDS):
            return self._send(400, {"error": "bad body"})
        SEEN.append(body)
        if body["provenance"] == "owner_desktop":      # a desk's words: a proposal at most
            out = {"outcome": "proposing", "line": "Proposal: the footer links overlap on mobile.", "intake_id": "cd" * 16}
        else:
            out = {"outcome": "starting", "line": "Starting.", "intake_id": "ab" * 16}
        self._send(200, dict(out, earlier=[]))

    def log_message(self, *a):
        pass


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True


SERVER = Server(("127.0.0.1", 0), Lead)
URL = f"http://127.0.0.1:{SERVER.server_address[1]}"
threading.Thread(target=SERVER.serve_forever, daemon=True).start()
with open(os.path.join(TMP, "lead-token"), "w") as f:
    f.write(TOKEN)
with open(os.path.join(TMP, ".config/bromigos/vector/vector.toml"), "w") as f:
    f.write(f"""[shift]
[shift.companies.Example]
aliases = ["example-co"]
control_repo = "my-org/agents"
lead_url = "{URL}"
lead_token_file = "{os.path.join(TMP, 'lead-token')}"

[shift.companies.Other]
aliases = ["other-co"]
control_repo = "other-org/agents"
""")


def status(method, path, token=None, body=b"{}"):
    req = urllib.request.Request(URL + path, data=body if method == "POST" else None, method=method,
                                 headers={"Content-Type": "application/json",
                                          **({"Authorization": "Bearer " + token} if token else {})})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


# ------------------------------------------------------------------ 0. the stand-in refuses what the lead refuses
ok(status("POST", "/v1/intake") == 401 and status("POST", "/v1/intake", "x" * 40) == 401,
   "the lead refuses a request without its token, or with a wrong one")
ok(status("POST", "/v1/other", TOKEN) == 404 and status("GET", "/v1/intake", TOKEN) == 405,
   "the lead serves POST /v1/intake only")
extra = json.dumps({"text": "x", "provenance": "owner_desktop", "channel": "vector-desktop", "ref": "vector:" + "0" * 32,
                    "received_at": "2026-12-25T00:00:00Z", "kind": "tracker_item"}).encode()
ok(status("POST", "/v1/intake", TOKEN, b"{}") == 400 and status("POST", "/v1/intake", TOKEN, extra) == 400,
   "the lead refuses a body that isn't exactly the documented five fields")
ok(not SEEN, "nothing refused reached the lead's intake")

from holo.vector import intents, shift  # noqa: E402

COMP = {"Example": ["example-co"], "Other": ["other-co"]}

# ------------------------------------------------------------------ 1. the intent
FIXTURES = [
    # (what Sir says, kind, {field: value})
    ("file a ticket for the footer links overlapping on mobile", "file_item",
     {"goal": "the footer links overlapping on mobile", "company": ""}),
    ("File a tracker item: the settings page has no search, for example-co", "file_item",
     {"goal": "the settings page has no search", "company": "Example"}),
    ("please log a bug about the clock widget drifting", "file_item", {"goal": "the clock widget drifting"}),
    ("open an issue that the dock icons blur on hidpi", "file_item", {"goal": "the dock icons blur on hidpi"}),
    ("create a new ticket to add dark mode to the installer", "file_item", {"goal": "add dark mode to the installer"}),
    ("add a ticket for other-co: tidy the readme", "file_item", {"goal": "tidy the readme", "company": "Other"}),
    ("put the wallpaper picker idea on the backlog", "file_item", {"goal": "the wallpaper picker idea"}),
    ("vector, could you file a ticket for the stale weather card", "file_item", {"goal": "the stale weather card"}),
    ("file a ticket", "clarify", {"then": "file_item"}),
    ("file a ticket for example-co and other-co: the header", "clarify", {"then": "file_item"}),
    ("file a ticket to pay the invoice", "refuse", {}),
    ("log a bug and rotate the api key", "refuse", {}),
    ("file a ticket to arm the trader", "refuse", {}),
    ("file a ticket for the token refresh bug", "file_item", {"goal": "the token refresh bug"}),   # about, not doing
    # what was already something else stays so
    ("queue a fix for the parser crash on empty input", "queue", {"goal": "a fix for the parser crash on empty input"}),
    ("open that session", "show_me", {"target": "that"}),
    ("stop GS-214", "stop_job", {"target": "GS-214"}),
    ("what's stuck?", "status", {"ask": "stuck"}),
]
for words, kind, fields in FIXTURES:
    it = intents.classify(words, companies=COMP)
    good = it.kind == kind and all(getattr(it, k) == v for k, v in fields.items())
    ok(good, f"intent: {words!r} -> {kind} {fields or ''}",
       f"got {it.kind} " + str({k: getattr(it, k) for k in ("ask", "target", "company", "goal", "then")}))
ok("file_item" in intents.KINDS, "file_item is one of the intents")
for src in ("session", "ghost", "tool"):
    it = intents.classify("file a ticket for the footer", provenance=src, companies=COMP)
    ok(it.kind == "info", f"from a {src}: a filing is information, not an order")
for words in ("did you file a ticket?", "what tickets are open?"):
    ok(intents.classify(words, companies=COMP).kind != "file_item", f"a question files nothing: {words!r}")

q = intents.classify("file a ticket", companies=COMP)
ok(q.question.count("?") == 1, "a bare filing asks one question", q.question)
a = intents.answer(q, "the lock screen clock is a minute slow", companies=COMP)
ok(a is not None and a.kind == "file_item" and a.goal == "the lock screen clock is a minute slow",
   "and the answer is the item's words", a)
ok(intents.answer(q, "never mind", companies=COMP).kind == "none", "'never mind' files nothing")
ok(intents.answer(q, "the footer", provenance="ghost", companies=COMP).kind == "info", "a ghost's answer files nothing")
q = intents.classify("file a ticket for example-co and other-co: the header", companies=COMP)
a = intents.answer(q, "other-co", companies=COMP)
ok(a is not None and a.kind == "file_item" and a.company == "Other" and a.goal == "the header",
   "two companies: the answer picks one, the item's words kept", a)

# ------------------------------------------------------------------ 2. acting on it: the lead files it


def ledger(kind="intake"):
    with open(shift.LEDGER) as f:
        return [e for e in map(json.loads, f) if e.get("kind") == kind]


r = shift.act("file a ticket for the footer links overlapping on mobile for example-co", now=1000.0)
ok(r["intent"] == "file_item" and r["company"] == "Example" and r["outcome"] == "proposing",
   "file_item: handed to the Example lead, which proposes it", r)
ok(len(SEEN) == 1 and SEEN[0]["provenance"] == "owner_desktop" and SEEN[0]["channel"] == "vector-desktop"
   and SEEN[0]["ref"].startswith("vector:"), "the lead's documented body, as owner_desktop", SEEN[:1])
ok(SEEN and SEEN[0]["text"] == "File a tracker item: the footer links overlapping on mobile",
   "the lead is told it is a tracker item, with his words for it", SEEN[:1])
ok(r["echo"] == "Filed with the Example lead as a tracker item; it waits in the intake for your label.",
   "file_item: the lead's proposal is said as a filed tracker item", r.get("echo"))
e = ledger()[-1]
ok(e["intent"] == "file_item" and e["quote"] == "the footer links overlapping on mobile" and e["company"] == "Example"
   and e["outcome"] == "proposing", "the ledger records it as a filing, his words and what came of it", e)

r2 = shift.act("File a ticket for the footer links overlapping on mobile, for example-co!", now=1030.0)
ok(r2.get("duplicate") and len(SEEN) == 1 and r2["ref"] == r["ref"], "the same filing again: nothing sent twice", r2)
r3 = shift.act("queue the footer links overlapping on mobile for example-co", now=1040.0)
ok(r3["intent"] == "queue" and not r3.get("duplicate") and len(SEEN) == 2 and r3["ref"] != r["ref"]
   and SEEN[-1]["text"] == "the footer links overlapping on mobile",
   "a queue of the same words is its own request, sent as before", r3)

r = shift.act("file a ticket", now=2000.0)
ok(r["intent"] == "clarify" and len(SEEN) == 2, "a bare filing: one question, nothing sent", r)
r = shift.act("the about page has a typo, for example-co", now=2001.0)
ok(r["intent"] == "file_item" and len(SEEN) == 3 and SEEN[-1]["text"] == "File a tracker item: the about page has a typo",
   "its answer is filed", r)

r = shift.act("file a ticket for the header", now=3000.0)
ok(r["intent"] == "clarify" and "Which company" in r["asked"], "no company named, two known: which?", r)
r = shift.act("other-co", now=3001.0)
ok(r["intent"] == "file_item" and r["outcome"] == "not_sent" and "BRODEC" in r["echo"] and len(SEEN) == 3,
   "a company whose lead this desk can't reach: saved, and he says where to file it", r)

n = len(SEEN)
for words in ("file a ticket to pay the invoice for example-co", "log a bug and rotate the api key for example-co"):
    r = shift.act(words, now=4000.0)
    ok(r["intent"] == "refuse" and len(SEEN) == n, f"refused, nothing sent: {words!r}", r)
r = shift.act("file a ticket for the clock for example-co", now=5000.0, switched_off=True)
ok("refused" in r and len(SEEN) == n, "switched off: nothing is filed", r)
r = shift.act("file a ticket for the clock for example-co", provenance="session", now=5001.0)
ok(r["intent"] == "info" and len(SEEN) == n, "another session's filing: information, nothing sent", r)
r = shift.asked()
ok(r["asked"][0].get("intent") in ("file_item", "queue") and any(x.get("intent") == "file_item" for x in r["asked"]),
   "'what did I ask for?' names the filings", r["asked"][:2])

SERVER.shutdown()
print("all passed" if not BAD[0] else f"{BAD[0]} failed")
sys.exit(1 if BAD[0] else 0)
