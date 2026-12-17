"""Versions of VECTOR's local memory store: a clean-up never changes the store in force.

  bromigos-holo memory consolidate   tidy the current version into a new one, and use it
  bromigos-holo memory versions      every version, its notes, and which one is in force
  bromigos-holo memory use N         switch to version N (undo a consolidation: use the one before)
  bromigos-holo memory corrections [HOURS]   the nightly view: what was corrected in the last day (or HOURS)

Version 1 is the store as it always was (~/.local/share/bromigos/vector-memory.sqlite); version
N > 1 is vector-memory.vN.sqlite beside it. The number in force is in vector-memory.current (no
file: 1). Which file is in force, its schema and the fence live in memory.py (protected code);
this module only uses them. LocalMemory reads the pointer on every operation, so a running VECTOR
follows a switch without a restart.

Consolidation merges notes that say the same thing (the same words, ignoring case and spacing):
the earliest is kept, with its id, kind and time, and an embedding from a duplicate when it has
none. A correction (memory.py, corrections) is carried to the notes kept: each note's newest
correction moves with it to the note it was merged into, and links to where its correction was merged.
A note a correction was merged into (the note it corrects, when only the case or spacing changed, or
an older note with the same words) takes its text, so the corrected spelling is what is recalled.
It writes a new file and never opens the old one for writing. The new number is one that no file
uses, a deleted version's journal or WAL included: SQLite would apply those to the new file.

The fence: vector-memory.lock, an flock. Every LocalMemory operation, opening the store included,
holds it shared; consolidate, versions, use and snapshot hold it exclusive while they copy the
store or move the pointer. A store left with a hot journal (a crash mid-write) is copied with its
journal, under the fence, and recovered on the private copy: the source and its journal are never
touched, and no reader can recover it while the copy is taken.
"""
import math
import os
import re
import shutil
import sqlite3
import sys
import tempfile
import time

from . import memory
from .memory import SCHEMA, _pointer, current, fence, path_of, set_current as _set_current, versions  # noqa: F401

SIDE = ("-journal", "-wal", "-shm")           # SQLite's files beside a database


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


def _links(con):
    if not con.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'corrections'").fetchone():
        return []
    return con.execute("SELECT old_id, old_created, new_id, new_created FROM corrections "
                       "ORDER BY new_created, new_id").fetchall()


def _tmpdir(base):
    os.makedirs(os.path.dirname(base), exist_ok=True)
    return tempfile.TemporaryDirectory(dir=os.path.dirname(base), prefix=".vector-memory-")   # 0700


def tidy(rows):
    """The notes a consolidation keeps: one per distinct text (see above)."""
    kept, seen = [], {}
    for nid, content, kind, created, emb in rows:
        key = " ".join((content or "").lower().split())
        if not key:                             # a blank note has nothing to match: kept as it is
            kept.append((nid, content, kind, created, emb))
            continue
        if key in seen:
            i = seen[key]
            if kept[i][4] is None and emb is not None:
                kept[i] = kept[i][:4] + (emb,)
            continue
        seen[key] = len(kept)
        kept.append((nid, content, kind, created, emb))
    return kept


def carry(links, rows, kept):
    """The kept notes and the corrections that hold among them. Each note's newest correction (as
    recall finds it, memory._corrected) is mapped to the kept note with its text (tidy's rule); a kept
    note takes the newest correction of any note merged into it. A kept note a correction was merged
    into takes the newest such correction's text, and its embedding when it has one, so the spelling the
    host corrected to is what is recalled, whether that note is the one corrected (only the case or
    spacing changed: no link is left) or an older note with the same words."""
    def norm(content):
        return " ".join((content or "").lower().split())

    def newer(a, b):
        return b is None or (a[1] or 0, a[0]) > (b[1] or 0, b[0])

    keep = {norm(r[1]): (r[0], r[3]) for r in kept if norm(r[1])}
    by = {(r[0], r[3]): r for r in rows}
    to = {k: keep.get(norm(r[1]), k) for k, r in by.items()}
    nxt = {(o, oc): (n, nc) for o, oc, n, nc in links}
    text = {k: r[1] for k, r in by.items()}
    best, spelt = {}, {}
    for k in by:
        fid, _, fc = memory._corrected([(k[0], text[k], k[1])], nxt.get, text.get)[0]
        final = (fid, fc)
        if final == k:
            continue
        if newer(final, best.get(to[k])):
            best[to[k]] = final
        if newer(final, spelt.get(to[final])):
            spelt[to[final]] = final
    out = [(*k, *to[final]) for k, final in best.items() if to[final] != k]
    take = {k: by[final] for k, final in spelt.items()}
    now = []
    for nid, content, kind, created, emb in kept:
        c = take.get((nid, created))
        now.append((nid, c[1], kind, created, c[4] if c[4] is not None else emb) if c else
                   (nid, content, kind, created, emb))
    return now, out


def consolidate(base=None):
    """Tidy the version in force into a new version and make it current. The old one is left as it is."""
    base = base or memory.DB
    with _tmpdir(base) as tmp:
        with fence(True, base):
            was = current(base)
            n = max(versions(base)) + 1
            while any(os.path.exists(path_of(n, base) + side) for side in ("", ".part") + SIDE):
                n += 1                          # a deleted version's journal: SQLite would apply it to ours
            copy = _private_copy(path_of(was, base), tmp, "source.sqlite")
            rows, links = [], []
            if copy:
                con = _open_copy(copy)
                try:
                    rows, links = _notes(con), _links(con)
                finally:
                    con.close()
            kept, carried = carry(links, rows, tidy(rows))
            dst = path_of(n, base)
            part = os.path.join(tmp, "new.sqlite")
            con = sqlite3.connect(part)
            try:
                con.executescript(SCHEMA)
                con.executemany("INSERT INTO notes (id, content, kind, created, emb) VALUES (?, ?, ?, ?, ?)", kept)
                con.execute("INSERT INTO notes_fts (notes_fts) VALUES ('rebuild')")
                con.executemany("INSERT INTO corrections (old_id, old_created, new_id, new_created) VALUES (?, ?, ?, ?)",
                                carried)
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
    base = base or memory.DB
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
    base = base or memory.DB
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
    base = base or memory.DB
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


USAGE = "bromigos-holo memory versions|consolidate|use N|corrections [HOURS]"


def _hours(arg):
    """HOURS as given on the command line: plain ASCII digits with an optional fraction, more than 0
    and finite. None for anything else (a superscript, another script's digits, nan, inf, a sign)."""
    if not re.fullmatch(r"[0-9]+(\.[0-9]+)?", arg):
        return None
    hours = float(arg)
    return hours if math.isfinite(hours) and hours > 0 else None


def corrections(hours=24):
    """The nightly view as text: each correction of the last `hours`, its time and kind, the original
    quote as filed and the correction (memory.LocalMemory.corrections)."""
    got = memory.LocalMemory().corrections(hours=hours)
    if not got:
        return [f"no memories corrected in the last {hours:g} hours"]
    out = []
    for c in got:
        when = time.strftime("%Y-%m-%d %H:%M", time.localtime(c["correction"]["created"]))
        out += [f"{when}  {c['kind'] or 'note'}", f"  was: {c['original']['content']}",
                f"  now: {c['correction']['content']}"]
    return out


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
    if verb == "corrections" and len(argv) <= 2:
        hours = _hours(argv[1]) if len(argv) == 2 else 24
        if hours is not None:
            print("\n".join(corrections(hours)))
            return 0
    print(USAGE, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
