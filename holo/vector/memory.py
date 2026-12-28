"""VECTOR's long-term memory: one interface, a local store by default.

  recall(query, k, budget) -> (lines, stats)   the hot path, never longer than `budget` s
  remember(text, kind)     -> {"ok", ...}       returns at once
  forget(what)             -> {"ok", ...}       "" or "that": the last thing filed
  correct(what, text)      -> {"ok", ...}       file text as the correction of a note (found as forget finds it)
  links(key)               -> {...} or None     a note as filed, the correction it got and the note it corrects
  corrections(since, hours) -> [{...}]          the nightly view: the last day's corrections, each with its original
  summarize(turns)                              end of a conversation: keep its durable facts
  warm(), refresh(), last_written

Memory() picks the store: vector.toml [memory] backend = "auto" (default) | "local" |
a plugin's name. auto takes the first store a plugin registered (the operator's Gnosis,
docs/plugins.md), else LocalMemory: SQLite in ~/.local/share/bromigos/vector-memory.sqlite
with embeddings from the model endpoint (llm.py; recall by cosine), falling back to
full-text search when the endpoint can't embed in time. The local store is versioned: a
consolidation (memory_versions.py) writes a new version, and switching back undoes it. Which file is
in force, its schema and the fence are here, in protected code (see "Versions" below). Each
operation holds the versions' shared fence and uses the version in force, so a running VECTOR
follows a switch; a note is known by its id and creation time, never its id alone, because the
same id can name another note in another version. A note VECTOR filed or found (last_written, the
note "forget that" or "correct that" names) also carries its kind (Key): a note filed in its place
under the same id, text and time but with another kind is a replacement and fails the check, while
an edit of the note itself (its text, its embedding) passes.

A correction is a note of its own, linked to the note it corrects (corrections: old id and time ->
new id and time). The original is kept as it was; recall returns the newest correction in its
place, whichever of the two matched, and never the original while its correction exists. The link
reads both ways (links): from the original to the correction that replaced it, and from the
correction back to the note it corrects, each with its text exactly as filed and its time, so what
was known before a correction stays citable.

Every remember, forget, recall and search is written to the audit log with the text
hashed and truncated, never in full. Protected safety code (guard.py).
"""
import contextlib
import fcntl
import hashlib
import json
import os
import re
import sqlite3
import ssl
import threading
import time
import urllib.request

import numpy as np

from . import llm

AUDIT = os.path.expanduser("~/.local/state/bromigos/vector-audit.log")
DB = os.path.expanduser("~/.local/share/bromigos/vector-memory.sqlite")   # version 1; in force: current()
CA = os.path.expanduser("~/.config/homelab/homelab-ca.crt")
RECALL_BUDGET = 0.2
MIN_SCORE = 0.45


# ---------------------------------------------------------------------- Versions
# Version 1 is DB, the store as it always was; version N > 1 is vector-memory.vN.sqlite beside it.
# The number in force is in vector-memory.current (no file, or a version that doesn't exist: 1).
# The fence is vector-memory.lock, an flock: every LocalMemory operation, opening the store
# included, holds it shared; memory_versions.py holds it exclusive while it copies a store or
# moves the pointer.
SCHEMA = """
    CREATE TABLE IF NOT EXISTS notes (id INTEGER PRIMARY KEY, content TEXT NOT NULL, kind TEXT,
                                      created REAL, emb BLOB);
    CREATE VIRTUAL TABLE IF NOT EXISTS notes_fts USING fts5(content, content='notes', content_rowid='id');
    CREATE TABLE IF NOT EXISTS corrections (old_id INTEGER NOT NULL, old_created REAL, new_id INTEGER NOT NULL,
                                            new_created REAL, PRIMARY KEY (old_id, old_created));
"""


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


def set_current(n, base=None):
    """Put version n in force (the exclusive fence held)."""
    base = base or DB
    tmp = _pointer(base) + ".tmp"
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        f.write(f"{int(n)}\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, _pointer(base))


def _identity(path):
    try:
        st = os.stat(path)
    except OSError:
        return None
    return st.st_dev, st.st_ino


def digest(text):
    t = (text or "").strip()
    return {"sha1": hashlib.sha1(t.encode()).hexdigest()[:12], "head": t[:40], "chars": len(t)}


def audit(what, **kw):
    os.makedirs(os.path.dirname(AUDIT), exist_ok=True)
    with open(AUDIT, "a") as f:
        f.write(json.dumps({"t": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "tool": f"memory.{what}", **kw}) + "\n")


def ssl_ctx():
    return ssl.create_default_context(cafile=CA) if os.path.exists(CA) else ssl.create_default_context()


def embed(texts, timeout=5.0, ctx=None):
    """Unit embeddings for texts from the model endpoint (llm.py)."""
    req = urllib.request.Request(llm.url("/embeddings"),
                                 data=json.dumps({"model": llm.embed_model(), "input": texts, "user": "vector-memory"}).encode(),
                                 headers={"Authorization": "Bearer " + llm.key(), "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout, context=ctx or ssl_ctx()) as r:
        data = json.load(r)["data"]
    m = np.array([d["embedding"] for d in sorted(data, key=lambda d: d["index"])], np.float32)
    return m / np.maximum(np.linalg.norm(m, axis=1, keepdims=True), 1e-9)


def _settings():
    try:
        import tomllib

        from ..paths import conf
        with open(conf("vector.toml"), "rb") as f:
            return tomllib.load(f).get("memory", {}) or {}
    except (OSError, ValueError):
        return {}


def Memory():  # noqa: N802  (called like the class it used to be)
    """The store in force (see above)."""
    from . import plugins
    plugins.load()
    want = str(_settings().get("backend", "auto"))
    if want == "auto":
        want = next(iter(plugins.MEMORY), "local")
    if want != "local" and want in plugins.MEMORY:
        try:
            return plugins.MEMORY[want]()
        except Exception as e:
            audit("backend", ok=False, backend=want, err=f"{type(e).__name__}: {str(e)[:100]}")
    return LocalMemory()


@contextlib.contextmanager
def _snapshot(db):
    """Reads in one SQLite read transaction: every SELECT inside sees the same state of the store."""
    db.execute("BEGIN")
    try:
        yield
    finally:
        db.rollback()                           # a read: nothing to keep


class Key(tuple):
    """A note as VECTOR filed or found it: (id, created), as every key is, plus its kind. It unpacks
    and compares as (id, created); the identity check (_same) also holds the kind to the note's."""

    def __new__(cls, nid, created, kind):
        k = super().__new__(cls, (nid, created))
        k.kind = kind
        return k


def _same(key):
    """The identity check: SQL and its parameters matching the note `key` names. (id, created) always;
    the kind too when the key is a Key, so a replacement under the same id, text and time with another
    kind is not taken for the note. An edit keeps all three and passes."""
    if isinstance(key, Key):
        return "id = ? AND created IS ? AND kind IS ?", (key[0], key[1], key.kind)
    return "id = ? AND created IS ?", (key[0], key[1])


def _corrected(hits, link, note):
    """hits [(id, content, created)] with each corrected note replaced by its newest correction, once
    each, in order. link(key) gives the correction's key, note(key) its text (None: gone, as after a
    forget; that link is ignored). Keys are (id, created), all read from one version."""
    out, seen = [], set()
    for nid, content, created in hits:
        key, path, text = (nid, created), {(nid, created)}, content
        while True:
            nxt = link(key)
            nxt = tuple(nxt) if nxt else None
            if nxt is None or nxt in path:
                break
            t = note(nxt)
            if t is None:
                break
            key, text = nxt, t
            path.add(key)
        if key not in seen:
            seen.add(key)
            out.append((key[0], text, key[1]))
    return out


class LocalMemory:
    """SQLite on this machine: notes, their embeddings, and a full-text index. With no path, the
    version in force (Versions, above); with one, that file alone (the evals' scratch copy)."""

    def __init__(self, path=None):
        self.fixed = path
        self.path = self.db = self.ident = None
        self.lock = threading.Lock()
        self.ctx = ssl_ctx()
        self.last_written = None               # [Key (id, created; its kind)] of the last note filed
        self.backend = "local"
        with self._op():
            pass

    def _open(self, path):
        if self.db is not None:
            self.db.close()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        new = not os.path.exists(path)
        self.db = sqlite3.connect(path, check_same_thread=False)
        if new:
            os.chmod(path, 0o600)
        self.db.executescript(SCHEMA)
        self.path, self.ident = path, _identity(path)

    @contextlib.contextmanager
    def _op(self):
        """One store operation: the thread lock, the shared version fence, the version in force."""
        with self.lock, (contextlib.nullcontext() if self.fixed else fence()):
            path = self.fixed or path_of(current())
            if path != self.path or _identity(path) != self.ident:   # another version, or the file replaced
                self._open(path)
            try:
                yield self.db
            except BaseException:
                self.db.rollback()             # never leave a write open outside the fence
                raise

    def embed(self, texts, timeout=5.0):
        return embed(texts, timeout, self.ctx)

    # ------------------------------------------------------------------ plumbing
    def _rows(self):
        with self._op() as db:
            return db.execute("SELECT id, content, kind, emb, created FROM notes").fetchall()

    def _add(self, text, kind, emb):
        with self._op() as db:
            created = time.time()
            cur = db.execute("INSERT INTO notes (content, kind, created, emb) VALUES (?, ?, ?, ?)",
                             (text, kind, created, emb.astype(np.float32).tobytes() if emb is not None else None))
            db.execute("INSERT INTO notes_fts (rowid, content) VALUES (?, ?)", (cur.lastrowid, text))
            db.commit()
            return Key(cur.lastrowid, created, kind)

    def _delete(self, key):
        nid, created = key
        where, args = _same(key)
        with self._op() as db:
            db.execute("BEGIN IMMEDIATE")      # the check and the delete in one write transaction
            row = db.execute(f"SELECT content FROM notes WHERE {where}", args).fetchone()
            if row:
                db.execute("INSERT INTO notes_fts (notes_fts, rowid, content) VALUES ('delete', ?, ?)", (nid, row[0]))
                db.execute("DELETE FROM notes WHERE id = ? AND created IS ?", (nid, created))
            db.commit()
            return row[0] if row else None

    def _backfill(self):
        """Embed notes filed while the endpoint couldn't (in the background)."""
        with self._op() as db:
            todo = db.execute("SELECT id, created, content FROM notes WHERE emb IS NULL LIMIT 64").fetchall()
        if not todo:
            return
        try:
            embs = self.embed([c for _, _, c in todo], timeout=15)
        except Exception:
            return
        with self._op() as db:                 # the version may have changed meanwhile: match id and time
            for (nid, created, _), e in zip(todo, embs):
                db.execute("UPDATE notes SET emb = ? WHERE id = ? AND created IS ? AND emb IS NULL",
                           (e.astype(np.float32).tobytes(), nid, created))
            db.commit()

    def _fts(self, query, k, corrected=True):
        """Full-text hits [(id, content, created)], with the note's kind after them when not corrected.
        corrected: each corrected note given as its newest
        correction, the links and notes read in the same fence (the same version) and the same read
        transaction (one snapshot) as the hits, so a forget meanwhile can't show both a note and its
        correction."""
        words = [w for w in "".join(c if c.isalnum() else " " for c in query.lower()).split() if len(w) > 2][:12]
        if not words:
            return []
        q = " OR ".join(f'"{w}"' for w in words)
        with self._op() as db, _snapshot(db):
            got = db.execute("SELECT notes_fts.rowid, notes_fts.content, notes.created, notes.kind FROM notes_fts "
                             "JOIN notes ON notes.id = notes_fts.rowid WHERE notes_fts MATCH ? ORDER BY rank LIMIT ?",
                             (q, k)).fetchall()
            if not corrected:
                return got

            def link(key):
                return db.execute("SELECT new_id, new_created FROM corrections WHERE old_id = ? AND old_created IS ?",
                                  key).fetchone()

            def note(key):
                row = db.execute("SELECT content FROM notes WHERE id = ? AND created IS ?", key).fetchone()
                return row[0] if row else None
            return _corrected([(i, c, t) for i, c, t, _ in got], link, note)

    # ------------------------------------------------------------------ recall (hot path)
    def recall(self, query, k=5, budget=RECALL_BUDGET):
        t0 = time.monotonic()
        lines, ids, src, err = [], [], "none", None
        with self._op() as db, _snapshot(db):  # the notes and their corrections: one version, one snapshot
            every = db.execute("SELECT id, content, kind, emb, created FROM notes").fetchall()
            links = {(o, oc): (n, nc) for o, oc, n, nc in
                     db.execute("SELECT old_id, old_created, new_id, new_created FROM corrections").fetchall()}
        rows = [r for r in every if r[3]]
        if rows:
            try:
                q = self.embed([query[:500]], timeout=budget)[0]
                m = np.stack([np.frombuffer(r[3], np.float32) for r in rows])
                s = m @ q
                order = np.argsort(-s)[:k]
                texts = {(r[0], r[4]): r[1] for r in every} if links else {}
                hits = _corrected([(rows[i][0], rows[i][1], rows[i][4]) for i in order if s[i] >= MIN_SCORE],
                                  links.get, texts.get)
                lines, ids, src = [c for _, c, _ in hits], [i for i, _, _ in hits], "local"
            except Exception as e:
                err = str(e)[:80]
        if src == "none" and time.monotonic() - t0 < budget:
            try:
                got = self._fts(query, k)
                lines, ids, src = [c for _, c, _ in got], [i for i, _, _ in got], "text"
            except Exception as e:
                err = err or str(e)[:80]
        stats = {"recall_ms": int((time.monotonic() - t0) * 1000), "recall_source": src, "recalled": len(lines)}
        if src == "none":
            stats["recall_skipped"] = err or "nothing filed"
        audit("recall", query=digest(query), source=src, hits=len(lines), ms=stats["recall_ms"])
        from . import events
        events.emit("memory.recall", space="vector", ids=[str(i) for i in ids], n=len(lines), ms=stats["recall_ms"],
                    source=src)
        threading.Thread(target=self._backfill, daemon=True).start()
        return lines, stats

    # ------------------------------------------------------------------ write / forget
    def remember(self, text, kind="note"):
        text = " ".join(text.split())[:400]
        if len(text) < 4:
            raise ValueError("nothing to remember")
        try:
            emb = self.embed([text], timeout=1.0)[0]
        except Exception:
            emb = None                           # filed now, embedded later (_backfill)
        key = self._add(text, kind, emb)
        self.last_written = [key]
        audit("remember", content=digest(text), kind=kind, ids=[key[0]])
        from . import events
        events.emit("memory.file", space="vector", category=kind)
        return {"ok": True, "filed_under": kind}

    def _target(self, what):
        """The note `what` names, as a Key (id, created; its kind): "" or "that" the last filed, else the closest match."""
        target = None
        if (not what or what.strip().lower() in ("that", "it", "the last thing", "last")) and self.last_written:
            target = self.last_written[0]
        elif what:
            rows = [r for r in self._rows() if r[3]]
            try:
                q = self.embed([what])[0]
                s = np.stack([np.frombuffer(r[3], np.float32) for r in rows]) @ q if rows else np.array([])
                i = int(np.argmax(s)) if len(s) else -1
                if i >= 0 and s[i] >= 0.5:
                    target = Key(rows[i][0], rows[i][4], rows[i][2])
            except Exception:
                got = self._fts(what, 1, corrected=False)   # the note named, as forget always found it
                target = Key(got[0][0], got[0][2], got[0][3]) if got else None
        return target

    def forget(self, what=""):
        target = self._target(what)
        content = self._delete(target) if target is not None else None
        if content is None:
            audit("forget", query=digest(what), found=False)
            return {"ok": False, "detail": "nothing in my own memory matches that"}
        if self.last_written and target in self.last_written:
            self.last_written = None
        audit("forget", query=digest(what), id=target[0], content=digest(content))
        from . import events
        events.emit("memory.forget", space="vector", n=1, ids=[str(target[0])])
        return {"ok": True, "forgot": content[:120]}

    def correct(self, what, text):
        """File text as the correction of the note `what` names; recall returns it in that note's place."""
        text = " ".join(text.split())[:400]
        if len(text) < 4:
            raise ValueError("nothing to remember")
        target = self._target(what)
        if target is None:
            audit("correct", query=digest(what), found=False)
            return {"ok": False, "detail": "nothing in my own memory matches that"}
        try:
            emb = self.embed([text], timeout=1.0)[0]
        except Exception:
            emb = None                           # filed now, embedded later (_backfill)
        where, args = _same(target)
        with self._op() as db:
            db.execute("BEGIN IMMEDIATE")      # the check, the note and the link in one write transaction
            row = db.execute(f"SELECT content, kind FROM notes WHERE {where}", args).fetchone()
            if not row:
                db.commit()
                old = key = None
            else:
                old, kind = row
                created = time.time()
                cur = db.execute("INSERT INTO notes (content, kind, created, emb) VALUES (?, ?, ?, ?)",
                                 (text, kind, created, emb.astype(np.float32).tobytes() if emb is not None else None))
                db.execute("INSERT INTO notes_fts (rowid, content) VALUES (?, ?)", (cur.lastrowid, text))
                db.execute("INSERT OR REPLACE INTO corrections (old_id, old_created, new_id, new_created) "
                           "VALUES (?, ?, ?, ?)", (*target, cur.lastrowid, created))
                db.commit()
                key = Key(cur.lastrowid, created, kind)
        if key is None:
            audit("correct", query=digest(what), found=False)
            return {"ok": False, "detail": "nothing in my own memory matches that"}
        self.last_written = [key]
        audit("correct", query=digest(what), id=target[0], was=digest(old), content=digest(text), ids=[key[0]])
        from . import events
        events.emit("memory.file", space="vector", category=kind)
        return {"ok": True, "corrected": old[:120], "now": text[:120]}

    def links(self, key):
        """The note `key` (id, created) as filed, and its links both ways: `corrected_by`, the
        correction that replaced it, and `corrects`, the notes it is the correction of, each
        {"id", "created", "content"}. None when there is no such note (for a Key, also none of its kind)."""
        nid, created = key
        where, args = _same(key)
        with self._op() as db, _snapshot(db):
            row = db.execute(f"SELECT content, kind FROM notes WHERE {where}", args).fetchone()
            if not row:
                return None

            def note(i, c):
                got = db.execute("SELECT content FROM notes WHERE id = ? AND created IS ?", (i, c)).fetchone()
                return {"id": i, "created": c, "content": got[0]} if got else None

            fwd = db.execute("SELECT new_id, new_created FROM corrections WHERE old_id = ? AND old_created IS ?",
                             (nid, created)).fetchone()
            back = db.execute("SELECT old_id, old_created FROM corrections WHERE new_id = ? AND new_created IS ? "
                              "ORDER BY old_created", (nid, created)).fetchall()
            return {"id": nid, "created": created, "content": row[0], "kind": row[1],
                    "corrected_by": note(*fwd) if fwd else None,
                    "corrects": [n for n in (note(*b) for b in back) if n]}

    def corrections(self, since=None, hours=24):
        """The nightly view: every correction filed since `since` (seconds since the epoch; by default
        the last `hours`), oldest first, each {"kind", "original", "correction"}, the two notes as
        {"id", "created", "content"} with their text exactly as filed. Read in one snapshot. A link
        whose original or correction is gone (forgotten) has nothing to quote and is left out."""
        since = time.time() - hours * 3600 if since is None else since
        with self._op() as db, _snapshot(db):
            rows = db.execute(
                "SELECT o.id, o.created, o.content, n.id, n.created, n.content, n.kind FROM corrections c "
                "JOIN notes o ON o.id = c.old_id AND o.created IS c.old_created "
                "JOIN notes n ON n.id = c.new_id AND n.created IS c.new_created "
                "WHERE c.new_created >= ? ORDER BY c.new_created, c.new_id", (since,)).fetchall()
        return [{"kind": kind, "original": {"id": oi, "created": oc, "content": ot},
                 "correction": {"id": ni, "created": nc, "content": nt}}
                for oi, oc, ot, ni, nc, nt, kind in rows]

    def warm(self):
        def go():
            try:
                self.embed(["warm"], timeout=2.0)
            except Exception:
                pass
            self._backfill()
        threading.Thread(target=go, daemon=True).start()

    def refresh(self):
        self._backfill()

    def summarize(self, turns):
        """End of a conversation: the model picks up to three durable facts about the host
        (preferences, plans, people, his setup) and they're filed as notes. Background, small."""
        msgs = [m for m in turns[-12:] if m.get("role") in ("user", "assistant") and isinstance(m.get("content"), str)
                and m["content"].strip()]
        if len([m for m in msgs if m["role"] == "user"]) < 2:
            return None
        talk = "\n".join(f"{m['role']}: {m['content'][:500]}" for m in msgs)
        body = {"model": llm.model(), "max_tokens": 200, "temperature": 0.1, "user": "vector-memory",
                "chat_template_kwargs": {"enable_thinking": False},
                "messages": [{"role": "system", "content": "From this conversation, list up to three durable facts worth "
                              "remembering about the user (preferences, plans, people, their setup), one short sentence "
                              "each, as a JSON array of strings. [] when there are none. Never secrets or credentials."},
                             {"role": "user", "content": talk}]}
        try:
            req = urllib.request.Request(llm.url("/chat/completions"), data=json.dumps(body).encode(),
                                         headers={"Authorization": "Bearer " + llm.key(), "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=60, context=self.ctx) as r:
                out = json.load(r)["choices"][0]["message"]["content"] or ""
            facts = json.loads(out[out.find("["):out.rfind("]") + 1] or "[]")
            for f in [x for x in facts if isinstance(x, str)][:3]:
                self.remember(f, kind="conversation")
            audit("summary", turns=len(msgs), facts=len(facts))
            return True
        except Exception as e:
            audit("summary", ok=False, err=str(e)[:120])
            return False
