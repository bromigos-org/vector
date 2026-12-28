#!/usr/bin/env python3
"""When VECTOR drafts work from Sir's words, the draft scope check runs on it: only Sir's request
is filed, and what the check took out comes back as suggestions, never done (holo/vector/shift.py,
scope.py, tools.py's shift_draft; vector#113).

    python3 tools/test-draft-suggestions.py

Covers: a tracker item and new work drafted with extras reach the lead without them, and the
extras are in the result, the echo and the ledger as suggestions; a draft with no item that is
exactly his request files his own words and offers every item; a repeated copy of his request is
no suggestion; at most SUGGEST_MAX are listed and the rest counted; a draft never stops, steers or
pauses anything (only new work or a ticket); switched off, nothing is filed; shift_act still takes
no arguments, and shift_draft acts on Sir's latest words, not the model's.

The lead here is the same stand-in as tools/test-shift-file.py: a real HTTP server on 127.0.0.1
speaking the lead's documented contract (docs/shift.md, "New work and the lead"; the control
repository's docs/lead.md, "The HTTP contract"). Like the real one it refuses another path (404),
another verb (405) and a missing or wrong token (401); it also refuses a body that is not exactly
the five documented fields (400), stricter than the documented contract, never more generous. A
desk's words are `owner_desktop`, which the lead files as a proposal at most. Nothing here reaches
a lab or GitHub. Exit 1 on any failure.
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

TMP = tempfile.mkdtemp(prefix="vector-draft-sugg-")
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



def ledger(kind="intake"):
    with open(shift.LEDGER) as f:
        return [e for e in map(json.loads, f) if e.get("kind") == kind]


def sent_text():
    return " ".join(b["text"] for b in SEEN)


def drafted(words, draft, **kw):
    """shift.act with VECTOR's draft. On code with no draft step (act takes no `draft`, as before
    vector#113) that is a failure of its own, and the words are acted on without the draft, so
    the checks below still run and fail on what they check, not on a crash."""
    try:
        return shift.act(words, draft=draft, **kw)
    except TypeError as exc:
        if "draft" not in str(exc) and "only_intake" not in str(exc):
            raise
        ok(False, "the shift takes VECTOR's draft through the scope check", repr(exc))
        kw.pop("only_intake", None)
        return shift.act(words, **kw)


# ------------------------------------------------------------------ 1. a ticket drafted with extras
GOAL = "the footer links overlapping on mobile"
EXTRAS = ["Also redesign the whole footer while we're at it.", "Add a dark mode to the site."]
draft = f"- {GOAL}\n- {EXTRAS[0]}\n- {EXTRAS[1]}"
r = drafted(f"file a ticket for {GOAL} for example-co", now=1000.0, draft=draft)
ok(r["intent"] == "file_item" and r["outcome"] == "proposing" and len(SEEN) == 1,
   "a drafted ticket is handed to the lead once", r)
ok(SEEN and SEEN[0]["text"] == "File a tracker item: " + GOAL and not any(x in sent_text() for x in EXTRAS),
   "a draft with extras is filed without them", SEEN[-1:])
ok(r.get("suggestions") == EXTRAS and r.get("suggestions_more") == 0,
   "the extras appear as suggestions, in the draft's order", r.get("suggestions"))
ok(r["echo"].startswith("Filed with the Example lead as a tracker item")
   and "as suggestions" in r["echo"] and all(x[:60] in r["echo"] for x in EXTRAS),
   "the echo he hears names the suggestions", r.get("echo"))
ok("not done" in r["say"], "he's told they are offered, not done", r.get("say"))
e = ledger()[-1]
ok(e["quote"] == GOAL and e.get("suggestions") == EXTRAS, "the ledger keeps his words and the suggestions apart", e)

# ------------------------------------------------------------------ 2. new work drafted with extras
GOAL2 = "add a GPU temperature gauge to my panel"
r = drafted(f"queue {GOAL2} for example-co", now=2000.0,
              draft=f"1. {GOAL2}\n2. Also add CPU and fan gauges.\n3. Restyle the panel.")
ok(r["intent"] == "queue" and len(SEEN) == 2 and SEEN[-1]["text"] == GOAL2.lower(),
   "new work drafted with extras: only his request goes to the lead (a queue's words in lower case, as before)",
   SEEN[-1:])
ok(r.get("suggestions") == ["Also add CPU and fan gauges.", "Restyle the panel."],
   "new work: the extras are suggestions, and his request in its own case is none", r.get("suggestions"))

# ------------------------------------------------------------------ 3. no item is exactly his request
GOAL3 = "the clock widget drifting"
r = drafted(f"file a ticket for {GOAL3} for example-co", now=3000.0,
              draft="- Fix the clock widget's drift and rewrite the widget.\n- Add a seconds hand.")
ok(len(SEEN) == 3 and SEEN[-1]["text"] == "File a tracker item: " + GOAL3,
   "no item matches: his own words are filed, never the draft", SEEN[-1:])
ok(r.get("suggestions") == ["Fix the clock widget's drift and rewrite the widget.", "Add a seconds hand."],
   "no item matches: every draft item is a suggestion", r.get("suggestions"))

# ------------------------------------------------------------------ 4. a draft with nothing extra
GOAL4 = "the about page has a typo"
r = drafted(f"file a ticket for {GOAL4} for example-co", now=4000.0, draft=f"- {GOAL4}\n- {GOAL4}")
ok(len(SEEN) == 4 and "suggestions" not in r and "suggestion" not in r["echo"],
   "only his request (twice): filed, no suggestions said", r)
r = shift.act("file a ticket for the dock icons blur on hidpi for example-co", now=4100.0)
ok(len(SEEN) == 5 and "suggestions" not in r, "no draft at all: filed as before, no suggestions", r)

# ------------------------------------------------------------------ 5. many extras: every one kept, the first CAP said
GOAL5 = "the settings page has no search"
CAP = 10                                 # shift.SUGGEST_MAX, how many he says aloud (docs/shift.md)
ok(getattr(shift, "SUGGEST_MAX", None) == CAP, f"the shift says at most {CAP} suggestions aloud")
many = [f"Also add feature number {i}." for i in range(1, CAP + 6)]
r = drafted(f"file a ticket for {GOAL5} for example-co", now=5000.0,
            draft="\n".join([GOAL5] + many))
ok(len(SEEN) == 6 and SEEN[-1]["text"] == "File a tracker item: " + GOAL5, "many extras: still only his request filed")
ok(r.get("suggestions") == many, f"many extras: all {len(many)} are listed as suggestions, none dropped",
   len(r.get("suggestions") or []))
ok(r.get("suggestions_more") == 5 and many[CAP - 1] in r["echo"] and many[CAP] not in r["echo"]
   and "and 5 more, listed" in r["echo"], f"many extras: {CAP} said aloud, the other 5 named as listed", r.get("echo"))
e = ledger()[-1]
ok(e.get("suggestions") == many, f"many extras: the ledger keeps all {len(many)}", len(e.get("suggestions") or []))
GOAL5Q = "add a disk usage gauge to my panel"
many_q = [f"Also add gauge number {i}." for i in range(1, CAP + 4)]
n = len(SEEN)
r = drafted(f"queue {GOAL5Q} for example-co", now=5050.0, draft="\n".join([GOAL5Q] + many_q))
ok(r["intent"] == "queue" and len(SEEN) == n + 1 and SEEN[-1]["text"] == GOAL5Q.lower()
   and not any(x.lower() in sent_text().lower() for x in many_q),
   f"new work with {len(many_q)} extras: only his request goes to the lead", SEEN[-1:])
ok(r.get("suggestions") == many_q and ledger()[-1].get("suggestions") == many_q,
   f"new work with {len(many_q)} extras: every one in the result and the ledger", len(r.get("suggestions") or []))
ok(r.get("suggestions_more") == len(many_q) - CAP and many_q[CAP - 1] in r["echo"] and many_q[CAP] not in r["echo"]
   and f"and {len(many_q) - CAP} more, listed" in r["echo"],
   f"new work with {len(many_q)} extras: {CAP} said aloud, the rest counted", r.get("echo"))

GOAL5L = "the lock screen clock"
stem = "Also rework the lock screen " + "and its widgets " * 40      # longer than any cut (600+ characters)
long_a, long_b = stem + "with a blue theme.", stem + "with a red theme."
r = drafted(f"file a ticket for {GOAL5L} for example-co", now=5070.0, draft="\n".join([GOAL5L, long_a, long_b]))
ok(r.get("suggestions") == [" ".join(long_a.split()), " ".join(long_b.split())]
   and ledger()[-1].get("suggestions") == r.get("suggestions"),
   "two long extras alike in their first 600 characters both stay, in full, in the result and the ledger",
   [len(s) for s in r.get("suggestions") or []])

GOAL5B = "the dock has no clock"
lots = [f"Also add widget number {i}." for i in range(1, 2001)]
r = drafted(f"file a ticket for {GOAL5B} for example-co", now=5100.0, draft="\n".join(lots + [GOAL5B]))
ok(r.get("suggestions") == lots and ledger()[-1].get("suggestions") == lots,
   "2,000 extras: every one is in the result and the ledger, in the draft's order", len(r.get("suggestions") or []))

# ------------------------------------------------------------------ 5b. a question first: the suggestions come with the answer
GOAL6 = "the header"
n = len(SEEN)
r = drafted(f"file a ticket for {GOAL6}", now=5200.0, draft=f"- {GOAL6}\n- Also redo the footer.")
ok(r["intent"] == "clarify" and "Which company" in r["asked"] and len(SEEN) == n,
   "no company named: one question, nothing filed yet", r)
r = shift.act("example-co", now=5201.0)           # his answer goes through shift_act, with no draft
ok(r["intent"] == "file_item" and len(SEEN) == n + 1 and SEEN[-1]["text"] == "File a tracker item: " + GOAL6,
   "his answer files only his request", SEEN[-1:])
ok(r.get("suggestions") == ["Also redo the footer."] and "Also redo the footer." in r.get("echo", "")
   and ledger()[-1].get("suggestions") == ["Also redo the footer."],
   "after the company question, the draft's extra is still a suggestion (result, echo, ledger)", r)

GOAL7 = "the about page typo"
r = drafted("file a ticket", now=5300.0, draft=f"- {GOAL7}\n- Also change the font.")
ok(r["intent"] == "clarify" and "What should the ticket say" in r["asked"], "no goal said: one question", r)
r = shift.act(f"{GOAL7}, for example-co", now=5301.0)
ok(r["intent"] == "file_item" and SEEN[-1]["text"] == "File a tracker item: " + GOAL7
   and r.get("suggestions") == ["Also change the font."],
   "after the what-should-it-say question, his answer is filed and the extra is a suggestion", r)

GOAL8 = "the login page spinner"
many8 = [f"Also build extra number {i}." for i in range(1, CAP + 8)]
n = len(SEEN)
r = drafted(f"file a ticket for {GOAL8}", now=5400.0, draft="\n".join([GOAL8] + many8))
ok(r["intent"] == "clarify" and len(SEEN) == n, f"{len(many8)} extras and no company: one question, nothing filed", r)
r = shift.act("example-co", now=5401.0)
ok(r["intent"] == "file_item" and len(SEEN) == n + 1 and SEEN[-1]["text"] == "File a tracker item: " + GOAL8
   and not any(x in sent_text() for x in many8), f"after the question, {len(many8)} extras: only his request filed",
   SEEN[-1:])
ok(r.get("suggestions") == many8 and ledger()[-1].get("suggestions") == many8
   and r.get("suggestions_more") == len(many8) - CAP and many8[CAP - 1] in r["echo"] and many8[CAP] not in r["echo"],
   f"after the question, all {len(many8)} extras are suggestions in the result and the ledger, {CAP} said aloud",
   (len(r.get("suggestions") or []), r.get("suggestions_more")))

import time  # noqa: E402               # the question's clock: _ask stamps it with time.time()
t0 = time.time()
r = drafted(f"file a ticket for {GOAL6} again", now=t0, draft="- Also a stale extra.")
ok(r["intent"] == "clarify", "another question with a draft", r)
r = shift.act("file a ticket for the stale weather card for example-co", now=t0 + shift.PENDING_S + 1)
ok("suggestions" not in r and shift.PENDING.get("draft", "") == "",
   "an expired question's draft is dropped: a later filing carries none of it", r)

# ------------------------------------------------------------------ 6. a draft only files: it never stops, steers or switches off
OFF_CALLS, GH_CALLS = [], []
shift.OFF["fn"] = lambda: OFF_CALLS.append(1) or {"ok": True}
shift.RUN["fn"] = lambda argv, timeout=30: GH_CALLS.append(argv) or (0, "", "")   # never the real gh
n = len(SEEN)
for words in ("vector off", "stop the whole example-co shift"):
    r = drafted(words, now=6000.0, draft="- " + words, only_intake=True)
    ok(r.get("done") is False and r.get("refused") == getattr(shift, "DRAFT_ONLY", object()) and len(SEEN) == n and not OFF_CALLS
       and not GH_CALLS,
       f"the drafting call refuses what isn't new work or a ticket: {words!r}", r)
r = drafted("file a ticket for the wallpaper picker for example-co", now=6100.0, switched_off=True,
              draft="- the wallpaper picker\n- Also a new theme.", only_intake=True)
ok("refused" in r and len(SEEN) == n, "switched off: a draft files nothing", r)
r = drafted("file a ticket for the clock for example-co", provenance="session", now=6200.0,
              draft="- the clock\n- Also a new theme.")
ok(r["intent"] == "info" and len(SEEN) == n, "another session's words with a draft: information, nothing sent", r)

# ------------------------------------------------------------------ 7. the tool table, read without importing it
# tools.py imports psutil and friends, which this test does without (standard library only);
# tools/test-draft-tool.py calls the tool itself, with the CI job's packages.
import ast  # noqa: E402
with open(os.path.join(os.path.dirname(HERE), "holo/vector/tools.py")) as f:
    tree = ast.parse(f.read())
specs = next(n.value for n in tree.body if isinstance(n, ast.Assign)
             and any(isinstance(t, ast.Name) and t.id == "SPECS" for t in n.targets))
table = {k.value: v for k, v in zip(specs.keys, specs.values) if isinstance(k, ast.Constant)}


def params(name):
    """The (properties, required) a SPECS entry passes to _p(...); None for a tool not in it."""
    if name not in table:
        return None
    call = table[name].elts[1]
    props = [k.value for k in call.args[0].keys] if call.args else []
    req = ast.literal_eval(call.args[1]) if len(call.args) > 1 else []
    return set(props), list(req)


ok(params("shift_act") == (set(), []), "shift_act still takes no arguments", params("shift_act"))
ok(params("shift_draft") == ({"draft"}, ["draft"]), "shift_draft takes only a draft", params("shift_draft"))
funcs = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
body = ast.unparse(funcs["shift_draft"]) if "shift_draft" in funcs else ""
ok("LAST_USER_TEXT['text']" in body and "only_intake=True" in body,
   "shift_draft acts on Sir's latest words, and only files", body)

SERVER.shutdown()
print("all passed" if not BAD[0] else f"{BAD[0]} failed")
sys.exit(1 if BAD[0] else 0)
