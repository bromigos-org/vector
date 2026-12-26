"""The call screen follows VECTOR's event feed: a ticket he shows becomes the projector's.

When VECTOR answers "show me app#41", he writes a `shift.show` event to his event feed
($XDG_RUNTIME_DIR/bromigos-vector-events.jsonl, holo/vector/events.py) with the ticket's
lane, state phrase and pull request's URL from the tracker data he already read
(holo/vector/shift.py, `_show`). The holo projector under his portrait in a call
(holo/portrait.py --feed, holo/projector.py) shows that ticket: `ticket(event)` makes the
projection, `Follower` reads the feed's new lines.

Nothing here reaches a network or the broker, and nothing here needs OpenGL (the tests run
it without a GPU).

  ticket(event)  a `shift.show` event -> {"kind": "ticket", "key", "short", "lane", "lane_word",
                 "state", "pr_url", "pr"}, or None for any other event. `pr_url` is kept only
                 when it is a GitHub pull request URL (the shape shift.pr_url makes); anything
                 else is dropped, so no other link is drawn or clickable. `short` is the
                 ticket's short reference (app#41, GS-215), never the session id: a raw id is
                 never a label (CR-132).
  pr_link(url)   the URL when it is a GitHub pull request URL, else None (holo/projector.py
                 checks a `ticket` projection's link with it too, whoever sent it).
  Follower(path) reads the lines added since it started (or since its last poll), whole lines
                 only; a feed it can't open or read is counted (`errors`) and reported (stderr,
                 or `report`), and a feed that doesn't exist yet is not an error; it follows a rotation to `.1` (events.py rotates at about 5 MB), and a
                 file found shorter than where it read to is read again from its top.
"""
import json
import os
import re
import sys

from .vector.shift import _GH_PULL as GH_PULL, LANES, STUCK   # the shapes VECTOR writes them in

LANE_WORDS = {"needs_you": "needs you", "proposed": "proposed", "working": "working", "waiting": "waiting",
              "done": "done"}
UNNAMED = "Unnamed ticket"
READ_MAX = 1024 * 1024          # at most this much is read in one poll (a burst after a long sleep)


def _clean(text, n):
    s = " ".join(str(text or "").split())
    return s if len(s) <= n else s[: n - 1] + "…"


def _id_like(text):
    """A raw identifier rather than a name: a session id, a UUID, long hex or digits."""
    s = str(text or "")
    return bool(re.fullmatch(r"(?:ses|sess|session)_[A-Za-z0-9]{6,}", s)
                or re.fullmatch(r"[0-9a-fA-F-]{16,}", s) or re.fullmatch(r"\d{7,}", s))


def level(lane, state):
    """How the ticket glows: danger when stuck, amber when it needs you, else as it goes."""
    if STUCK.match(state or ""):
        return "crit"
    if lane == "needs_you":
        return "warn"
    if lane in ("waiting", "proposed"):
        return "off"
    return "ok"


def pr_link(url):
    """`url` when it is a GitHub pull request URL (the shape shift.pr_url makes), else None.
    The feed's projection and the projector itself both draw a link only through this."""
    return url if isinstance(url, str) and GH_PULL.fullmatch(url) else None


def ticket(event):
    """The projection for a `shift.show` event, or None."""
    if not isinstance(event, dict) or event.get("type") != "shift.show":
        return None
    raw = " ".join(str(event.get("short") or "").split())
    short = UNNAMED if not raw or _id_like(raw) else _clean(raw, 24)
    lane = event.get("lane") if event.get("lane") in LANES else ""
    state = _clean(event.get("state"), 200)
    url = event.get("pr_url")
    pr_url = pr_link(url)
    ref = str(event.get("ref") or short)
    return {"kind": "ticket", "key": "ticket:" + ref, "short": short, "lane": lane,
            "lane_word": LANE_WORDS.get(lane, ""), "state": state, "level": level(lane, state),
            "pr_url": pr_url, "pr": "PR #" + pr_url.rsplit("/", 1)[1] if pr_url else None}


class Follower:
    """The feed's new lines, as events (dicts), from where it was when this started."""

    def __init__(self, path, report=None):
        self.path = path
        self.fh = None
        self.ino = None
        self.buf = b""
        self.errors = 0                 # reads and opens that failed (a missing feed is not one)
        self.error = None               # the last one, as said
        self.report = report or (lambda msg: print(msg, file=sys.stderr, flush=True))
        self._open(from_end=True)

    def _fail(self, e):
        """A feed that can't be read is said, once until it changes, and counted every time:
        the call screen is never left quietly stale."""
        self.errors += 1
        msg = f"event feed {self.path}: {e.__class__.__name__}: {e.strerror or e}"
        if msg != self.error:
            self.error = msg
            self.report(msg)

    def _open(self, from_end):
        self.fh, self.ino = None, None
        try:
            fh = open(self.path, "rb")
            if from_end:
                fh.seek(0, 2)
        except FileNotFoundError:       # not written yet: VECTOR makes it with his first event
            return
        except OSError as e:
            self._fail(e)
            return
        self.fh, self.ino = fh, os.fstat(fh.fileno()).st_ino
        self.buf = b""

    def _read(self, limit=READ_MAX):
        if not self.fh:
            return b""
        try:
            return self.fh.read(limit)
        except OSError as e:
            self._fail(e)
            return b""

    def _drain(self):
        """All that is left in the file being read (a rotated file is never written again)."""
        parts = []
        while True:
            chunk = self._read()
            if not chunk:
                return b"".join(parts)
            parts.append(chunk)

    def poll(self):
        """Events added since the last poll (whole lines only; a half-written line waits)."""
        data = self._read()
        try:
            st = os.stat(self.path)
        except FileNotFoundError:
            st = None
        except OSError as e:
            self._fail(e)
            st = None
        if self.fh is None:
            if st is not None:                       # the feed appeared: all of it is new
                self._open(from_end=False)
                data = self._read()
        elif st is None or st.st_ino != self.ino:    # rotated: all of the old file's rest, then the new one
            data += self._drain()
            self.fh.close()
            self._open(from_end=False)
            data += self._read()
        elif st.st_size < self.fh.tell():            # cut short: start again from its top
            self.fh.seek(0)
            self.buf = b""
            data = self._read()
        self.buf += data
        *lines, self.buf = self.buf.split(b"\n")
        out = []
        for line in lines:
            try:
                e = json.loads(line.decode(errors="replace"))
            except ValueError:
                continue
            if isinstance(e, dict):
                out.append(e)
        return out

    def close(self):
        if self.fh:
            self.fh.close()
            self.fh = None


def follow(f, show, stop, every=0.25):
    """Until `stop` (a threading.Event) is set: each new `shift.show` the Follower `f` reads
    goes to show(projection)."""
    try:
        while not stop.wait(every):
            for e in f.poll():
                spec = ticket(e)
                if spec:
                    show(spec)
    finally:
        f.close()
