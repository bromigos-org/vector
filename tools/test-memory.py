#!/usr/bin/env python3
"""VECTOR's local memory (holo/vector/memory.py): a corrected note is recalled as its correction.

    python3 tools/test-memory.py

The case (vector#61): the host files a note, then corrects it once. Searching for words that only the
original holds returns the correction, and never the original. Covered on both of recall's paths:
full text (the model endpoint can't embed, as offline) and embeddings, and after a consolidation
(memory_versions.py) has merged a copy of the corrected note. Real SQLite in a throwaway
home; no model is called. Exit 1 on any failure.

The embedding endpoint is replaced (see `offline` and `Embedder`): offline it refuses every call, as
the real one does when it can't be reached (memory.embed, holo/vector/memory.py, raises from
urllib); online it returns what memory.embed returns, one unit float32 row per input text, in order.
"""
import os
import sqlite3
import sys
import tempfile
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
TMP = tempfile.mkdtemp(prefix="vector-memory-test-")
HOME = os.path.join(TMP, "home")
os.makedirs(HOME)
os.environ.update(HOME=HOME, XDG_STATE_HOME=os.path.join(HOME, ".local/state"),
                  XDG_CONFIG_HOME=os.path.join(HOME, ".config"), XDG_RUNTIME_DIR=os.path.join(TMP, "run"))
os.makedirs(os.environ["XDG_RUNTIME_DIR"])
sys.path.insert(0, REPO)

try:                                   # CI: no bromigos-core, so no private overlay module; an empty one,
    import bromigos_private  # noqa: F401   as on a fresh clone (holo/private.py), as test-memory-versions.py does
except ImportError:
    with open(os.path.join(TMP, "bromigos_private.py"), "w") as f:
        f.write("def data(): return {}\ndef present(): return False\ndef get(key, default=None): return default\n"
                "def url(name, path='', default=''): return default\ndef vault(name, default=''): return default\n"
                "def vault_root(default=''): return default\ndef lan_domain(default=''): return default\n"
                "def path(name, default=''): return default\nPATH = ''\n")
    sys.path.insert(0, TMP)

import numpy as np  # noqa: E402

from holo.vector import memory  # noqa: E402
from holo.vector import memory_versions  # noqa: E402

BAD = [0]


def ok(cond, what, detail=""):
    print(f"{'pass' if cond else 'FAIL'}  {what}" + (f"  ({detail})" if detail and not cond else ""))
    BAD[0] += not cond


def store(name):
    d = os.path.join(HOME, ".local/share/bromigos", name)
    os.makedirs(d, exist_ok=True)
    memory.DB = os.path.join(d, "vector-memory.sqlite")
    return memory.DB


def offline(texts, timeout=5.0):
    raise OSError("model endpoint unreachable")      # what urlopen raises with no endpoint


class Embedder:
    """memory.embed's shape: one unit float32 row per text, in order. A bag of hashed words, so texts
    that share words are close and texts that share none are not."""
    DIM = 256

    def __call__(self, texts, timeout=5.0):
        if not texts:
            raise ValueError("no input")
        m = np.zeros((len(texts), self.DIM), np.float32)
        for i, t in enumerate(texts):
            for w in "".join(c if c.isalnum() else " " for c in t.lower()).split():
                m[i, zlib.crc32(w.encode()) % self.DIM] += 1
        return m / np.maximum(np.linalg.norm(m, axis=1, keepdims=True), 1e-9)


ORIGINAL = "The boiler service is booked with Hartley Plumbing on Tuesday"
CORRECTION = "The heating engineer now comes on Friday morning instead"
OTHER = "Sir takes his tea without sugar"
QUERY = "Hartley Plumbing boiler Tuesday"            # only the original holds these words

# ---------------------------------------------------------------- full text (offline)
store("text")
m = memory.LocalMemory()
m.embed = offline
m.remember(OTHER, "preference")
m.remember(ORIGINAL, "plan")
lines, stats = m.recall(QUERY)
ok(lines == [ORIGINAL] and stats["recall_source"] == "text", "before the correction, the original is recalled",
   f"{lines} {stats}")
r = m.correct("that", CORRECTION)
ok(r.get("ok") is True, "a note is corrected once", str(r))
lines, stats = m.recall(QUERY)
ok(CORRECTION in lines and ORIGINAL not in lines,
   "recall by the original's words returns the correction and excludes the original", f"{lines} {stats}")
ok(stats["recalled"] == len(lines) == 1, "the correction is recalled once", f"{lines} {stats}")
lines, _ = m.recall("heating engineer Friday")
ok(lines == [CORRECTION], "the correction's own words recall it once", str(lines))
lines, _ = m.recall("tea sugar")
ok(lines == [OTHER], "a note that was never corrected is recalled as it is", str(lines))
con = sqlite3.connect(memory.DB)
kinds = dict(con.execute("SELECT content, kind FROM notes").fetchall())
con.close()
ok(kinds.get(ORIGINAL) == "plan" and kinds.get(CORRECTION) == "plan",
   "the original is kept as it was, and the correction is filed under its kind", str(kinds))

# ---------------------------------------------------------------- the link, both ways (vector#34)
con = sqlite3.connect(memory.DB)
orig_key = con.execute("SELECT id, created FROM notes WHERE content = ?", (ORIGINAL,)).fetchone()
con.close()
fixed_key = m.last_written[0]
was, now = m.links(tuple(orig_key)), m.links(fixed_key)
ok(was is not None and was["content"].encode() == ORIGINAL.encode() and was["kind"] == "plan",
   "the original's quote is kept byte for byte", str(was))
ok(was["corrected_by"] is not None and (was["corrected_by"]["id"], was["corrected_by"]["created"]) == tuple(fixed_key)
   and was["corrected_by"]["content"] == CORRECTION, "the original links to its correction", str(was))
ok([(c["id"], c["created"], c["content"]) for c in now["corrects"]] == [(orig_key[0], orig_key[1], ORIGINAL)]
   and now["corrected_by"] is None, "the correction links back to the original", str(now))
ok(m.links((10 ** 9, 0.0)) is None, "a note that isn't there has no links")

# ---------------------------------------------------------------- by description, and nothing to correct
r = m.correct("nothing like this was ever filed zzz", "Whatever it was is wrong")
ok(r.get("ok") is False, "correcting what isn't there files nothing", str(r))
con = sqlite3.connect(memory.DB)
n = con.execute("SELECT count(*) FROM notes").fetchone()[0]
con.close()
ok(n == 3, "and leaves the notes as they were", str(n))

# ---------------------------------------------------------------- embeddings
store("embedded")
m = memory.LocalMemory()
m.embed = Embedder()
m.remember(OTHER, "preference")
m.remember(ORIGINAL, "plan")
lines, stats = m.recall(QUERY)
ok(lines == [ORIGINAL] and stats["recall_source"] == "local", "embedded: before the correction, the original",
   f"{lines} {stats}")
r = m.correct("Hartley Plumbing boiler", CORRECTION)
ok(r.get("ok") is True, "embedded: the note found by its description is corrected", str(r))
lines, stats = m.recall(QUERY)
ok(lines == [CORRECTION] and stats["recall_source"] == "local",
   "embedded: recall by the original's words returns the correction and excludes the original", f"{lines} {stats}")

# ---------------------------------------------------------------- consolidation keeps the correction
# The original is filed twice; the copy filed last is the one corrected. Consolidation merges the copy into
# the earlier note, so the link has to move with it, or the original comes back.
store("consolidated")
m = memory.LocalMemory()
m.embed = offline
m.remember(ORIGINAL, "plan")
m.remember(OTHER, "preference")
m.remember(ORIGINAL.lower(), "plan")
ok(m.correct("that", CORRECTION).get("ok") is True, "consolidated: the later copy of the note is corrected")
r = memory_versions.consolidate()
ok(r["merged"] == 1 and memory_versions.current() == 2, "consolidated: the copy is merged into a new version", str(r))
lines, _ = m.recall(QUERY)
ok(lines == [CORRECTION],
   "consolidated: recall by the original's words returns the correction and excludes the original", str(lines))
ok(memory_versions.use(1)["ok"] and sorted(m.recall(QUERY)[0]) == sorted([ORIGINAL, CORRECTION]),
   "consolidated: version 1 is as it was (its first copy was never corrected)")

# ---------------------------------------------------------------- consolidation, a correction only in case
# The host fixes a name's spelling and nothing else. Consolidation's rule (ignore case and spacing) makes
# the two one note, the earlier kept; the corrected spelling must be what that note says afterwards.
store("case-only")
m = memory.LocalMemory()
m.embed = offline
m.remember(ORIGINAL.lower(), "plan")
ok(m.correct("that", ORIGINAL).get("ok") is True, "consolidated, case only: the note's spelling is corrected")
ok(m.recall(QUERY)[0] == [ORIGINAL], "consolidated, case only: before, the corrected spelling is recalled")
r = memory_versions.consolidate()
ok(r["merged"] == 1, "consolidated, case only: the two are merged into one note", str(r))
lines, _ = m.recall(QUERY)
ok(lines == [ORIGINAL], "consolidated, case only: the corrected spelling is recalled, not the original's", str(lines))

# A chain that comes back to the original's words in a new spelling: A, corrected to B, corrected to A'.
store("case-chain")
m = memory.LocalMemory()
m.embed = offline
m.remember(ORIGINAL.lower(), "plan")
m.correct("that", CORRECTION)
m.correct("that", ORIGINAL)
memory_versions.consolidate()
ok(m.recall(QUERY)[0] == [ORIGINAL] and m.recall("heating engineer Friday")[0] == [ORIGINAL],
   "consolidated, case only: a chain back to the original's words recalls its last spelling",
   f"{m.recall(QUERY)[0]} {m.recall('heating engineer Friday')[0]}")

# The correction's words were already filed, earlier and in another case, as a note of their own.
# Consolidation merges the correction into that older note; the correction's spelling must survive.
store("case-older")
m = memory.LocalMemory()
m.embed = offline
m.remember(CORRECTION.lower(), "plan")
m.remember(ORIGINAL, "plan")
ok(m.correct("that", CORRECTION).get("ok") is True, "consolidated, older copy: the note is corrected")
r = memory_versions.consolidate()
ok(r["merged"] == 1, "consolidated, older copy: the correction is merged into the older note", str(r))
lines, _ = m.recall(QUERY)
ok(lines == [CORRECTION],
   "consolidated, older copy: recall by the original's words returns the correction as written", str(lines))

# ---------------------------------------------------------------- one snapshot for a full-text recall
# Another process forgets the correction between recall's hit query and its reads of the links. The real
# forget (LocalMemory._delete) runs on its own connection, with SQLite's busy timeout set to 0.2 s: while
# recall's read transaction holds the store, its commit waits that long and then fails with
# sqlite3.OperationalError "database is locked" (any other error fails the test). The forget is then
# made again once recall is done, as a caller retrying it would.
store("snapshot")
m = memory.LocalMemory()
m.embed = offline
m.remember(ORIGINAL, "plan")
m.correct("that", CORRECTION)
fixed = m.last_written[0]
other = memory.LocalMemory()
other.embed = offline
with other._op() as db:
    db.execute("PRAGMA busy_timeout = 200")
race = {}


class Between:
    """m's connection: after the full-text hit query, before the next read, the other forgets."""

    def __init__(self, con):
        self.con = con

    def execute(self, sql, *a):
        if race.get("hits") and "tried" not in race:
            race["tried"] = True
            try:
                race["forgot"] = other._delete(fixed) is not None
            except sqlite3.OperationalError as e:           # locked: recall's read transaction holds it
                if "database is locked" not in str(e):
                    raise
                race["forgot"] = False
        cur = self.con.execute(sql, *a)
        if "MATCH" in sql:
            race["hits"] = True
        return cur

    def __getattr__(self, name):
        return getattr(self.con, name)


m.db = Between(m.db)
lines, _ = m.recall("Hartley Plumbing boiler Tuesday heating engineer Friday")      # both notes' words
m.db = m.db.con
ok(race.get("tried") and not (ORIGINAL in lines and CORRECTION in lines),
   "a forget between the hit query and the link reads does not return both notes", f"{lines} {race}")
ok(lines == [CORRECTION], "the recall in flight returns the correction alone", f"{lines} {race}")
ok(race.get("forgot") is False, "the forget waited 0.2 s for recall's snapshot and failed as locked", str(race))
ok(other._delete(fixed) is not None, "the forget, made again once recall is done, succeeds")
ok(m.recall(QUERY)[0] == [ORIGINAL], "once the correction is forgotten, the original is recalled again")

print("\nall passed" if not BAD[0] else f"\n{BAD[0]} failed")
sys.exit(1 if BAD[0] else 0)
