#!/usr/bin/env python3
"""VECTOR runs the shift (holo/vector/intents.py, shift.py, toollog.py, guard.py's ghosts rule).

    python3 tools/test-shift.py            (CI runs it; --transcript prints each exchange)

Covers: the intent fixtures (status, queue, steer, pause, stop job, stop company, VECTOR off,
did you call, one clarifying question, refusals, words from another session); shift answers
from the session store and from the status feed, each task cited; the controls through the
documented paths (the start label off, AGENTS_ENABLED false, BRODEC's signed stop, the
emergency switch), each with its short echo; a request handed to the lead once, however often
it is delivered, as owner_desktop and never owner_verified, with no redirect followed; money,
secrets and arming refused before anything is sent; "did you call X?" from the log alone; and
his terminal reading `bromigos ghosts` and nothing more; the ghosts' requests read aloud (reserved ones
to the phone, a stale copy's age) and never answered. Stubs stand in for `bromigos ghosts`,
`bromigos lab`, gh and the lead, so nothing here reaches a lab or GitHub. Exit 1 on any failure.
"""
import http.server
import json
import os
import stat
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
FIX = os.path.join(HERE, "fixtures", "shift")
sys.path.insert(0, REPO)
TRANSCRIPT = "--transcript" in sys.argv

TMP = tempfile.mkdtemp(prefix="vector-shift-test-")
os.environ.update(HOME=TMP, XDG_RUNTIME_DIR=TMP, XDG_CONFIG_HOME=os.path.join(TMP, ".config"),
                  XDG_STATE_HOME=os.path.join(TMP, ".local/state"))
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


def said(sir, res):
    """One exchange, as the transcript shows it."""
    if TRANSCRIPT:
        line = res.get("echo") or res.get("asked") or res.get("refused") or " / ".join(res.get("lines") or []) \
            or res.get("say", "")
        print(f"      Sir: {sir}\n      VECTOR ({res.get('intent')}): {line}")


# ------------------------------------------------------------------ stubs: the store's client and bromigos lab
CALLS = os.path.join(TMP, "calls.jsonl")
MODE = os.path.join(TMP, "store-mode")       # ok | down (exit 4, nothing cached) | missing
for name, body in (("bromigos-ghosts", f"""
import json, os, sys
a = sys.argv[1:]
open({CALLS!r}, "a").write(json.dumps({{"bin": "ghosts", "argv": a}}) + "\\n")
mode = open({MODE!r}).read().strip()
if mode == "down":
    sys.exit(4)
if a[:1] in (["requests"], ["inbox"]):
    doc = json.load(open(os.path.join({FIX!r}, a[0] + ".json")))
    if mode == "stale":
        doc.update(stale=True, cached_age_s=600, unreachable="error 503")
        print(json.dumps(doc))
        sys.exit(4)
    print(json.dumps(doc))
    sys.exit(0)
doc = json.load(open({os.path.join(FIX, 'ghosts.json')!r}))
if a[:1] == ["show"]:
    s = [x for t in doc["tenants"] for x in t["sessions"] if x["session_id"] == a[1]][0]
    s["events"] = [{{"seq": i, "type": t, "occurred_at": "2026-11-28T11:3%d:00Z" % i}}
                   for i, t in enumerate(["session.opened", "intake.received", "ticket.filed", "attempt.started"], 1)]
    print(json.dumps(s))
else:
    print(json.dumps(doc))
"""), ("bromigos-lab", f"""
import json, sys
a = sys.argv[1:]
open({CALLS!r}, "a").write(json.dumps({{"bin": "lab", "argv": a}}) + "\\n")
if a == ["tasks", "--json"]:
    print(open({os.path.join(FIX, 'feed.json')!r}).read())
else:
    sys.exit(2)
""")):
    p = os.path.join(TMP, name)
    with open(p, "w") as f:
        f.write("#!" + sys.executable + "\n" + body)
    os.chmod(p, os.stat(p).st_mode | stat.S_IEXEC)
os.environ.update(BROMIGOS_GHOSTS_BIN=os.path.join(TMP, "bromigos-ghosts"), BROMIGOS_LAB_BIN=os.path.join(TMP, "bromigos-lab"))


def store(mode):
    with open(MODE, "w") as f:
        f.write(mode)


def calls():
    with open(CALLS) as f:
        return [json.loads(x) for x in f]


TOML = os.path.join(TMP, ".config/bromigos/vector/vector.toml")


def config(extra=""):
    with open(TOML, "w") as f:
        f.write(f"""[shift]
{extra}
[shift.companies.Example]
aliases = ["example-co", "example"]
control_repo = "my-org/agents"
lead_url = "http://127.0.0.1:{LEAD_PORT}"
lead_token_file = "{os.path.join(TMP, 'lead-token')}"

[shift.companies.Other]
aliases = ["other-co"]
control_repo = "other-org/agents"
""")


# a fake lead, speaking its documented contract (agents docs/lead.md, "The HTTP contract")
LEAD_SEEN = []


class Lead(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        LEAD_SEEN.append({"path": self.path, "auth": self.headers.get("Authorization"), "body": body})
        if "redirect" in body["text"]:
            self.send_response(307)
            self.send_header("Location", "http://127.0.0.1:9/elsewhere")
            self.end_headers()
            return
        out = {"outcome": "starting", "line": "Starting: fix the parser on empty input. Done means: its test passes.",
               "intake_id": "ab" * 16, "earlier": []}
        raw = json.dumps(out).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *a):
        pass


SERVER = http.server.HTTPServer(("127.0.0.1", 0), Lead)
LEAD_PORT = SERVER.server_address[1]
threading.Thread(target=SERVER.serve_forever, daemon=True).start()
with open(os.path.join(TMP, "lead-token"), "w") as f:
    f.write("t" * 40)
config()

from holo.vector import intents, shift, toollog  # noqa: E402

# ------------------------------------------------------------------ 1. intent fixtures
COMP = {"Example": ["example-co", "example"], "Other": ["other-co"]}
FIXTURES = [
    # (what Sir says, kind, {field: value})
    ("What are the ghosts doing?", "status", {"ask": "doing"}),
    ("how's the shift", "status", {"ask": "doing"}),
    ("what's stuck?", "status", {"ask": "stuck"}),
    ("anything stuck", "status", {"ask": "stuck"}),
    ("What needs me?", "status", {"ask": "needs_me"}),
    ("is anything waiting on me", "status", {"ask": "needs_me"}),
    ("queue a fix for the parser crash on empty input", "queue", {"goal": "a fix for the parser crash on empty input",
                                                                "target": ""}),
    ("have the ghosts fix the footer links for example-co", "queue", {"goal": "fix the footer links", "company": "Example"}),
    ("queue for other-co: tidy the readme", "queue", {"goal": "tidy the readme", "company": "Other"}),
    ("after this, also update the docs", "queue", {"target": "that", "goal": "update the docs"}),
    ("steer GS-214 to keep the old logo", "steer", {"target": "GS-214", "goal": "keep the old logo"}),
    ("tell the footer ghost to stop using red", "steer", {"hint": "footer", "goal": "stop using red"}),
    ("pause GS-214", "pause", {"target": "GS-214"}),
    ("pause the csv export job", "pause", {"hint": "csv export"}),
    ("stop GS-214", "stop_job", {"target": "GS-214"}),
    ("cancel app#41", "stop_job", {"target": "app#41"}),
    ("stop the csv export job", "stop_job", {"hint": "csv export"}),
    ("stop the whole shift", "stop_company", {"company": ""}),
    ("stop all the ghosts for example-co", "stop_company", {"company": "Example"}),
    ("stop other-co", "stop_company", {"company": "Other"}),
    ("vector off", "vector_off", {}),
    ("switch yourself off", "vector_off", {}),
    ("did you call the terminal?", "did_you_call", {"tool": "terminal"}),
    ("Did you run gh?", "did_you_call", {"tool": "gh"}),
    ("what tools did you use", "did_you_call", {"tool": ""}),
    ("stop", "clarify", {"then": "stop"}),
    ("stop it", "clarify", {"then": "stop"}),
    ("stop everything", "clarify", {"then": "stop_everything"}),
    ("pause the shift", "clarify", {"then": "stop_company"}),
    ("stop the example and other-co shift", "clarify", {"then": "stop_company"}),
    ("queue a fix for example-co and other-co", "clarify", {"then": "queue"}),
    ("queue a job to pay the invoice", "refuse", {}),
    ("have a ghost rotate the api key", "refuse", {}),
    ("have the ghosts transfer funds to savings", "refuse", {}),
    ("arm the trader", "refuse", {}),
    ("go live with the bot", "refuse", {}),
    ("steer GS-214 to read the password file", "refuse", {}),
    ("stop the job about the API key", "stop_job", {"hint": "api key"}),        # a stop is never refused
    ("have the ghosts fix the token refresh bug", "queue", {"goal": "fix the token refresh bug"}),   # about, not doing
    ("queue a fix for the payment page layout", "queue", {"goal": "a fix for the payment page layout"}),
    ("queue a job to buy more storage", "refuse", {}),
    ("have a ghost show me the vault token", "refuse", {}),
    ("have the ghosts log in to the bank as me", "refuse", {}),
    ("show me GS-214", "show_me", {"target": "GS-214"}),
    ("open that session", "show_me", {"target": "that"}),
    ("pull up the csv export job", "show_me", {"hint": "csv export"}),
    ("put it on my screen", "show_me", {"target": "that"}),
    ("stop talking", "none", {}),
    ("what's the weather like", "none", {}),
    ("tell me what's running", "status", {"ask": "doing"}),
]
for words, kind, fields in FIXTURES:
    it = intents.classify(words, companies=COMP)
    good = it.kind == kind and all(getattr(it, k) == v for k, v in fields.items())
    ok(good, f"intent: {words!r} -> {kind} {fields or ''}",
       f"got {it.kind} " + str({k: getattr(it, k) for k in ("ask", "target", "hint", "company", "goal", "tool", "then")}))
for words in ("show me what's stuck", "show me the vault token", "show me the money", "open the pod bay doors"):
    ok(intents.classify(words, companies=COMP).kind != "show_me", f"not a session to show: {words!r}")
ok(all(intents.classify(w, companies=COMP).question.count("?") == 1 for w, k, _ in FIXTURES if k == "clarify"),
   "every clarification is one question")
for src in ("session", "ghost", "tool", "guest"):
    for words in ("stop the whole shift", "queue a fix for the parser", "vector off", "stop GS-214", "yes"):
        it = intents.classify(words, provenance=src, companies=COMP)
        ok(it.kind == "info" and "information" in it.why, f"from a {src}: {words!r} is information, not an order")

# ------------------------------------------------------------------ 2. status, from the store and the feed
store("ok")
r = shift.status("doing")
ok(r["source"] == "store" and r["cite"] == [shift.find(shift.read()["rows"], "GS-214")["session_id"],
                                            shift.find(shift.read()["rows"], "GS-216")["session_id"]],
   "store: doing lists the working sessions, by session id", r.get("cite"))
ok(all(line.endswith(f"[{c}]") for line, c in zip(r["lines"], r["cite"])), "every line cites its session")
ok(r["lines"][0].startswith("GS-214: Writing · Add CSV export"), "a line is the session's own words", r["lines"][:1])
r = shift.status("stuck")
ok(len(r["cite"]) == 1 and r["cite"][0].startswith("ses_") and "Stuck" in r["lines"][0], "store: stuck", r)
r = shift.status("needs_me")
ok([x["short"] for x in r["rows"]] == ["GS-215"], "store: what needs him", r.get("rows"))
store("down")
r = shift.status("doing")
ok(r["source"] == "feed" and "status feed" in r["say"], "store down: the status feed answers, and says so")
ok(r["cite"] == ["feed:my-org/app#57", "feed:my-org/app#49", "feed:my-org/site#14"], "feed: cited by task", r["cite"])
r = shift.status("stuck")
ok(set(r["cite"]) >= {"feed:my-org/app#41", "feed:my-org/site#9"}, "feed: stuck and blocked", r["cite"])
r = shift.status("needs_me")
ok(r["cite"][:2] == ["feed:my-org/app#41", "feed:my-org/site#9"] and r.get("proposed"),
   "feed: needs him, and what waits for his label", r)
ok(shift.status("doing", shift={"source": "store", "rows": [], "companies": [], "stale": False})["none"]
   == "No ghost is working right now.", "nothing working says so")
os.environ["BROMIGOS_LAB_BIN"] = os.path.join(TMP, "nope")
r = shift.status("doing")
ok("error" in r and "Don't guess" in r["say"], "neither source: he says he can't see it, never guesses", r)
os.environ["BROMIGOS_LAB_BIN"] = os.path.join(TMP, "bromigos-lab")
store("ok")
r = shift.session("GS-214")
ok(r["cite"].startswith("ses_") and [e["type"] for e in r["events"]][-1] == "attempt.started"
   and r["can"]["steer"]["state"] == "unavailable", "session: its events and what it can do", r)

# ------------------------------------------------------------------ 3. controls, each with its echo
GH_SEEN = []
shift.GH["fn"] = lambda argv: (GH_SEEN.append(argv) or (0, "", ""))
OFF_SEEN = []
shift.OFF["fn"] = lambda: (OFF_SEEN.append(1) or {"ok": True, "switch": "off"})


def act(words, **kw):
    r = shift.act(words, **kw)
    said(words, r)
    return r


print("  transcript: the store answers" if TRANSCRIPT else "", end="\n" if TRANSCRIPT else "")
r = act("what are the ghosts doing?")
ok(r["intent"] == "status" and len(r["cite"]) == 2, "status through act")
n = len(GH_SEEN)
from holo.vector import events  # noqa: E402
r = act("show me GS-214")
shown = [json.loads(line) for line in open(events.PATH)] if os.path.exists(events.PATH) else []
ok(r["intent"] == "show_me" and r["done"] and r["echo"] == "Opening GS-214 on your screen." and len(GH_SEEN) == n,
   "show me: it opens the session and changes nothing on the shift", r)
ok(any(e.get("type") == "shift.show" and e.get("ref") == r["cite"] for e in shown), "show me: the screens follow the shift.show event")
r = act("show me GS-999")
ok(r["intent"] == "clarify" and "GS-999" in r["asked"], "show me a session that isn't there: one question", r)
act("no")
r = shift.act("show me GS-214", switched_off=True)
ok(r["intent"] == "show_me" and r["done"], "show me works while he's switched off: it only reads", r)
r = act("stop GS-214")
ok(r["done"] and GH_SEEN[-1] == ["issue", "edit", "57", "-R", "my-org/app", "--remove-label", "agent-ready"],
   "stop a fleet job: its start label comes off", GH_SEEN[-1:])
ok(r["echo"] == "Stopping GS-214: start label off. The run in progress isn't cut short.", "the stop's echo", r)
n = len(GH_SEEN)
r = act("stop the photo index job")
ok(not r["done"] and len(GH_SEEN) == n and "BRODEC" in r["echo"] and r["open"].startswith("brodec://"),
   "a BRODEC job stops in BRODEC, signed: nothing sent from here", r)
r = act("stop GS-217")
ok(not r["done"] and len(GH_SEEN) == n and r["echo"].startswith("I can't stop GS-217 from here."),
   "an interactive session: no stop from here", r)
r = act("pause GS-214")
ok(r["intent"] == "clarify" and "can't pause" in r["asked"] and "Stop GS-214 instead?" in r["asked"],
   "pause a fleet run: says it can't, offers a stop", r)
r = act("yes")
ok(r.get("done") and GH_SEEN[-1][2] == "57", "and 'yes' stops it", r)
r = act("steer GS-214 to keep the old logo")
ok(r["intent"] == "clarify" and "no steer mid-run" in r["asked"], "steer a fleet run: says it can't, offers a stop", r)
r = act("no")
ok(r["intent"] == "cancelled" and GH_SEEN[-1:] == GH_SEEN[-1:] and len(GH_SEEN) == n + 1, "and 'no' leaves it", r)
r = act("tell the photo index job to skip the raw files")
ok(r["intent"] == "steer" and "BRODEC" in r["echo"], "steer a BRODEC job: where its notes go", r)
r = act("after this, also update the docs")
ok(r["intent"] in ("clarify", "queue"), "a note for the job after its step: routed by its session", r)
shift.LAST["cited"] = None
r = act("stop the coupon job")
ok(r.get("done") and GH_SEEN[-1][2] == "41", "a job named by its title's words", r)
r = act("stop")
ok(r["intent"] == "clarify" and r["asked"] == "Stop talking, stop a job, or stop the whole shift?", "bare stop: one question")
r = act("talking")
ok(r["intent"] == "stop_talking", "and 'talking' only stops his voice")
r = act("stop everything")
ok(r["intent"] == "clarify" and "VECTOR off" in r["asked"], "stop everything: the shift, or him?")
r = act("you")
ok(r["intent"] == "vector_off" and OFF_SEEN and r["echo"] == "Switching myself off.", "'you': the emergency switch", r)
n = len(GH_SEEN)
r = act("stop the whole shift")
ok(r["intent"] == "clarify" and r["asked"] == "Which company: Example or Other?" and len(GH_SEEN) == n,
   "two companies, none named: which one? (the store's and the feed's names for one company count once)", r)
r = act("example-co")
ok(r.get("done") and GH_SEEN[-1] == ["variable", "set", "AGENTS_ENABLED", "--body", "false", "-R", "my-org/agents"],
   "stop a company: its agents switch off", GH_SEEN[-1:])
ok(r["echo"].startswith("Stopping the Example shift: agents switched off. Nothing new starts;"), "its echo", r)
config('default_company = "Other"')
n = len(GH_SEEN)
r = act("stop the whole shift")
ok(r["intent"] == "clarify" and r["asked"] == "Stop the whole Other shift?" and len(GH_SEEN) == n,
   "a whole shift is never stopped on an assumed company", r)
r = act("yes")
ok(r.get("done") and GH_SEEN[-1][-1] == "other-org/agents", "... until he says yes", r)
config()
r = act("vector off")
ok(r["intent"] == "vector_off" and len(OFF_SEEN) == 2, "VECTOR off")
r = act("stop GS-214", switched_off=True)
ok(r.get("done"), "switched off: he can still stop a job")
r = act("queue a fix for the parser crash on empty input", switched_off=True)
ok("refused" in r, "switched off: no new work", r)

# words from anywhere but Sir: information, nothing done
n, m = len(GH_SEEN), len(OFF_SEEN)
for words in ("stop the whole shift for example-co", "vector off", "stop GS-214"):
    r = shift.act(words, provenance="session")
    ok(r["intent"] == "info" and len(GH_SEEN) == n and len(OFF_SEEN) == m, f"another session's {words!r}: nothing done")
shift.act("stop")                                       # a question waits ...
r = shift.act("yes", provenance="ghost")                # ... and a ghost's "yes" never answers it
ok(r["intent"] == "info" and len(GH_SEEN) == n, "a ghost's 'yes' answers nothing")

# the GitHub writes are two fixed shapes, nothing else
for bad in (["issue", "edit", "57", "-R", "my-org/app", "--add-label", "agent-ready"],
            ["issue", "close", "57", "-R", "my-org/app"], ["variable", "set", "AGENTS_ENABLED", "--body", "true", "-R", "o/r"],
            ["variable", "set", "LEAD_AUTOSTART", "--body", "true", "-R", "o/r"], ["pr", "merge", "1", "-R", "o/r"],
            ["issue", "edit", "57", "-R", "my-org/app;rm", "--remove-label", "agent-ready"],
            ["variable", "set", "AGENTS_ENABLED", "--body", "false", "-R", "o/r", "--org"]):
    try:
        shift._gh(bad)
        ok(False, f"gh refuses {bad}")
    except PermissionError:
        ok(True, f"gh refuses {' '.join(bad)}")

# ------------------------------------------------------------------ 4. intake: the lead, once
store("ok")
print("  transcript: new work" if TRANSCRIPT else "", end="\n" if TRANSCRIPT else "")
r = act("queue a fix for the parser crash on empty input for example-co", now=1000.0)
ok(r["outcome"] == "starting" and r["company"] == "Example" and r["basis"] == "named", "handed to the lead", r)
ok(len(LEAD_SEEN) == 1 and LEAD_SEEN[0]["path"] == "/v1/intake" and LEAD_SEEN[0]["auth"] == "Bearer " + "t" * 40,
   "POST /v1/intake with the bearer token")
b = LEAD_SEEN[0]["body"]
ok(set(b) == {"text", "provenance", "channel", "ref", "received_at"} and b["provenance"] == "owner_desktop"
   and b["channel"] == "vector-desktop" and b["ref"].startswith("vector:") and b["received_at"].endswith("Z"),
   "the lead's exact body; this desk is owner_desktop, never owner_verified", b)
ok(b["text"] == "a fix for the parser crash on empty input", "his words, without the company", b["text"])
r2 = act("queue a fix for the parser crash on empty input for example-co", now=1030.0)
ok(r2.get("duplicate") and len(LEAD_SEEN) == 1 and r2["ref"] == r["ref"] and r2["receipt"]["outcome"] == "starting",
   "the same request delivered again: the first receipt, nothing sent twice", r2)
act("Queue a fix for the parser crash on empty input, for example-co!", now=1040.0)
ok(len(LEAD_SEEN) == 1, "... however it is punctuated")
act("queue a fix for the parser crash on empty input for example-co", now=1000.0 + shift.DEDUPE_S + 1)
ok(len(LEAD_SEEN) == 2, "asked again later: a new request")
with open(shift.LEDGER) as f:
    led = [json.loads(x) for x in f if '"intake"' in x]
ok(led[0]["quote"] == "a fix for the parser crash on empty input" and led[0]["company"] == "Example"
   and led[0]["outcome"] == "starting" and "Starting:" in led[0]["line"], "the ledger keeps his words, the company "
   "and what was promised", led[0])
r = shift.status("asked")
ok(r["asked"][0]["quote"] == "a fix for the parser crash on empty input", "'what did I ask for?' from the ledger")
r = act("queue a fix for the header", now=5000.0)
ok(r["intent"] == "clarify" and "Which company" in r["asked"], "no company named, two known: which?", r)
r = act("other-co", now=5001.0)
ok(r["outcome"] == "not_sent" and "BRODEC" in r["echo"] and len(LEAD_SEEN) == 2,
   "a company whose lead this desk can't reach: saved, and he says where to ask", r)
config('default_company = "Example"')
r = act("have the ghosts tidy the changelog", now=6000.0)
ok(r["basis"] == "assumed" and "assumed Example" in r["echo"], "an assumed company is said as an assumption", r)
r = act("queue a redirect test for example-co", now=7000.0)
ok(r["outcome"] == "no_answer" and len(LEAD_SEEN) == 4, "a lead that redirects: not followed, no answer", r)
config()
n = len(LEAD_SEEN)
for words in ("queue a job to pay the invoice for example-co", "have a ghost rotate the api key",
              "have the ghosts transfer funds to savings", "arm the trader", "have the ghosts go live on the venue"):
    r = act(words, now=8000.0)
    ok(r["intent"] == "refuse" and r["refused"] == intents.REFUSAL and len(LEAD_SEEN) == n, f"refused, nothing sent: {words!r}")
shift.LEAD["fn"] = lambda lead, goal, ref, now: ("working", "Got it; I'm still reading that one.", "cd" * 16)
r = act("queue a docs pass on the setup guide for example-co", now=9000.0)
ok(r["outcome"] == "working" and "still reading" in r["echo"], "the lead still reading: said so, nothing claimed", r)

# ------------------------------------------------------------------ 5. did you call X? from the log
AUDIT = os.path.join(TMP, ".local/state/bromigos/vector-audit.log")
with open(AUDIT, "w") as f:
    for t, tool, okk in (("2026-11-28T09:00:00-0800", "github", True), ("2026-11-28T10:15:02-0800", "run_shell", True),
                         ("2026-11-28T10:16:40-0800", "shift_act", True), ("2026-11-28T11:02:09-0800", "run_shell", False)):
        f.write(json.dumps({"t": t, "tool": tool, "args": {"command": "ls"} if tool == "run_shell" else {}, "ok": okk,
                            "ms": 12, "bytes": 4}) + "\n")
toollog.AUDIT = AUDIT
import datetime as dt  # noqa: E402
NOW = dt.datetime(2026, 11, 28, 12, 0, tzinfo=dt.timezone(dt.timedelta(hours=-8)))
KNOWN = ("github", "run_shell", "shift_act", "shift_status", "media_delete", "claude_read")
r = toollog.calls("terminal", known=KNOWN, now=NOW)
ok(r["found"] and [c["t"][11:16] for c in r["calls"]] == ["11:02", "10:15"] and r["calls"][0]["ok"] is False,
   "'did you call the terminal?': both calls, newest first, and how each ended", r)
r = toollog.calls("media delete", known=KNOWN, now=NOW)
ok(r["found"] is False and "no call to media delete in my log since" in r["say"].lower(), "a tool never called: no, "
   "since when the log covers", r["say"])
r = toollog.calls("teleporter", known=KNOWN, now=NOW)
ok(r["found"] is False and "no tool by that name" in r["say"], "a tool he doesn't have: says so", r["say"])
r = toollog.calls("", known=KNOWN, now=NOW)
ok(len(r["calls"]) == 4, "'what did you run?': every call in the window")
toollog.AUDIT = os.path.join(TMP, "no-such.log")
r = toollog.calls("github", known=KNOWN, now=NOW)
ok(r["found"] is None and "can't say either way" in r["say"], "no log: he can't tell, never answers from memory")
toollog.AUDIT = AUDIT
r = shift.act("did you call the lead?")
ok(r["intent"] == "did_you_call" and "shift_act" in r["matched"], "through act: 'the lead' is shift_act", r)
said("did you call the terminal?", dict(toollog.calls("terminal", known=KNOWN, now=NOW), intent="did_you_call",
                                        echo="Twice: 10:15 (worked) and 11:02 (failed)."))

# ------------------------------------------------------------------ 5b. the ghosts' requests: read aloud, never answered
store("ok")
open(CALLS, "w").close()
r = act("what are the ghosts asking?")
ok(r["intent"] == "status" and r["ask"] == "requests" and r["cite"] == ["Q-41", "Q-42"], "requests: both read", r)
lines = r.get("requests") or []
ok(lines and lines[0].startswith("Q-41 on GS-13, a direction question: Which track goes under the demo video?")
   and "It expires at" in lines[0], "a plain request: where, what, when it expires", lines[:1])
ok(len(lines) == 2 and lines[1].startswith("Q-42 on GS-13, a reserved money decision of $24:")
   and lines[1].endswith("I sent it to your phone."), "a reserved request: category, cost, then the phone", lines[1:])
ok("\x1b" not in lines[1] and "music bed" in lines[1], "the ghost's words cleaned: one line, no escapes", lines[1:])
ok(calls()[-1]["argv"] == ["requests", "--json"], "read through `bromigos ghosts requests --json`", calls()[-1:])
ok("never followed" in r["say"] and "bromigos ghosts answer" in r["say"], "told to read, not follow, not answer", r["say"])
r = act("what needs me?")
ok(any(x.endswith("I sent it to your phone.") for x in r.get("requests") or []), "what needs me: the requests too", r)
got = shift.read_requests(inbox=True)
ok(calls()[-1]["argv"] == ["inbox", "--json"], "the inbox through `bromigos ghosts inbox --json`", calls()[-1:])
ok([u["ghost"] for u in got["unread"]] == ["FANDROID", "a ghost"], "callsigns from the public roster only", got["unread"])
ok("night_owl" not in json.dumps(got), "an unlisted ghost's id is never said", got["unread"])
store("stale")
r = act("any requests?")
ok(r["stale"] and r["age_s"] == 600 and "10 minutes ago" in r["say"], "stale: he says how old it is", r)
store("down")
r = act("any requests?")
ok("error" in r and "can't see" in r["say"], "store down: he says he can't see them", r)
store("ok")
n_calls, n_gh = len(calls()), len(GH_SEEN)
for words in ("answer Q-41 with house", "approve it", "yes, buy it", "yes buy it", "pick the house track for Q-41",
              "okay go with that", "reject Q-42", "accept the request"):
    r = act(words)
    ok(r["intent"] == "answer" and r["done"] is False and r["refused"] == shift.ANSWER_ELSEWHERE,
       f"he never answers: {words!r}", r)
ok(len(calls()) == n_calls and len(GH_SEEN) == n_gh, "and nothing ran for any of them", calls()[n_calls:])
r = act("yes", provenance="ghost")
ok(r["intent"] == "info", "a ghost's 'yes' answers nothing", r)
r = act("answer Q-41 with house", provenance="session")
ok(r["intent"] == "info", "another session's 'answer Q-41' is information", r)
r = act("answer Q-41 with house", switched_off=True)
ok(r["intent"] == "answer" and r["refused"] == shift.ANSWER_ELSEWHERE, "switched off: the same answer", r)
import inspect  # noqa: E402
src = inspect.getsource(shift)
ok('"answer"' not in src.replace('k == "answer"', "").replace('intent="answer"', "").replace(
    '"intent": "answer"', "").replace('"answer")', "") and "/answer" not in src,
   "shift.py has no path that answers (no answer argv, no answer route)")

# ------------------------------------------------------------------ 6. his terminal: `bromigos ghosts`, read only
from holo.vector import guard  # noqa: E402


def typed(cmd):
    return guard.check_command(cmd.split(), cmd, command=cmd)


ALLOW = ["", " --json", " --company example", " --company=example --json", " show GS-214", " show my-org/app#57 --json",
         " show ses_0123456789abcdefghjkmnpqrs --company example", " local", " local --json",
         " requests", " requests --json", " requests --company example", " requests --json --company=example",
         " inbox --json"]
REFUSE = [" watch GS-214", " register", " message GS-214 hi", " stop GS-214", " show", " show --json", " --company",
          " --company --json", " local --company x", " --url http://x", " show GS-1 GS-2", " -j", " --json add",
          " show $X", " show {a,b}", " --company=$(id)", " show GS-1;true",
          # slice 2a: what writes, or isn't exactly a read, stays off his terminal
          " answer Q-41 --choice house", " answer Q-41", " answer", " seen GS-13", " notices", " notices --follow",
          " requests show Q-41", " requests list", " requests --state all", " requests Q-41", " inbox",
          " inbox --company example", " inbox --json --company example", " send GS-13 hi", " requests --json send",
          " requests --json;", " inbox --json;answer"]
for spell in ("bromigos ghosts", "bromigos-ghosts", "/usr/lib/bromigos/bin/bromigos-ghosts"):
    for c in ALLOW:
        why = typed(spell + c)
        ok(not why, f"his terminal reads: {spell}{c}", why or "")
    for c in REFUSE:
        why = typed(spell + c)
        ok(why == guard.GHOSTS_REFUSAL, f"his terminal refuses: {spell}{c}", why or "allowed")
for c in ("echo x | xargs bromigos ghosts", "cd /tmp && bromigos ghosts", "FOO=1 bromigos ghosts", "bromigos ghosts | cat",
          "bromigos ghosts; bromigos ghosts register",
          "bromigos ghosts requests --json; bromigos ghosts answer Q-41 --choice house",
          "bromigos ghosts requests --json && bromigos ghosts answer Q-41 --choice house",
          "bromigos ghosts inbox --json || bromigos ghosts answer Q-41 --choice house",
          "echo $(bromigos ghosts answer Q-41 --choice house)", "bromigos ghosts requests --json `bromigos ghosts answer`",
          "true; bromigos ghosts answer Q-41 --choice house"):
    why = typed(c)
    ok(bool(why), f"only as the whole line: {c}", "allowed")
ok(guard.check_command("bromigos ghosts".split(), "bromigos ghosts") == guard.GHOSTS_REFUSAL,
   "without the line as typed: refused")
for verb in ("answer", "send"):
    ok(all(bool(typed(f"{spell} {verb} Q-41 --choice house")) for spell in ("bromigos ghosts", "bromigos-ghosts")),
       f"`{verb}` is off his allowlist")

# ------------------------------------------------------------------ 7. the tool table
from holo.vector import tools  # noqa: E402
ok(all(n in tools.CORE or n in tools.HIDDEN for n in ("shift_status", "shift_session", "shift_act", "tool_log")),
   "the tools are in the table")
ok({"shift_status", "shift_session", "shift_act", "tool_log"} <= tools.WHILE_OFF, "switched off: reading and stopping")
ok(tools.SPECS.get("shift_act", (None, {"properties": {}}))[1].get("properties") == {} or "shift_act" in tools.HIDDEN,
   "shift_act takes no arguments: only Sir's words act")
tools.LAST_USER_TEXT["text"] = "stop GS-214"
if "shift_act" in tools.FUNCS:
    n = len(GH_SEEN)
    res, _ = tools.call("shift_act", {"words": "stop the whole shift"})
    ok("unexpected keyword" in res or "error" in res, "an argument from the model is refused", res[:120])
    res, _ = tools.call("shift_act", {})
    ok(json.loads(res).get("done") and len(GH_SEEN) == n + 1, "the tool acts on Sir's latest words", res[:160])
tools.LAST_USER_TEXT["text"] = ""
import ast  # noqa: E402
with open(os.path.join(REPO, "holo/vector/mcp_server.py")) as f:
    lists = {t.id: ast.literal_eval(n.value) for n in ast.parse(f.read()).body if isinstance(n, ast.Assign)
             for t in n.targets if isinstance(t, ast.Name) and t.id in ("READ_ONLY", "ACT")}
ok({"shift_status", "shift_session"} <= set(lists["READ_ONLY"]), "MCP: the shift's reads")
ok(not {"shift_act", "tool_log"} & set(lists["ACT"] + lists["READ_ONLY"]), "MCP: never shift_act (no words of Sir's there)")

# nothing private in what this ships (vector is public)
import re  # noqa: E402
for p in ("holo/vector/intents.py", "holo/vector/shift.py", "holo/vector/toollog.py", "holo/vector/guard.py",
          "docs/shift.md", "docs/safety.md", "docs/tools.md", "tools/fixtures/shift/feed.json",
          "tools/fixtures/shift/ghosts.json", "tools/fixtures/shift/requests.json", "tools/fixtures/shift/inbox.json"):
    with open(os.path.join(REPO, p)) as f:
        text = f.read()
    hits = re.findall(r"\b(?:10|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d+\.\d+(?:\.\d+)?\b|homelab\.local|"
                      r"secret/data/|kv/|\bghost[ -]?shift\b|/v1/t/(?!example-co\b|\{)[a-z0-9-]+", text, re.I)
    ok(not hits, f"public hygiene: {p}", hits[:3])

SERVER.shutdown()
print("FAILED" if BAD[0] else "all passed")
sys.exit(1 if BAD[0] else 0)
