"""Versions of VECTOR's local memory store: a clean-up never changes the store in force.

  bromigos-holo memory consolidate   tidy the current version into a new one, and use it
  bromigos-holo memory versions      every version, its notes, and which one is in force
  bromigos-holo memory use N         switch to version N (undo a consolidation: use the one before)

Version 1 is the store as it always was (~/.local/share/bromigos/vector-memory.sqlite); version
N > 1 is vector-memory.vN.sqlite beside it. The number in force is in vector-memory.current (no
file: 1). LocalMemory (memory.py) reads it on every operation, so a running VECTOR follows a
switch without a restart.

Consolidation merges notes that say the same thing (the same words, ignoring case and spacing):
the earliest is kept, with its id, kind and time, and an embedding from a duplicate when it has
none. It writes a new file and never opens the old one for writing.

The fence: vector-memory.lock, an flock. Every LocalMemory operation, opening the store included,
holds it shared; consolidate, versions, use and snapshot hold it exclusive while they copy the
store or move the pointer. A store left with a hot journal (a crash mid-write) is copied with its
journal, under the fence, and recovered on the private copy: the source and its journal are never
touched, and no reader can recover it while the copy is taken.
"""
import contextlib
import fcntl
import os
import re
import shutil
import sqlite3
import sys
import tempfile
import time

DB = os.path.expanduser("~/.local/share/bromigos/vector-memory.sqlite")
SCHEMA = """
    CREATE TABLE IF NOT EXISTS notes (id INTEGER PRIMARY KEY, content TEXT NOT NULL, kind TEXT,
                                      created REAL, emb BLOB);
    CREATE VIRTUAL TABLE IF NOT EXISTS notes_fts USING fts5(content, content='notes', content_rowid='id');
"""
SIDE = ("-journal", "-wal", "-shm")           # SQLite's files beside a database


def _stem(base):
    return base[:-len(".sqlite")] if base.endswith(".sqlite") else base


def path_of(n, base=None):
    """The file of version n."""
    base = base or DB
    return base if int(n) == 1 else f"{_stem(base)}.v{int(n)}.sqlite"


def _pointer(base):
    return _stem(base) + ".current"


@contextlib.contextmanager
def fence(exclusive=False, base=None):
    """The version fence (see above). Not re-entrant: never take it twice in one thread."""
    base = base or DB
    os.makedirs(os.path.dirname(base), exist_ok=True)
    fd = os.open(_stem(base) + ".lock", os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH)
        yield
    finally:
        os.close(fd)                            # releases the lock


def versions(base=None):
    """The version numbers, in order. 1 is always one (an empty store until it's written)."""
    base = base or DB
    d, name = os.path.split(_stem(base))
    pat = re.compile(re.escape(name) + r"\.v(\d+)\.sqlite$")
    try:
        found = {int(m.group(1)) for m in map(pat.match, os.listdir(d)) if m}
    except OSError:
        found = set()
    return sorted({1} | {n for n in found if n > 1})


def current(base=None):
    """The version in force: the pointer's, when that version exists, else 1."""
    base = base or DB
    try:
        with open(_pointer(base)) as f:
            n = int(f.read().strip())
    except (OSError, ValueError):
        return 1
    return n if n in versions(base) else 1


def _set_current(n, base):
    tmp = _pointer(base) + ".tmp"
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        f.write(f"{int(n)}\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, _pointer(base))


def _private_copy(src, tmp, name):
    """Copy a store and its journal into tmp (the fence held). None when there's no store."""
    if not os.path.exists(src):
        return None
    dst = os.path.join(tmp, name)
    for side in ("",) + SIDE:
        if os.path.exists(src + side):
            shutil.copyfile(src + side, dst + side)
            os.chmod(dst + side, 0o600)
    return dst


def _open_copy(path):
    """Open a private copy: SQLite rolls back a hot journal here, on the copy."""
    con = sqlite3.connect(path)
    con.execute("SELECT count(*) FROM sqlite_master").fetchone()
    return con


def _notes(con):
    if not con.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'notes'").fetchone():
        return []
    return con.execute("SELECT id, content, kind, created, emb FROM notes ORDER BY created, id").fetchall()


def _tmpdir(base):
    os.makedirs(os.path.dirname(base), exist_ok=True)
    return tempfile.TemporaryDirectory(dir=os.path.dirname(base), prefix=".vector-memory-")   # 0700


def tidy(rows):
    """The notes a consolidation keeps: one per distinct text (see above)."""
    kept, seen = [], {}
    for nid, content, kind, created, emb in rows:
        key = " ".join((content or "").lower().split())
        if not key:
            continue
        if key in seen:
            i = seen[key]
            if kept[i][4] is None and emb is not None:
                kept[i] = kept[i][:4] + (emb,)
            continue
        seen[key] = len(kept)
        kept.append((nid, content, kind, created, emb))
    return kept


def consolidate(base=None):
    """Tidy the version in force into a new version and make it current. The old one is left as it is."""
    base = base or DB
    with _tmpdir(base) as tmp:
        with fence(True, base):
            was = current(base)
            n = max(versions(base)) + 1
            copy = _private_copy(path_of(was, base), tmp, "source.sqlite")
            rows = []
            if copy:
                con = _open_copy(copy)
                try:
                    rows = _notes(con)
                finally:
                    con.close()
            kept = tidy(rows)
            dst = path_of(n, base)
            part = os.path.join(tmp, "new.sqlite")
            con = sqlite3.connect(part)
            try:
                con.executescript(SCHEMA)
                con.executemany("INSERT INTO notes (id, content, kind, created, emb) VALUES (?, ?, ?, ?, ?)", kept)
                con.execute("INSERT INTO notes_fts (notes_fts) VALUES ('rebuild')")
                con.commit()
            finally:
                con.close()
            os.chmod(part, 0o600)
            shutil.move(part, dst + ".part")      # same directory as the store, so the rename is atomic
            os.replace(dst + ".part", dst)
            _set_current(n, base)
    return {"ok": True, "from": was, "to": n, "before": len(rows), "after": len(kept),
            "merged": len(rows) - len(kept)}


def use(n, base=None):
    """Switch to version n."""
    base = base or DB
    n = int(n)
    with fence(True, base):
        have = versions(base)
        if n not in have:
            return {"ok": False, "detail": f"no memory version {n} (there are {', '.join(map(str, have))})"}
        was = current(base)
        _set_current(n, base)
    return {"ok": True, "from": was, "to": n}


def listing(base=None):
    """Every version: its number, notes, file time and whether it's in force. The copies are taken
    under the fence (a write can't land halfway through one) and counted after it."""
    base = base or DB
    with _tmpdir(base) as tmp:
        with fence(True, base):
            now = current(base)
            snap = [(n, _private_copy(path_of(n, base), tmp, f"v{n}.sqlite"),
                     os.path.getmtime(path_of(n, base)) if os.path.exists(path_of(n, base)) else None)
                    for n in versions(base)]
        out = []
        for n, copy, mtime in snap:
            notes = 0
            if copy:
                con = _open_copy(copy)
                try:
                    notes = len(_notes(con))
                finally:
                    con.close()
            out.append({"version": n, "notes": notes, "current": n == now, "file": path_of(n, base),
                        "modified": time.strftime("%Y-%m-%d %H:%M", time.localtime(mtime)) if mtime else None})
    return out


def snapshot(dst, base=None):
    """A consistent copy of the version in force at dst (the evals' scratch store). False: no store yet."""
    base = base or DB
    with _tmpdir(base) as tmp:
        with fence(True, base):
            copy = _private_copy(path_of(current(base), base), tmp, "snap.sqlite")
        if not copy:
            return False
        src, out = _open_copy(copy), sqlite3.connect(dst)
        try:
            src.backup(out)
        finally:
            src.close()
            out.close()
    os.chmod(dst, 0o600)
    return True


USAGE = "bromigos-holo memory versions|consolidate|use N"


def main(argv):
    verb = argv[0] if argv else "versions"
    if verb in ("versions", "list", "status") and len(argv) <= 1:
        for v in listing():
            print(f"{'*' if v['current'] else ' '} {v['version']:>3}  {v['notes']:>5} notes  "
                  f"{v['modified'] or 'not written yet'}")
        return 0
    if verb == "consolidate" and len(argv) == 1:
        r = consolidate()
        print(f"memory version {r['to']} made from version {r['from']}: {r['before']} notes, "
              f"{r['merged']} duplicates merged, {r['after']} kept. "
              f"Undo: bromigos-holo memory use {r['from']}")
        return 0
    if verb == "use" and len(argv) == 2 and argv[1].isdigit():
        r = use(int(argv[1]))
        if not r["ok"]:
            print(r["detail"], file=sys.stderr)
            return 1
        print(f"memory version {r['to']} in force (was {r['from']})")
        return 0
    print(USAGE, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
