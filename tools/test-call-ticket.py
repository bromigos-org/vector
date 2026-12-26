#!/usr/bin/env python3
"""In a call, the holo projector shows the ticket VECTOR shows: its state and its pull
request's link, from the `shift.show` event on his event feed (holo/callfeed.py,
holo/projector.py `ticket`, holo/portrait.py --feed).

    python3 tools/test-call-ticket.py              # the checks; exit 1 on a failure
    python3 tools/test-call-ticket.py --render OUT # and a PNG of each ticket projection in OUT

The events come from VECTOR's own code: shift.act("show me app#41") on the status feed's
fixture (tools/fixtures/shift/feed.json) and the session store's (ghosts.json), written by
holo/vector/events.py to a feed in a throwaway runtime dir, rotated by events.py's own
rotation. Nothing reaches GitHub, the broker or a network: every way out is refused and
recorded, as in tools/test-shift-show.py.

Checked without a GPU (CI): the projection made of each event (state, lane, the PR link only
when it is a GitHub pull request URL, never a session id as its name), the feed follower (only
new lines, a half-written line waits, rotation, a file cut short between two polls, a feed that appears later),
and the portrait stream's --feed path into its commands. With OpenGL and EGL (Mesa or NVIDIA)
it also runs holo/portrait.py --shm --projector --feed as an app would, writes a shift.show to
the feed and checks the projector draws the ticket and sends its "pr" region with the URL;
without them that part prints a skip line.
"""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
FIX = os.path.join(HERE, "fixtures", "shift")
sys.path.insert(0, REPO)

RENDER = sys.argv[sys.argv.index("--render") + 1] if "--render" in sys.argv[1:-1] else None

TMP = tempfile.mkdtemp(prefix="vector-call-ticket-test-")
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

from holo import callfeed, portrait  # noqa: E402
from holo.vector import events, shift  # noqa: E402

REACHED = []


def _refuse(kind):
    def f(*a, **kw):
        REACHED.append((kind, repr(a)[:200]))
        raise AssertionError(f"no {kind} may run to show a ticket")
    return f


shift.RUN["fn"] = _refuse("command")
shift.GH["fn"] = _refuse("GitHub write")
urllib.request.urlopen = _refuse("network call")


def rows(fixture, reader, var):
    real = shift.RUN["fn"]
    shift.RUN["fn"] = lambda argv, timeout=30: (0, open(os.path.join(FIX, fixture)).read(), "")
    os.environ[var] = sys.executable
    try:
        return reader()
    finally:
        shift.RUN["fn"] = real
        del os.environ[var]


FEED = rows("feed.json", shift.read_feed, "BROMIGOS_LAB_BIN")
STORE = rows("ghosts.json", shift.read_store, "BROMIGOS_GHOSTS_BIN")
PATH = events.PATH                     # the real feed path, in the throwaway runtime dir


def show(words, data):
    """VECTOR answers `words`; the shift.show it wrote, read back from the feed."""
    shift.act(words, shift=data)
    with open(PATH) as f:
        evs = [json.loads(x) for x in f if x.strip()]
    return next((e for e in reversed(evs) if e.get("type") == "shift.show"), {})


# ---------------------------------------------------------------- the projection of each event
ev41 = show("show me app#41", FEED)
p41 = callfeed.ticket(ev41)
ok(p41 and p41["kind"] == "ticket" and p41["short"] == "app#41" and p41["lane"] == "needs_you"
   and p41["lane_word"] == "needs you" and p41["level"] == "crit"
   and p41["state"] == "Stuck · 3 fix rounds and a clean restart did not make it green",
   "app#41: the projection carries its reference, lane and state phrase (stuck glows as danger)", p41)
ok(p41 and p41["pr_url"] == "https://github.com/my-org/app/pull/44" and p41["pr"] == "PR #44",
   "app#41: its pull request's link and words come from the event", p41)

ev9 = show("show me site#9", FEED)
p9 = callfeed.ticket(ev9)
ok(p9 and p9["short"] == "site#9" and p9["pr_url"] is None and p9["pr"] is None,
   "site#9: no pull request in the event, so no link on the projector", p9)

ev215 = show("show me GS-215", STORE)
p215 = callfeed.ticket(ev215)
ok(ev215.get("ref", "").startswith("ses_") and p215 and p215["short"] == "GS-215"
   and "ses_" not in json.dumps({k: v for k, v in p215.items() if k != "key"}),
   "GS-215: named by its short reference, the session id is never a label (CR-132)", p215)

forged = dict(ev41, pr_url="javascript:alert(1)")
other = dict(ev41, pr_url="https://github.com.example.org/my-org/app/pull/44")
issue = dict(ev41, pr_url="https://github.com/my-org/app/issues/44")
ok(all(callfeed.ticket(e)["pr_url"] is None and callfeed.ticket(e)["pr"] is None for e in (forged, other, issue)),
   "a pr_url that is not a GitHub pull request URL is dropped, never drawn or clickable")

idname = callfeed.ticket(dict(ev41, short="ses_01hzx4k2q9m8", ref="ses_01hzx4k2q9m8"))
uuid = callfeed.ticket(dict(ev41, short="1dda8411-7a2c-4c11-9d7e-0b5a3c2e6f10"))
nameless = callfeed.ticket(dict(ev41, short=""))
ok(idname["short"] == uuid["short"] == nameless["short"] == callfeed.UNNAMED,
   "an event whose name is an id or empty is shown as 'Unnamed ticket', never the id", (idname, uuid))
ok(callfeed.ticket(dict(ev41, lane="sideways"))["lane"] == ""
   and all(callfeed.ticket(e) is None for e in ({"type": "tool.end"}, {"type": "shift.stop"}, "x", None)),
   "an unknown lane is left out, and other events make no projection")

# ---------------------------------------------------------------- following the feed
f = callfeed.Follower(PATH)
ok(f.poll() == [], "the follower starts at the feed's end: what he showed before is not shown again")
show("show me app#41", FEED)
got = [e for e in f.poll() if e.get("type") == "shift.show"]
ok(len(got) == 1 and got[0]["short"] == "app#41", "a shift.show written after it started is read", got)

with open(PATH, "a") as fh:            # a line half written
    fh.write('{"v":1,"type":"shift.show","short":"app#7","lane":"working","state":"Wri')
ok(f.poll() == [], "a half-written line waits")
with open(PATH, "a") as fh:
    fh.write('ting","pr_url":null}\nnot json\n')
got = f.poll()
ok(len(got) == 1 and got[0].get("short") == "app#7" and got[0].get("state") == "Writing",
   "it is read once whole, and a line that is not JSON is skipped", got)

events.MAX = 1                          # events.py's own rotation, at the next line
show("show me site#9", FEED)
events.MAX = 5 * 1024 * 1024
got = [e.get("short") for e in f.poll() if e.get("type") == "shift.show"]
ok(os.path.exists(PATH + ".1") and got == ["site#9"], "the feed rotated to .1: the line after it is read", got)

with open(PATH, "w") as fh:            # cut short (rewritten), seen at a poll before the next line
    fh.write("")
ok(f.poll() == [], "a feed cut short: nothing new, and no error")
show("show me app#41", FEED)
got = [e.get("short") for e in f.poll() if e.get("type") == "shift.show"]
ok(got == ["app#41"], "a feed cut short is read again from its top", got)
f.close()

late = os.path.join(TMP, "later.jsonl")
f2 = callfeed.Follower(late)
ok(f2.poll() == [], "no feed yet: nothing, and no error")
with open(late, "w") as fh:
    fh.write(json.dumps(ev9) + "\n")
ok([e.get("short") for e in f2.poll()] == ["site#9"], "a feed that appears later is read from its start")
f2.close()

# a rotation with more waiting in the old file than one read takes (callfeed.READ_MAX)
f3 = callfeed.Follower(PATH)
filler = json.dumps({"v": 1, "type": "tool.end", "name": "web_search", "outcome": "x" * 200}) + "\n"
n_fill = (2 * callfeed.READ_MAX) // len(filler) + 400        # more than two reads' worth
with open(PATH, "a") as fh:
    fh.write(filler * n_fill)
show("show me app#41", FEED)                    # the last line of the old file, after the backlog
events.MAX = 1                                  # events.py's own rotation, at the next line
show("show me site#9", FEED)
events.MAX = 5 * 1024 * 1024
got = f3.poll()
shown_ = [e.get("short") for e in got if e.get("type") == "shift.show"]
ok(sum(e.get("type") == "tool.end" for e in got) == n_fill and shown_ == ["app#41", "site#9"],
   f"a rotation with {n_fill * len(filler) // 1024} KiB unread in the old file: all of it is read, then the new file",
   (len(got), shown_))
f3.close()

# a feed that can't be read is reported, not taken for a quiet feed; one that doesn't exist yet is not an error
heard = []
bad = os.path.join(TMP, "feed-is-a-folder")
os.makedirs(bad)
f4 = callfeed.Follower(bad, report=heard.append)
f4.poll()
f4.poll()
ok(f4.errors >= 1 and len(heard) == 1 and "feed-is-a-folder" in heard[0],
   "a feed that can't be opened or read is counted and reported once, not read as no events", (f4.errors, heard))
heard_missing = []
f5 = callfeed.Follower(os.path.join(TMP, "not-yet.jsonl"), report=heard_missing.append)
f5.poll()
ok(f5.errors == 0 and heard_missing == [], "a feed that does not exist yet is no error", heard_missing)
f4.close()
f5.close()

# the projector's own check: a projection sent straight to it (portrait's `project`) gets no link
ok(callfeed.pr_link("https://github.com/my-org/app/pull/44") == "https://github.com/my-org/app/pull/44"
   and all(callfeed.pr_link(u) is None for u in ("javascript:alert(1)", "https://github.com.example.org/a/b/pull/1",
                                                 "https://github.com/my-org/app/issues/44", 44, None, "")),
   "pr_link, which the projector draws with, keeps only a GitHub pull request URL")

# ---------------------------------------------------------------- the portrait stream's --feed
cmds = portrait.Commands()
t = portrait.follow_feed(PATH, cmds)
before = cmds.projected
show("show me app#41", FEED)
end = time.monotonic() + 5
while cmds.projected == before and time.monotonic() < end:
    time.sleep(0.05)
spec = cmds.projection or {}
ok(cmds.projected == before + 1 and spec.get("kind") == "ticket" and spec.get("short") == "app#41"
   and spec.get("pr_url") == "https://github.com/my-org/app/pull/44",
   "portrait --feed: the ticket he shows becomes the projector's projection", spec)
cmds.take('project {"kind": "contact", "key": "call-1", "who": "Alex", "call": true}')
ok(cmds.projection.get("kind") == "contact", "the caller's next project command replaces it")
cmds.stop.set()
t.join(2)
ok(not t.is_alive(), "the feed thread ends with the stream")
ok(portrait.main(["--size", "64", "--feed"]) == 2, "--feed without --projector is refused (exit 2)")

ok(not REACHED, "no GitHub, broker or network route was called", REACHED)


# ---------------------------------------------------------------- drawn, where GL can run
def drawn():
    """portrait.py --shm --projector --feed, read as an app reads it (tools/projector-render.py's Stream)."""
    try:
        import numpy  # noqa: F401
        from OpenGL import EGL  # noqa: F401
        import bromigos_theme  # noqa: F401
    except Exception as e:             # noqa: BLE001
        print(f"skip  drawing the ticket on the projector (no GL here: {e.__class__.__name__}: {e})")
        return
    spec_ = importlib.util.spec_from_file_location("projector_render", os.path.join(HERE, "projector-render.py"))
    pr = importlib.util.module_from_spec(spec_)
    spec_.loader.exec_module(pr)
    sandbox, e = pr.env()
    feed = os.path.join(e["XDG_RUNTIME_DIR"], "bromigos-vector-events.jsonl")
    open(feed, "w").close()
    # Can this machine make a GL context at all? Only a "no" here is a skip; a stream that then
    # gives no frames is a broken stream, and fails.
    probe = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, sys.argv[1]); "
                            "from holo.portrait import egl_context; egl_context()", REPO],
                           env=e, capture_output=True, text=True, timeout=60)
    if probe.returncode != 0:
        why = (probe.stderr.strip().splitlines() or ["no reason given"])[-1][:160]
        print(f"skip  drawing the ticket on the projector (no EGL context here: {why})")
        return
    s = pr.Stream(e, sandbox, 426, 220, 2, extra=("--feed",))
    try:
        if not s.mm:
            try:
                s.proc.wait(10)
            except subprocess.TimeoutExpired:
                pass
            err = s.proc.stderr.read().decode(errors="replace").strip() if s.proc.poll() is not None else ""
            ok(False, "drawn: the portrait stream starts and gives frames where EGL works",
               (s.ready or "no ready line") + " " + err[-300:])
            return
        shots = {}
        for name, words, data in (("ticket", "show me app#41", FEED), ("ticket-nopr", "show me site#9", FEED)):
            events.PATH = feed                 # VECTOR's own emitter, into the stream's feed
            try:
                shift.act(words, shift=data)
            finally:
                events.PATH = PATH
            px, end = None, time.monotonic() + 30
            want = "app#41" if name == "ticket" else "site#9"
            while time.monotonic() < end:                       # until the stream says it shows it
                s.frames("projector", n=1, seconds=5)
                if (s.meta or {}).get("ticket") == want:
                    px = s.frames("projector", n=90, seconds=20)   # then let it build up and type on
                    break
            shots[name] = (px, s.regions, dict(s.meta or {}))
        px, regions, meta = shots["ticket"]
        prs = [r for r in regions or [] if r.get("id") == "pr"]
        ok(px is not None and pr.lit(px) > 2000, "drawn: the ticket's projection lights the projector",
           pr.lit(px) if px is not None else "no frame")
        ok(meta.get("ticket") == "app#41" and meta.get("state", "").startswith("Stuck")
           and meta.get("pr_url") == "https://github.com/my-org/app/pull/44",
           "drawn: the stream's meta names the ticket, its state and its pull request", meta)
        ok(len(prs) == 1 and prs[0].get("url") == "https://github.com/my-org/app/pull/44" and prs[0]["w"] > 10,
           "drawn: the pull request's words are a 'pr' hit region carrying its URL, for the caller's click", regions)
        # straight to the projector, past the feed's check: a pr_url that is no GitHub pull request
        s.project({"kind": "ticket", "key": "ticket:forged", "short": "app#41", "lane": "needs_you",
                   "state": "Stuck", "level": "crit", "pr_url": "javascript:alert(1)", "pr": "PR #44"})
        end = time.monotonic() + 20
        while time.monotonic() < end and (s.meta or {}).get("state") != "Stuck":
            s.frames("projector", n=1, seconds=5)
        s.frames("projector", n=15, seconds=10)
        ok((s.meta or {}).get("state") == "Stuck" and (s.meta or {}).get("pr_url") is None
           and not [r for r in s.regions or [] if r.get("id") == "pr" or "url" in r],
           "drawn: a projection sent with a pr_url that is not a GitHub pull request gets no link, region or URL",
           (s.meta, s.regions))
        px9, regions9, meta9 = shots["ticket-nopr"]
        ok(px9 is not None and meta9.get("ticket") == "site#9" and meta9.get("pr_url") is None
           and not [r for r in regions9 or [] if r.get("id") == "pr"],
           "drawn: with no pull request there is no link region", regions9)
        if RENDER:
            os.makedirs(RENDER, exist_ok=True)
            for name, (p, _r, _m) in shots.items():
                if p is not None:
                    pr.over_panel(p).save(os.path.join(RENDER, name + ".png"))
                    print("wrote", os.path.join(RENDER, name + ".png"))
    finally:
        s.close()


drawn()

print(f"\n{'all passed' if not BAD[0] else f'{BAD[0]} FAILED'}")
sys.exit(1 if BAD[0] else 0)
