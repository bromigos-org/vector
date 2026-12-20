#!/usr/bin/env python3
""""Show me app#41" puts the ticket's state and its pull request's link on the event feed
(holo/vector/shift.py `_show`, holo/vector/events.py).

    python3 tools/test-shift-show.py

The `shift.show` event VECTOR writes to $XDG_RUNTIME_DIR/bromigos-vector-events.jsonl carries
the ticket's current lane and state phrase and the pull request's URL, all from the tracker
data he already holds: the status feed's rows (tools/fixtures/shift/feed.json, the shape
`bromigos lab tasks --json` prints) and the session store's rows (tools/fixtures/shift/ghosts.json).
Nothing is looked up for it: no gh, no command, no network connection (no broker GitHub route).
A ticket with no pull request in that data gets none. Exit 1 on any failure.

Before this change (vector#81) the event carried only ref, short and link. To see this test
fail on that code, run it against the parent commit's shift.py in a scratch copy:

    d=$(mktemp -d) && git archive e1a4342~1 | tar -x -C "$d" && cp tools/test-shift-show.py "$d/tools/" \
        && python3 "$d/tools/test-shift-show.py"

It prints FAIL for the state and PR link, for "no link is invented", for a session whose link is
its pull request and for the missing pr_url helper, and exits 1.
"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
FIX = os.path.join(HERE, "fixtures", "shift")
sys.path.insert(0, REPO)

TMP = tempfile.mkdtemp(prefix="vector-shift-show-test-")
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

with open(os.path.join(TMP, ".config/bromigos/vector/vector.toml"), "w") as f:
    f.write('[shift]\n[shift.companies.Example]\naliases = ["example"]\ncontrol_repo = "my-org/agents"\n')

BAD = [0]


def ok(cond, what, detail=""):
    print(f"{'pass' if cond else 'FAIL'}  {what}" + (f"  ({detail})" if detail and not cond else ""))
    BAD[0] += not cond


import urllib.request  # noqa: E402

from holo.vector import events, shift  # noqa: E402

# Anything that would reach GitHub or the broker is recorded and refused.
REACHED = []


def _no_run(argv, timeout=30):
    REACHED.append(("run", list(argv)))
    raise AssertionError("no command may run to show a ticket")


def _no_gh(argv):
    REACHED.append(("gh", list(argv)))
    raise AssertionError("no GitHub write may run to show a ticket")


def _no_net(*a, **kw):
    REACHED.append(("net", repr(a)[:200]))
    raise AssertionError("no network call may run to show a ticket")


shift.RUN["fn"] = _no_run
shift.GH["fn"] = _no_gh
urllib.request.urlopen = _no_net


def feed_shift():
    """The rows read_feed() makes of the status feed's fixture, read without a command."""
    real = shift.RUN["fn"]
    shift.RUN["fn"] = lambda argv, timeout=30: (0, open(os.path.join(FIX, "feed.json")).read(), "")
    os.environ["BROMIGOS_LAB_BIN"] = sys.executable          # read_feed() wants the reader to exist
    try:
        return shift.read_feed()
    finally:
        shift.RUN["fn"] = real
        del os.environ["BROMIGOS_LAB_BIN"]


def store_shift():
    real = shift.RUN["fn"]
    shift.RUN["fn"] = lambda argv, timeout=30: (0, open(os.path.join(FIX, "ghosts.json")).read(), "")
    os.environ["BROMIGOS_GHOSTS_BIN"] = sys.executable
    try:
        return shift.read_store()
    finally:
        shift.RUN["fn"] = real
        del os.environ["BROMIGOS_GHOSTS_BIN"]


def shown():
    if not os.path.exists(events.PATH):
        return []
    with open(events.PATH) as f:
        return [e for e in (json.loads(x) for x in f) if e.get("type") == "shift.show"]


feed = feed_shift()
store = store_shift()

# app#41 in the feed: needs_you, stuck, with PR #44 (feed.json's "pr": 44 and its "PR #44" link)
r = shift.act("show me app#41", shift=feed)
ev = shown()[-1] if shown() else {}
ok(r.get("intent") == "show_me" and r.get("done"), "show me app#41: it is shown", r)
ok(ev.get("ref") == "feed:my-org/app#41" and ev.get("lane") == "needs_you"
   and ev.get("state") == "Stuck · 3 fix rounds and a clean restart did not make it green"
   and ev.get("pr_url") == "https://github.com/my-org/app/pull/44",
   "shift.show carries the ticket's state and its pull request's URL", ev)

# site#9 in the feed: no pull request in the tracker data
n = len(shown())
shift.act("show me site#9", shift=feed)
ev9 = shown()[-1] if len(shown()) > n else {}
# GS-215 in the store: state from its snapshot, and the store row names no pull request
shift.act("show me GS-215", shift=store)
ev215 = shown()[-1] if len(shown()) > n + 1 else {}
ok(ev9.get("ref") == "feed:my-org/site#9" and ev9.get("lane") == "needs_you" and "pr_url" in ev9
   and ev9["pr_url"] is None and ev215.get("short") == "GS-215" and ev215.get("lane") == "needs_you"
   and ev215.get("state", "").startswith("Stuck") and ev215.get("pr_url") is None,
   "no pull request in the tracker data: no link is invented", (ev9, ev215))

# a store session whose own link is its pull request
row = dict(store["rows"][0], url="https://github.com/my-org/app/pull/58", short="GS-300", cite="ses_x300",
           session_id="ses_x300", native="my-org/app#58", issue=58)
n = len(shown())
shift.act("show me GS-300", shift=dict(store, rows=[row]))
evp = shown()[-1] if len(shown()) > n else {}
ok(evp.get("pr_url") == "https://github.com/my-org/app/pull/58" and evp.get("lane") == "working"
   and evp.get("state") == "Writing", "a session whose link is its pull request: that link", evp)

# a PR number in the feed with no repository to place it: no link is made up
lone = dict(feed["rows"][0], repo="", url="", pr=44, cite="feed:app#41b", native="app#41b", short="app#41b")
pr_url = getattr(shift, "pr_url", None)          # before this change there was none: a FAIL line, not a crash
ok(pr_url is not None and pr_url(lone) is None, "a PR number with no repository: no link",
   pr_url(lone) if pr_url else "shift.pr_url does not exist")

ok(not REACHED, "no GitHub or broker route was called", REACHED)

print(f"\n{'all passed' if not BAD[0] else f'{BAD[0]} FAILED'}")
sys.exit(1 if BAD[0] else 0)
