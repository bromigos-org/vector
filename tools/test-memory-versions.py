#!/usr/bin/env python3
"""Versions of VECTOR's local memory (holo/vector/memory_versions.py and memory.py), in a throwaway home.

    python3 tools/test-memory-versions.py

Covers: `bromigos-holo memory consolidate` (the module's command line) writes a new version, makes
it current and never changes the old file; `memory use N` switches back, and a store that's
already open (a running VECTOR) follows it with the original notes exactly; a fresh install
(nothing filed yet) can consolidate and switch back; "forget that" and the embedding backfill never
touch another note that has the same id in another version; a store left with a hot journal (a
crash mid-write) is consolidated and listed from a private copy, the source and its journal left
byte for byte; `memory versions` waits for a write it overlaps; and consolidation while an open
reader would recover that hot journal itself. Real SQLite and real file locks throughout; no model
is called (the backfill case replaces the embedding call, see there). Exit 1 on any failure.
"""
import hashlib
import os
import site
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
TMP = tempfile.mkdtemp(prefix="vector-memory-versions-test-")
HOME = os.path.join(TMP, "home")
os.makedirs(HOME)
# The packages installed with `pip install --user` (numpy, in CI) live under the real HOME:
# kept for the child processes, whose HOME is the test's own.
os.environ.setdefault("PYTHONUSERBASE", site.getuserbase())
os.environ.update(HOME=HOME, XDG_STATE_HOME=os.path.join(HOME, ".local/state"),
                  XDG_CONFIG_HOME=os.path.join(HOME, ".config"))
sys.path.insert(0, REPO)

try:                                   # CI: no bromigos-core, so no private overlay module; an empty one,
    import bromigos_private  # noqa: F401   as on a fresh clone (holo/private.py), the same as test-attach.py's
except ImportError:
    with open(os.path.join(TMP, "bromigos_private.py"), "w") as f:
        f.write("def data(): return {}\ndef present(): return False\ndef get(key, default=None): return default\n"
                "def url(name, path='', default=''): return default\ndef vault(name, default=''): return default\n"
                "def vault_root(default=''): return default\ndef lan_domain(default=''): return default\n"
                "def path(name, default=''): return default\nPATH = ''\n")
    sys.path.insert(0, TMP)

import numpy as np  # noqa: E402

from holo.vector import memory  # noqa: E402
from holo.vector import memory_versions as versions  # noqa: E402

BAD = [0]


def ok(cond, what, detail=""):
    print(f"{'pass' if cond else 'FAIL'}  {what}" + (f"  ({detail})" if detail and not cond else ""))
    BAD[0] += not cond


def case(name=None):
    """A store of its own for each case; the first, the default one (the command line's)."""
    d = os.path.join(HOME, ".local/share/bromigos", *([name] if name else []))
    os.makedirs(d, exist_ok=True)
    memory.DB = os.path.join(d, "vector-memory.sqlite")
    return memory.DB


def rows(path):
    con = sqlite3.connect(path)
    try:
        return con.execute("SELECT id, content, kind, created, emb FROM notes ORDER BY id").fetchall()
    finally:
        con.close()


def sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def cli(*args):
    env = dict(os.environ, PYTHONPATH=os.pathsep.join([REPO, TMP]))
    return subprocess.run([sys.executable, "-m", "holo.vector.memory_versions", *args], cwd=REPO, env=env,
                          capture_output=True, text=True, timeout=60)


def store_dir():
    return os.path.dirname(memory.DB)


CRASH = r"""
import os, sqlite3, sys
con = sqlite3.connect(sys.argv[1])
con.execute("CREATE TABLE IF NOT EXISTS pad (x TEXT)")
con.commit()
con.execute("PRAGMA cache_size = 1")            # spill pages into the file before the commit
con.execute("BEGIN")
con.execute("UPDATE notes SET content = 'uncommitted ' || content")
for i in range(3000):                             # pushes the notes' changed page out to the file
    con.execute("INSERT INTO pad VALUES (?)", ("x" * 300,))
os._exit(0)                                       # a crash mid-write: no commit, no rollback
"""


def crash_mid_write(path):
    """Leave path with a hot journal and pages of an uncommitted write in the file."""
    before = sha(path)
    subprocess.run([sys.executable, "-c", CRASH, path], check=True, timeout=60)
    hot = os.path.exists(path + "-journal") and os.path.getsize(path + "-journal") > 0
    ok(hot and sha(path) != before, "the crash left a hot journal and uncommitted pages in the file")


# ---------------------------------------------------------------- consolidate, then switch back
ok(memory.DB == os.path.join(HOME, ".local/share/bromigos/vector-memory.sqlite"),   # as imported, before case()
   "version 1 is the store as it always was", memory.DB)
case()
m = memory.LocalMemory()
for text in ("Sir takes his tea without sugar", "sir takes his  TEA without sugar", "The den lights dim at ten",
             "Sir takes his tea without sugar"):
    m._add(text, "preference", None)
v1 = versions.path_of(1)
before, before_sha = rows(v1), sha(v1)
r = cli("consolidate")
ok(r.returncode == 0 and "use 1" in r.stdout, "consolidate succeeds and says how to undo it", r.stdout + r.stderr)
ok(versions.versions() == [1, 2] and versions.current() == 2, "consolidate makes version 2 and uses it",
   f"{versions.versions()} {versions.current()}")
v2 = rows(versions.path_of(2))
ok([x[1] for x in v2] == ["Sir takes his tea without sugar", "The den lights dim at ten"],
   "version 2 keeps one note per text, the earliest", str(v2))
ok([x[0] for x in v2] == [1, 3], "the notes kept keep their ids", str([x[0] for x in v2]))
ok(sha(v1) == before_sha, "version 1's file is unchanged")
ok(len(m._rows()) == 2, "an open store follows the switch to version 2 without a restart")
got = m._fts("tea sugar", 5)
ok(len(got) == 1, "version 2's full-text index matches its notes", str(got))
r = cli("versions")
ok(r.returncode == 0 and "*   2      2 notes" in r.stdout and "    1      4 notes" in r.stdout,
   "versions lists both, their notes and the one in force", r.stdout + r.stderr)
r = cli("use", "1")
ok(r.returncode == 0 and versions.current() == 1, "use 1 switches back", r.stdout + r.stderr)
ok(sorted(m._rows(), key=lambda x: x[0]) == [(i, c, k, e, t) for i, c, k, t, e in before],
   "the open store reads the original notes exactly after the switch back")
ok(len(m._fts("tea sugar", 5)) == 3, "and searches them")
r = cli("use", "7")
ok(r.returncode == 1 and versions.current() == 1, "use refuses a version that doesn't exist", r.stdout + r.stderr)
ok(cli("use").returncode == 2 and cli("consolidate", "now").returncode == 2, "a wrong command prints the usage")
ok(oct(os.stat(versions.path_of(2)).st_mode & 0o777) == "0o600" and
   oct(os.stat(versions._pointer(memory.DB)).st_mode & 0o777) == "0o600", "the new version and pointer are private")
ok(not [f for f in os.listdir(store_dir()) if f.startswith(".vector-memory-") or f.endswith((".part", ".tmp"))],
   "no scratch files are left beside the store", str(os.listdir(store_dir())))

# ---------------------------------------------------------------- a fresh install
case("fresh")
r = versions.consolidate()
ok(r["ok"] and r["from"] == 1 and r["to"] == 2 and r["before"] == 0, "a fresh install consolidates into version 2", str(r))
ok(versions.use(1)["ok"] and versions.current() == 1, "and can switch back to version 1")
m = memory.LocalMemory()
m._add("The first note filed", "note", None)
ok(len(rows(versions.path_of(1))) == 1 and rows(versions.path_of(2)) == [], "notes then go to version 1")

# ---------------------------------------------------------------- the same id in two versions
case("same-id")
m = memory.LocalMemory()
m.embed = lambda texts, timeout=5.0: (_ for _ in ()).throw(OSError("endpoint unreachable"))   # as when it's down
m.remember("Sir parks in bay two")
m.remember("The printer is on the shelf")
versions.consolidate()
m.remember("Version two's third note")         # id 3 in version 2
versions.use(1)
m.remember("Version one's third note")         # id 3 in version 1, another note
versions.use(2)
out = m.forget("that")
ok(not out["ok"] and [x[1] for x in rows(versions.path_of(2))][-1] == "Version two's third note",
   "forget that, after a switch, leaves the other version's note with the same id", str(out))
versions.use(1)
out = m.forget("that")
ok(out["ok"] and len(rows(versions.path_of(1))) == 2, "and still forgets the note in its own version", str(out))

# the backfill embeds notes in one version; the switch happens while the endpoint answers
versions.use(1)
m.remember("Version one's new third note")    # id 3 again in version 1, no embedding
versions.use(1)


def embed_during_switch(texts, timeout=5.0):
    """memory.embed's shape (unit float32 rows, one per text), with a switch to version 2 meanwhile."""
    versions.use(2)
    e = np.ones((len(texts), 4), np.float32)
    return e / np.linalg.norm(e, axis=1, keepdims=True)


m.embed = embed_during_switch
m._backfill()
v2 = {x[0]: x for x in rows(versions.path_of(2))}
ok(v2[3][4] is None, "the backfill leaves another note with the same id in the other version alone")
ok(v2[1][4] is not None, "and embeds the same note (same id and time) where it is", str(v2[1]))

# ---------------------------------------------------------------- a hot journal: private copies only
case("hot")
m = memory.LocalMemory()
for text in ("Sir's car is blue", "The cat is called Pixel", "Movie night is Friday"):
    m._add(text, "note", None)
m.db.close()
m.db = m.path = None
v1 = versions.path_of(1)
crash_mid_write(v1)
src, jnl = sha(v1), sha(v1 + "-journal")
info = {v["version"]: v["notes"] for v in versions.listing()}
ok(info == {1: 3}, "versions counts the committed notes of a store with a hot journal", str(info))
r = versions.consolidate()
got = rows(versions.path_of(2))
ok(r["before"] == 3 and len(got) == 3 and not any("uncommitted" in x[1] for x in got),
   "consolidation writes the committed notes only", str(r))
ok(sha(v1) == src and os.path.exists(v1 + "-journal") and sha(v1 + "-journal") == jnl,
   "the source and its journal are left byte for byte")

# ---------------------------------------------------------------- a write overlapping a listing
case("list-overlap")
m = memory.LocalMemory()
for text in ("One note", "Two notes", "Three notes"):
    m._add(text, "note", None)
started, hold = threading.Event(), 0.6


def slow_write():
    with m._op() as db:
        db.execute("INSERT INTO notes (content, kind, created) VALUES ('Four notes', 'note', ?)", (time.time(),))
        started.set()
        time.sleep(hold)
        db.commit()


t = threading.Thread(target=slow_write)
t.start()
started.wait(5)
t0 = time.monotonic()
info = {v["version"]: v["notes"] for v in versions.listing()}
waited = time.monotonic() - t0
t.join()
ok(info == {1: 4}, "versions counts the write it overlapped, once committed", str(info))
ok(waited >= hold / 2, "versions waited for the write to finish", f"{waited:.2f} s")

# ---------------------------------------------------------------- consolidation while a reader has it open
case("reader")
reader = memory.LocalMemory()
for text in ("Sir runs on Sundays", "The boiler is serviced in May", "Pixel eats at six"):
    reader._add(text, "note", None)
crash_mid_write(versions.path_of(1))   # the reader is open and idle; its next read would recover the journal
real_copy, seen = versions.shutil.copyfile, {}


def copy_then_read(a, b, *k, **kw):
    """After the database is copied and before its journal is, the open reader reads."""
    out = real_copy(a, b, *k, **kw)
    if a == versions.path_of(1) and "t" not in seen:
        seen["t"] = threading.Thread(target=lambda: seen.setdefault("rows", reader._rows()))
        seen["t"].start()
        seen["t"].join(0.5)
        seen["during"] = "rows" in seen
    return out


versions.shutil.copyfile = copy_then_read
try:
    r = versions.consolidate()
finally:
    versions.shutil.copyfile = real_copy
seen["t"].join(10)
try:
    got = rows(versions.path_of(2))
except sqlite3.DatabaseError as e:
    got = [("error", str(e))]
ok(not seen["during"], "the reader waits while consolidation copies the store")
ok(len(got) == 3 and not any("uncommitted" in str(x[1]) for x in got),
   "the new version holds the committed notes only", f"{len(got)} rows")
ok(len(seen.get("rows", [])) == 3 and not any("uncommitted" in x[1] for x in seen["rows"]),
   "the reader then reads the committed notes")

# ---------------------------------------------------------------- a version number used again
case("reused")
m = memory.LocalMemory()
m._add("Sir's bike is in the shed", "note", None)
versions.consolidate()
ok(len(m._rows()) == 1, "an open store reads version 2")      # holds version 2's file open
os.unlink(versions.path_of(2))                                   # someone deletes version 2: 1 is in force
memory.LocalMemory()._add("Filed in version one after the delete", "note", None)
versions.consolidate()                                           # a new version 2, from version 1
got = [x[1] for x in m._rows()]
ok(len(got) == 2, "the open store reads the new version 2, not the deleted file it had open", str(got))
m._add("Filed in the new version two", "note", None)
ok("Filed in the new version two" in [x[1] for x in rows(versions.path_of(2))],
   "and writes to the new file", str(rows(versions.path_of(2))))

# ---------------------------------------------------------------- a deleted version's journal left behind
case("stale-journal")
m = memory.LocalMemory()
for text in ("Sir's umbrella is by the door", "The bins go out on Tuesday"):
    m._add(text, "note", None)
versions.consolidate()
m._add("Filed in version two", "note", None)
m.db.close()
m.db = m.path = None
crash_mid_write(versions.path_of(2))                             # a crashed write on version 2
stale = versions.path_of(2) + "-journal"
jnl = sha(stale)
os.unlink(versions.path_of(2))                                   # then someone deletes version 2, not its journal
r = versions.consolidate()                                       # from version 1 again
new = versions.path_of(r["to"])
ok(not any(os.path.exists(new + side) for side in versions.SIDE),
   "a new version never sits beside a deleted version's journal", f"version {r['to']}: {os.listdir(store_dir())}")
try:
    got = [x[1] for x in memory.LocalMemory()._rows()]
except sqlite3.DatabaseError as e:
    got = [f"error: {e}"]
ok(sorted(got) == ["Sir's umbrella is by the door", "The bins go out on Tuesday"],
   "and reads exactly the notes it was made from", str(got))
ok(os.path.exists(stale) and sha(stale) == jnl, "the left-over journal is not touched")

# ---------------------------------------------------------------- forget while another writer replaces the note
case("forget-race")
m = memory.LocalMemory()
m.embed = lambda texts, timeout=5.0: (_ for _ in ()).throw(OSError("endpoint unreachable"))
m.remember("Sir's spare key is under the mat")
nid, created = m.last_written[0]
other = sqlite3.connect(versions.path_of(1), timeout=0.2)        # another process's connection
race = {}


class Interleave:
    """m's connection; after forget's check, before its delete, the other connection replaces the note
    under the same id."""

    def __init__(self, con):
        self.con = con

    def execute(self, sql, *a):
        if "VALUES ('delete'" in sql and "tried" not in race:
            race["tried"] = True
            try:
                other.execute("INSERT INTO notes_fts (notes_fts, rowid, content) VALUES ('delete', ?, ?)",
                              (nid, "Sir's spare key is under the mat"))
                other.execute("DELETE FROM notes WHERE id = ?", (nid,))
                other.execute("INSERT INTO notes (id, content, kind, created) VALUES (?, ?, 'note', ?)",
                              (nid, "The other writer's note", created + 1))
                other.execute("INSERT INTO notes_fts (rowid, content) VALUES (?, ?)", (nid, "The other writer's note"))
                other.commit()
                race["replaced"] = True
            except sqlite3.OperationalError:                    # locked: forget's write transaction holds it
                other.rollback()
                race["replaced"] = False
        return self.con.execute(sql, *a)

    def __getattr__(self, name):
        return getattr(self.con, name)


m.db = Interleave(m.db)
try:
    out = m.forget("that")
except sqlite3.DatabaseError as e:              # without one write transaction: the index's delete goes wrong
    out = {"ok": False, "error": str(e)}
left = [x[1] for x in rows(versions.path_of(1))]
ok(race.get("tried") and not (race["replaced"] and "The other writer's note" not in left),
   "forget never deletes a note another writer put under the same id meanwhile", f"{race} {left} {out}")
ok(out["ok"] and "Sir's spare key is under the mat" not in left, "and forgets its own note", f"{out} {left}")
try:
    other.execute("INSERT INTO notes_fts (notes_fts, rank) VALUES ('integrity-check', 1)")   # against notes
    fts_ok = True
except sqlite3.DatabaseError:
    fts_ok = False
ok(fts_ok, "the full-text index still matches the notes")
other.close()

# ---------------------------------------------------------------- blank notes are not duplicates
case("blank")
m = memory.LocalMemory()
for text in ("   ", "Lunch is at noon", "lunch is  at noon", " \t "):
    m._add(text, "note", None)
r = versions.consolidate()
got = [x[1] for x in rows(versions.path_of(2))]
ok(got == ["   ", "Lunch is at noon", " \t "] and r["merged"] == 1,
   "consolidation merges only the duplicate, and keeps notes with no words", f"{got} {r}")

print(f"\n{'all passed' if not BAD[0] else f'{BAD[0]} FAILED'}")
sys.exit(1 if BAD[0] else 0)
