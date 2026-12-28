#!/usr/bin/env python3
"""VECTOR's local memory (holo/vector/memory.py): an edited note is the same note, a replaced one is not.

    python3 tools/test-memory-identity.py

The case (vector#111, found in the review of vector#34): a note is known by its id and creation time.
Another writer deletes it and files a different note in its place, copying its id, text and time but
with another kind. "correct that" and "forget that" must refuse the replacement (it is not the note
VECTOR filed), while an edit of the same note (its text changed in place, id, time and kind kept)
still passes. The replacement is made the way another process would make it: its own SQLite
connection, a real delete and insert, the full-text index kept in step (as memory.LocalMemory._add and
_delete do). Real SQLite in a throwaway home; no model is called: the embedding endpoint refuses every
call, as the real one does when it can't be reached (memory.embed raises from urllib). Exit 1 on any
failure.

numpy: none of these paths uses it (every embedding call fails first, and no note has an embedding).
Where numpy is not installed (a machine without CI's install step), a placeholder module stands in
that refuses every use: any attribute raises AttributeError and is recorded, and the last check fails
if anything was touched, so a path that needed numpy can't pass quietly. With numpy installed, the
real one is used.

The reproduction (vector#111): run this file against the code before the fix, e.g.
    rm -rf /tmp/memid-before && mkdir -p /tmp/memid-before/tools && git archive 658aaee holo | tar -x -C /tmp/memid-before
    cp tools/test-memory-identity.py /tmp/memid-before/tools/ && python3 /tmp/memid-before/tools/test-memory-identity.py
and the three replacement checks fail; the edit check passes.
"""
import os
import sqlite3
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
TMP = tempfile.mkdtemp(prefix="vector-memory-identity-")
HOME = os.path.join(TMP, "home")
os.makedirs(HOME)
os.environ.update(HOME=HOME, XDG_STATE_HOME=os.path.join(HOME, ".local/state"),
                  XDG_CONFIG_HOME=os.path.join(HOME, ".config"), XDG_RUNTIME_DIR=os.path.join(TMP, "run"))
os.makedirs(os.environ["XDG_RUNTIME_DIR"])
sys.path.insert(0, REPO)

try:                                   # CI: no bromigos-core, so no private overlay module; an empty one,
    import bromigos_private  # noqa: F401   as on a fresh clone (holo/private.py), as test-memory.py does
except ImportError:
    with open(os.path.join(TMP, "bromigos_private.py"), "w") as f:
        f.write("def data(): return {}\ndef present(): return False\ndef get(key, default=None): return default\n"
                "def url(name, path='', default=''): return default\ndef vault(name, default=''): return default\n"
                "def vault_root(default=''): return default\ndef lan_domain(default=''): return default\n"
                "def path(name, default=''): return default\nPATH = ''\n")
    sys.path.insert(0, TMP)

NUMPY_TOUCHED = None                   # None: the real numpy; a list: the placeholder, and what was asked of it
try:
    import numpy  # noqa: F401
except ImportError:
    NUMPY_TOUCHED = []

    class NoNumpy(types.ModuleType):
        """numpy, not installed: refuses every use, and records it."""

        def __getattr__(self, name):
            if not name.startswith("__"):
                NUMPY_TOUCHED.append(name)
            raise AttributeError(f"numpy is not installed (numpy.{name})")

    sys.modules["numpy"] = NoNumpy("numpy")

from holo.vector import memory  # noqa: E402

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


def notes():
    con = sqlite3.connect(memory.DB)
    try:
        return sorted(con.execute("SELECT id, content, kind, created FROM notes").fetchall())
    finally:
        con.close()


def replace(key, kind):
    """Another process: delete the note `key` and file another in its place, same id, text and time."""
    con = sqlite3.connect(memory.DB)
    try:
        nid, created = key
        content, = con.execute("SELECT content FROM notes WHERE id = ? AND created IS ?", (nid, created)).fetchone()
        con.execute("INSERT INTO notes_fts (notes_fts, rowid, content) VALUES ('delete', ?, ?)", (nid, content))
        con.execute("DELETE FROM notes WHERE id = ? AND created IS ?", (nid, created))
        con.execute("INSERT INTO notes (id, content, kind, created, emb) VALUES (?, ?, ?, ?, NULL)",
                    (nid, content, kind, created))
        con.execute("INSERT INTO notes_fts (rowid, content) VALUES (?, ?)", (nid, content))
        con.commit()
    finally:
        con.close()


def edit(key, text):
    """Another process: change the note `key`'s text in place (the same row: id, time and kind kept)."""
    con = sqlite3.connect(memory.DB)
    try:
        nid, created = key
        old, = con.execute("SELECT content FROM notes WHERE id = ? AND created IS ?", (nid, created)).fetchone()
        con.execute("INSERT INTO notes_fts (notes_fts, rowid, content) VALUES ('delete', ?, ?)", (nid, old))
        con.execute("UPDATE notes SET content = ? WHERE id = ? AND created IS ?", (text, nid, created))
        con.execute("INSERT INTO notes_fts (rowid, content) VALUES (?, ?)", (nid, text))
        con.commit()
    finally:
        con.close()


NOTE = "The boiler service is booked with Hartley Plumbing on Tuesday"
EDITED = "The boiler service is booked with Hartley Plumbing on Wednesday"
CORRECTION = "The heating engineer now comes on Friday morning instead"

# ---------------------------------------------------------------- a replacement under "that"
store("replaced")
m = memory.LocalMemory()
m.embed = offline
m.remember(NOTE, "plan")
key = m.last_written[0]
replace(key, "preference")
before = notes()
ok(before == [(key[0], NOTE, "preference", key[1])], "the replacement copies the note's id, text and time", str(before))
r = m.correct("that", CORRECTION)
ok(r.get("ok") is False and notes() == before,
   "a replacement with the same id, text and time but another kind fails the identity check",
   f"{r} {notes()}")
r = m.forget("that")
ok(r.get("ok") is False and notes() == before, "forget that refuses the replacement and leaves it in place",
   f"{r} {notes()}")

# ---------------------------------------------------------------- an edit under "that"
store("edited")
m = memory.LocalMemory()
m.embed = offline
m.remember(NOTE, "plan")
key = m.last_written[0]
edit(key, EDITED)
r = m.correct("that", CORRECTION)
got = notes()
ok(r.get("ok") is True and r.get("corrected") == EDITED and (key[0], EDITED, "plan", key[1]) in got
   and any(c == CORRECTION and k == "plan" for _, c, k, _ in got),
   "an edit of the same note passes the identity check", f"{r} {got}")

# ---------------------------------------------------------------- a replacement after the note was found by its words
# correct() finds the note (full text: the endpoint refuses), then asks the endpoint to embed the correction;
# the other writer replaces the note in between, so the check inside the write sees the replacement.
store("found-then-replaced")
m = memory.LocalMemory()
found = {}


def replace_on_second_call(texts, timeout=5.0):
    found["calls"] = found.get("calls", 0) + 1
    if found["calls"] == 2:                    # the correction's own embedding: the note was found already
        replace(found["key"], "preference")
    raise OSError("model endpoint unreachable")


m.embed = offline
m.remember(NOTE, "plan")
m.remember("Sir takes his tea without sugar", "preference")
con = sqlite3.connect(memory.DB)
found["key"] = con.execute("SELECT id, created FROM notes WHERE content = ?", (NOTE,)).fetchone()
con.close()
m.embed = replace_on_second_call
before_count = len(notes())
r = m.correct("Hartley Plumbing boiler", CORRECTION)
got = notes()
ok(found.get("calls") == 2 and r.get("ok") is False and len(got) == before_count
   and (found["key"][0], NOTE, "preference", found["key"][1]) in got,
   "a note found by its words and replaced before the write is not corrected", f"{found} {r} {got}")

if NUMPY_TOUCHED is not None:
    ok(not NUMPY_TOUCHED, "numpy not installed: the placeholder was never used, so no path needed numpy",
       str(sorted(set(NUMPY_TOUCHED))))

print("\nall passed" if not BAD[0] else f"\n{BAD[0]} failed")
sys.exit(1 if BAD[0] else 0)
