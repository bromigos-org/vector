#!/usr/bin/env python3
"""VECTOR hands work to the lead without making Sir wait for it (holo/vector/shift.py, vector#96).

    python3 tools/test-shift-lead-async.py

A simulated message from Sir ("queue ... for example-co") goes to a lead that takes LEAD_DELAY
seconds to answer. Covers: the acknowledgment comes back within 1 second, before the lead has
answered, and promises nothing; the lead's final outcome arrives later, in the ledger, through
the speaker and once on Sir's next shift turn; the same words again while the lead is still
reading are not sent twice; a lead that never answers is said as no answer, later; and a lead
that answers quickly is still said in the same turn, as before.

The lead here is a real HTTP server on 127.0.0.1 speaking the lead's documented contract (the
control repository's docs/lead.md, "The HTTP contract", as tools/test-shift.py's lead does):
POST /v1/intake with the bearer token, JSON {"outcome", "line", "intake_id"}. Like the real
one it refuses another path (404), another verb (405) and a wrong or missing token (401), and
the test checks those refusals first. The request goes through shift._lead_post, the real
client, untouched. Nothing here reaches a lab. Exit 1 on any failure.
"""
import http.server
import json
import os
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

TMP = tempfile.mkdtemp(prefix="vector-lead-async-")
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
LEAD_DELAY = [3.0]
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
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        SEEN.append({"at": time.monotonic(), "body": body})
        if "never answers" in body["text"]:
            time.sleep(30)             # past the client's own timeout (shift.LEAD_TIMEOUT)
            return
        time.sleep(LEAD_DELAY[0])
        self._send(200, {"outcome": "starting", "line": "Starting: tidy the setup guide. Done means: it builds.",
                         "intake_id": "ab" * 16, "earlier": []})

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
""")


def status(method, path, token=None):
    req = urllib.request.Request(URL + path, data=b"{}" if method == "POST" else None, method=method,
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
ok(not SEEN, "nothing refused reached the lead's intake")

from holo.vector import shift  # noqa: E402

SPOKEN = []
shift.SPEAK["fn"] = lambda text: SPOKEN.append((time.monotonic(), text))


def ledger(kind):
    with open(shift.LEDGER) as f:
        return [e for e in map(json.loads, f) if e.get("kind") == kind]


def wait_for(cond, limit):
    end = time.monotonic() + limit
    while time.monotonic() < end and not cond():
        time.sleep(0.05)
    return cond()


# ------------------------------------------------------------------ 1. a slow lead: acknowledged now, answered later
t0 = time.monotonic()
r = shift.act("queue a docs pass on the setup guide for example-co")
took = time.monotonic() - t0
ok(took < 1.0, "the acknowledgment came back within 1 second", f"{took:.2f}s")
ok(r["intent"] == "queue" and r["outcome"] == "sent" and r.get("pending") is True,
   "the acknowledgment says sent, still pending", r)
ok("tell you what it decides" in r["echo"] and "start" not in r["echo"].lower().split(";")[0],
   "it promises nothing the lead hasn't said", r["echo"])
ok(len(SEEN) == 1 and SEEN[0]["body"]["text"] == "a docs pass on the setup guide"
   and SEEN[0]["body"]["provenance"] == "owner_desktop", "the request reached the lead, as owner_desktop", SEEN)
ok(not SPOKEN and not ledger("intake_result"), "the final result had not arrived when he was answered")
led = ledger("intake")
ok(len(led) == 1 and led[0]["outcome"] == "sent" and led[0]["ref"] == r["ref"], "the ledger has the request as sent", led)

r2 = shift.act("queue a docs pass on the setup guide for example-co")
ok(r2.get("duplicate") and len(SEEN) == 1 and r2["receipt"]["outcome"] == "sent",
   "the same words while the lead is still reading: not sent twice", r2)

ok(wait_for(lambda: SPOKEN, LEAD_DELAY[0] + 5), "the lead's final result arrived later")
gap = SPOKEN[0][0] - t0 if SPOKEN else 0
ok(gap >= LEAD_DELAY[0] - 0.2, "... after the lead's answer, seconds after the acknowledgment", f"{gap:.2f}s")
ok(SPOKEN and SPOKEN[0][1] == "About your request: Handed to the Example lead to start: a docs pass on the setup guide.",
   "it is said in his words: what the lead decided", SPOKEN)
res = ledger("intake_result")
ok(len(res) == 1 and res[0]["ref"] == r["ref"] and res[0]["outcome"] == "starting" and res[0]["intake_id"] == "ab" * 16,
   "the ledger keeps the lead's outcome under the request's ref", res)
got = shift.asked()["asked"][0]
ok(got["outcome"] == "starting" and got["line"].startswith("Starting:"), "'what did I ask for?' shows the final outcome", got)
r3 = shift.act("queue a docs pass on the setup guide for example-co")
ok(r3.get("duplicate") and r3["receipt"]["outcome"] == "starting" and len(SEEN) == 1,
   "asked again: the lead's final receipt, still sent once", r3)
late = r3.get("lead_answers") or []
ok(len(late) == 1 and late[0]["outcome"] == "starting" and late[0]["spoken"] is True and not r3["say"].startswith("First"),
   "his next shift turn carries the answer once; already spoken, so not said again", r3)
r4 = shift.act("queue a docs pass on the setup guide for example-co")
ok("lead_answers" not in r4, "... and only once", r4)

# ------------------------------------------------------------------ 2. no speaker: said on his next turn
shift.SPEAK["fn"] = lambda text: (_ for _ in ()).throw(RuntimeError("no speaker"))
LEAD_DELAY[0] = 1.5
r = shift.act("queue a changelog tidy for example-co")
ok(r["outcome"] == "sent", "a second slow request: acknowledged", r)
ok(wait_for(lambda: len(ledger("intake_result")) == 2, 6), "its answer arrived later")
r = shift.act("queue a footer link check for example-co")
ok(r["say"].startswith("First say: About your request: Handed to the Example lead to start: a changelog tidy."),
   "a speaker that failed: the answer is said first on his next turn", r["say"])
ok(wait_for(lambda: len(ledger("intake_result")) == 3, 6), "the footer request's own answer arrived later too")
shift.take_arrived()

# ------------------------------------------------------------------ 3. a lead that never answers
shift.SPEAK["fn"] = lambda text: SPOKEN.append((time.monotonic(), text))
n = len(SPOKEN)
r = shift.act("queue a job that never answers for example-co")
ok(r["outcome"] == "sent", "a lead that hangs: acknowledged at once", r)
ok(wait_for(lambda: len(SPOKEN) > n, shift.LEAD_TIMEOUT + 5), "then said as no answer, when the client gives up")
ok(len(SPOKEN) == n + 1, "said once", SPOKEN[n:])
ok(len(SPOKEN) > n and "didn't answer" in SPOKEN[-1][1] and ledger("intake_result")[-1]["outcome"] == "no_answer",
   "no answer: nothing claimed", SPOKEN[-1:])

# ------------------------------------------------------------------ 4. a quick lead: in the same turn, as before
LEAD_DELAY[0] = 0.0
n = len(SPOKEN)
r = shift.act("queue a spelling pass on the readme for example-co")
ok(r["outcome"] == "starting" and "pending" not in r and r["echo"].startswith("Handed to the Example lead to start"),
   "a lead that answers at once: said in the same turn", r)
time.sleep(0.3)
ok(len(SPOKEN) == n, "... and not said a second time later")

print("all passed" if not BAD[0] else f"{BAD[0]} failed")
sys.exit(1 if BAD[0] else 0)
