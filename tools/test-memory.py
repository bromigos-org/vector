#!/usr/bin/env python3
"""Tests for corrections in VECTOR's own memory (holo/vector/memory.py, LocalMemory):
a corrected note keeps its original words and links to the note that replaced it.
Offline, in a throwaway home. Nothing is faked: vector.toml points the model endpoint at
a closed port on this machine, so the real embed() fails as it does when the endpoint is
down, and notes are filed without an embedding (memory.py's own fallback).

    python3 tools/test-memory.py

1. correct() files a new note; the original row (words, kind, time, embedding) is the same
   byte for byte, the original links to the correction and the correction links back.
2. The links survive reopening the store, and an older store without the table gains it.
3. Refused, with nothing written: a note already corrected, a missing id, a non-integer id,
   a quote that isn't the note's words, too little text. A correction of a correction chains.
4. Links are by id, not by words: of two notes with the same words, only the one named is
   corrected.
5. Forgetting either end removes its links; a later note that reuses the id has none, and a
   correction sent with the old id and the old words is refused.
6. remember, forget and recall work as before.
"""
import os
import socket
import sqlite3
import sys
import tempfile

tmp = tempfile.mkdtemp(prefix="vector-memory-")
os.environ.update(HOME=tmp, XDG_CONFIG_HOME=os.path.join(tmp, "config"), XDG_DATA_HOME=os.path.join(tmp, "data"),
                  XDG_STATE_HOME=os.path.join(tmp, "state"), XDG_RUNTIME_DIR=os.path.join(tmp, "run"))
os.environ.pop("VECTOR_API_KEY", None)
os.makedirs(os.path.join(tmp, "run"))
os.makedirs(os.path.join(tmp, "config/bromigos/vector"))
with socket.socket() as s:                 # a port nothing listens on: the endpoint is down
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
with open(os.path.join(tmp, "config/bromigos/vector/vector.toml"), "w") as f:
    f.write(f'[llm]\nbase_url = "http://127.0.0.1:{port}/v1"\n\n[memory]\nbackend = "local"\n')

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
try:                                   # CI: no bromigos-core, so no private overlay module; an empty one (test-attach.py)
    import bromigos_private  # noqa: F401
except ImportError:
    with open(os.path.join(tmp, "bromigos_private.py"), "w") as f:
        f.write("def data(): return {}\ndef present(): return False\ndef get(key, default=None): return default\n"
                "def url(name, path='', default=''): return default\ndef vault(name, default=''): return default\n"
                "def vault_root(default=''): return default\ndef lan_domain(default=''): return default\n"
                "def path(name, default=''): return default\nPATH = ''\n")
    sys.path.insert(0, tmp)
from holo.vector import memory  # noqa: E402

memory.AUDIT = os.path.join(tmp, "state/vector-audit.log")
DB = os.path.join(tmp, "data/vector-memory.sqlite")

bad = 0


def ok(cond, what, detail=""):
    global bad
    print(f"{'pass' if cond else 'FAIL'}  {what}" + (f" — {detail}" if detail else ""))
    bad += 0 if cond else 1


def row(m, nid):
    return m.db.execute("SELECT id, content, kind, created, emb FROM notes WHERE id = ?", (nid,)).fetchone()


def count(m):
    return (m.db.execute("SELECT count(*) FROM notes").fetchone()[0],
            m.db.execute("SELECT count(*) FROM corrections").fetchone()[0])


def newest(m):
    return m.db.execute("SELECT max(id) FROM notes").fetchone()[0]


mem = memory.LocalMemory(DB)
try:
    mem.embed(["probe"], timeout=1.0)
    ok(False, "the model endpoint is down for these tests")
except Exception as e:
    ok(True, "the model endpoint is down for these tests", type(e).__name__)

# 1 ---------------------------------------------------------------- the original stays, linked both ways
QUOTE = "The standup is at 9:30 on Tuesdays, says the team page."
mem.remember(QUOTE, kind="rule")
orig = newest(mem)
# the endpoint is down, so give the original an embedding as _backfill would once it's up: the
# snapshot below then shows a correction leaves it in place, not just that it stays empty
mem.db.execute("UPDATE notes SET emb = ? WHERE id = ?", (bytes(range(16)), orig))
mem.db.commit()
before = row(mem, orig)
out = mem.correct(orig, "The standup moved to 10:00 on Tuesdays.")
ok(out.get("ok") is True and out.get("corrects") == orig, "correct() files the correction", str(out))
fix = out.get("id")
ok(fix is not None and fix != orig, "the correction is a new note, not the original rewritten", f"{orig} -> {fix}")
ok(row(mem, orig) == before, "the original row is unchanged: words, kind, time, embedding")
ok(row(mem, orig)[4] == bytes(range(16)), "the original keeps its embedding")
ok(row(mem, orig)[1] == QUOTE, "the original keeps its source quote word for word")
a, b = mem.note(orig), mem.note(fix)
ok(a["corrected_by"] == fix and a["corrects"] is None, "the original links to its correction", str(a))
ok(b["corrects"] == orig and b["corrected_by"] is None, "the correction links back to the original", str(b))
ok(b["content"] == "The standup moved to 10:00 on Tuesdays." and b["kind"] == "rule",
   "the correction has its own words and the original's kind", str(b))
ok(mem.last_written == [fix], "the last thing filed is the correction", str(mem.last_written))
ok(mem.db.execute("SELECT rowid FROM notes_fts WHERE notes_fts MATCH '\"10\"'").fetchall() == [(fix,)],
   "the correction is in the full-text index")
with open(memory.AUDIT) as f:
    log = f.read()
ok(f'"tool": "memory.correct", "id": {orig}, "correction": {fix}' in log, "the audit log has the correction and its links")

# 2 ---------------------------------------------------------------- persistence and older stores
mem2 = memory.LocalMemory(DB)
ok(mem2.note(orig)["corrected_by"] == fix and mem2.note(fix)["corrects"] == orig, "the links survive reopening")
OLD = os.path.join(tmp, "data/old.sqlite")
with sqlite3.connect(OLD) as c:
    c.executescript("""
        CREATE TABLE notes (id INTEGER PRIMARY KEY, content TEXT NOT NULL, kind TEXT, created REAL, emb BLOB);
        CREATE VIRTUAL TABLE notes_fts USING fts5(content, content='notes', content_rowid='id');
        INSERT INTO notes (content, kind, created) VALUES ('filed before corrections existed', 'note', 1.0);
        INSERT INTO notes_fts (rowid, content) VALUES (1, 'filed before corrections existed');
    """)
old = memory.LocalMemory(OLD)
out = old.correct(1, "filed again, corrected")
ok(out.get("ok") and old.note(1)["corrected_by"] == out["id"] and old.note(1)["content"] ==
   "filed before corrections existed", "a store from before corrections gains them and keeps its notes", str(out))

# 3 ---------------------------------------------------------------- refusals write nothing; chains
n0 = count(mem)
out = mem.correct(orig, "The standup is at 11:00 now.")
ok(out.get("ok") is False and str(fix) in out.get("detail", "") and count(mem) == n0,
   "a note already corrected is refused, naming its correction", str(out))
out = mem.correct(99999, "Nothing has this id at all.")
ok(out.get("ok") is False and count(mem) == n0, "a missing id is refused", str(out))
out = mem.correct(fix, "The standup moved again, to 10:30.", quote="The standup is at 9:30 on Tuesdays.")
ok(out.get("ok") is False and count(mem) == n0, "a quote that isn't the note's words is refused", str(out))
try:                                       # the third positional argument is kind, so quote is by keyword only
    mem.correct(fix, "The standup moved again, to 10:30.", "rule", "The standup is at 9:30 on Tuesdays.")
    ok(False, "a quote passed by position is refused, not taken as something else")
except TypeError:
    ok(count(mem) == n0, "a quote passed by position is refused, not taken as something else")
for wrong in (str(orig), True, None, float(orig)):
    try:
        mem.correct(wrong, "A correction with a bad id.")
        ok(False, f"a {type(wrong).__name__} id is refused")
    except ValueError:
        ok(count(mem) == n0, f"a {type(wrong).__name__} id is refused")
try:
    mem.correct(fix, "  no ")
    ok(False, "too little text is refused")
except ValueError:
    ok(count(mem) == n0, "too little text is refused")
out = mem.correct(fix, "The standup moved again, to 10:30.", quote="The standup moved to 10:00 on Tuesdays.")
fix2 = out.get("id")
c = mem.note(fix)
ok(out.get("ok") and c["corrects"] == orig and c["corrected_by"] == fix2 and mem.note(fix2)["corrects"] == fix,
   "a correction of a correction chains: original -> first -> second", str(c))
ok(row(mem, orig) == before, "the original is still unchanged")

# 4 ---------------------------------------------------------------- by id, not by words
SAME = "The office plant needs water on Fridays."
mem.remember(SAME)
first = newest(mem)
mem.remember(SAME)
second = newest(mem)
out = mem.correct(second, "The office plant needs water on Mondays.")
ok(out.get("ok") and mem.note(second)["corrected_by"] == out["id"] and mem.note(first)["corrected_by"] is None,
   "of two notes with the same words, only the one named is corrected")

# 5 ---------------------------------------------------------------- forgetting either end
out = mem.correct(first, "The office plant is watered by the cleaners.")
plant = out["id"]
gone = mem.forget("that")
ok(gone.get("ok") and row(mem, plant) is None, "forget(\"that\") takes back the correction just filed", str(gone))
ok(mem.note(first)["corrected_by"] is None and mem.note(first)["content"] == SAME,
   "its original is uncorrected again and keeps its words")
ok(mem.db.execute("SELECT count(*) FROM corrections WHERE original = ? OR correction = ?",
                  (plant, plant)).fetchone()[0] == 0, "no link names the forgotten note")
mem.remember("A note filed after the forgetting, about lunch.")
reused = newest(mem)
ok(reused == plant, "the later note reuses the forgotten note's id, so the next checks exercise reuse",
   f"id {reused} (forgotten was {plant})")
ok(mem.note(reused)["corrects"] is None and mem.note(reused)["corrected_by"] is None,
   "a later note that reuses the id has no links", f"id {reused} (forgotten was {plant})")
out = mem.correct(reused, "The plant correction, sent to the old id.", quote="The office plant is watered by the cleaners.")
ok(out.get("ok") is False and mem.note(reused)["corrected_by"] is None,
   "a correction meant for the forgotten note, by its old id and words, doesn't land on the note that reused it", str(out))
ok(mem._delete(orig) == QUOTE and mem.note(fix)["corrects"] is None and mem.note(fix)["corrected_by"] == fix2,
   "forgetting an original removes only its own link")

# 6 ---------------------------------------------------------------- the rest as before
mem.remember("My bike is a green gravel bike.")
lines, stats = mem.recall("what colour is my bike", budget=2.0)
ok(stats["recall_source"] == "text" and "My bike is a green gravel bike." in lines, "recall finds notes by text",
   str(stats))
out = mem.forget("gravel bike")
ok(out.get("ok") and "green gravel" in out.get("forgot", ""), "forget by words still works", str(out))

print(f"\n{'all passed' if not bad else f'{bad} failed'}")
sys.exit(1 if bad else 0)
