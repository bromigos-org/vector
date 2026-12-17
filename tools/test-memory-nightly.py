#!/usr/bin/env python3
"""VECTOR's nightly view of corrected memories (holo/vector/memory.py, LocalMemory.corrections).

    python3 tools/test-memory-nightly.py

The case (vector#35): two notes are corrected in the last day and a third was corrected two days ago.
The nightly view lists exactly the two recent corrections, each with the original quote exactly as
filed and the correction that replaced it; `bromigos-holo memory corrections` prints the same. Real
SQLite in a throwaway home, through LocalMemory's own correct(); no model is called. Exit 1 on any
failure.

The embedding endpoint is replaced by `offline`: it refuses every call, as the real one does when it
can't be reached (memory.embed, holo/vector/memory.py, raises from urllib), so notes are filed
without embeddings and found by full text, as test-memory.py does. The clock is moved back two days
(time.time, which correct() stamps a correction with) only while the older correction is filed.
"""
import contextlib
import io
import os
import sys
import tempfile
import time
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
TMP = tempfile.mkdtemp(prefix="vector-memory-nightly-")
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

from holo.vector import memory  # noqa: E402
from holo.vector import memory_versions  # noqa: E402

BAD = [0]
DAY = 86400


def ok(cond, what, detail=""):
    print(f"{'pass' if cond else 'FAIL'}  {what}" + (f"  ({detail})" if detail and not cond else ""))
    BAD[0] += not cond


def offline(texts, timeout=5.0):
    raise OSError("model endpoint unreachable")      # what urlopen raises with no endpoint


d = os.path.join(HOME, ".local/share/bromigos")
os.makedirs(d, exist_ok=True)
memory.DB = os.path.join(d, "vector-memory.sqlite")

OLD_WAS = "The bins go out on Wednesday night"
OLD_NOW = "The bins go out on Thursday night since the council changed the round"
A_WAS = "The boiler service is booked with Hartley Plumbing on Tuesday"
A_NOW = "The heating engineer now comes on Friday morning instead"
B_WAS = "I promised Sam the slides by Monday"
B_NOW = "I promised Sam the slides by Wednesday, not Monday"
KEPT = "Sir takes his tea without sugar"

m = memory.LocalMemory()
m.embed = offline
m.remember(KEPT, "preference")

real = time.time
with mock.patch.object(memory.time, "time", lambda: real() - 2 * DAY):   # two days ago
    m.remember(OLD_WAS, "plan")
    ok(m.correct("that", OLD_NOW).get("ok") is True, "a note is corrected two days ago")
m.remember(A_WAS, "plan")
ok(m.correct("that", A_NOW).get("ok") is True, "a note is corrected today")
m.remember(B_WAS, "commitment")
ok(m.correct("that", B_NOW).get("ok") is True, "a commitment is corrected today")

view = m.corrections()
got = [(c["original"]["content"], c["correction"]["content"]) for c in view]
ok(got == [(A_WAS, A_NOW), (B_WAS, B_NOW)], "the nightly view lists exactly the two corrections made in the last day",
   str(got))
ok(all(c["original"]["content"].encode() == w.encode() for c, w in zip(view, (A_WAS, B_WAS))),
   "each original quote is shown byte for byte as filed", str(view))
ok([c["kind"] for c in view] == ["plan", "commitment"], "each correction keeps the kind it was filed under", str(view))
ok(all(c["correction"]["created"] >= real() - DAY for c in view), "every correction listed is from the last day")
ok(len(m.corrections(hours=72)) == 3, "a wider window lists the older correction too")
ok(m.corrections(since=real() + 60) == [], "nothing is listed when nothing was corrected in the window")
ok(m.recall("Hartley Plumbing boiler Tuesday")[0] == [A_NOW], "recall still returns the correction in its place")

out = io.StringIO()
with contextlib.redirect_stdout(out):
    rc = memory_versions.main(["corrections"])
text = out.getvalue()
ok(rc == 0 and A_WAS in text and A_NOW in text and B_WAS in text and B_NOW in text
   and text.index(A_WAS) < text.index(A_NOW) < text.index(B_WAS) < text.index(B_NOW)
   and OLD_WAS not in text and OLD_NOW not in text,
   "memory corrections prints each original quote and its correction", text)

for bad in ("\u00b2", "\u0663", "nan", "inf", "-5", "0", "1e400", "x"):
    out, err = io.StringIO(), io.StringIO()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = memory_versions.main(["corrections", bad])
    except Exception as e:                       # noqa: BLE001  a traceback is the failure this checks for
        rc = f"{type(e).__name__}: {e}"
    ok(rc == 2 and memory_versions.USAGE in err.getvalue() and not out.getvalue(),
       f"memory corrections {bad!r} prints the usage and exits 2", str(rc))
out = io.StringIO()
with contextlib.redirect_stdout(out):
    rc = memory_versions.main(["corrections", "72"])
ok(rc == 0 and OLD_WAS in out.getvalue(), "memory corrections 72 lists the older correction too", out.getvalue())

# A consolidation writes a new version (memory_versions.consolidate) and carries the correction links
# to it; with nothing to merge, every note keeps its id and time, so the nightly view read from the new
# version is the same two corrections, quoted the same way.
ok(memory_versions.consolidate().get("ok") is True, "the store is consolidated into a new version")
after = [(c["kind"], c["original"]["content"], c["correction"]["content"]) for c in m.corrections()]
ok(after == [("plan", A_WAS, A_NOW), ("commitment", B_WAS, B_NOW)],
   "after a consolidation the nightly view still lists exactly the two, each with its original quote", str(after))

print("\nall passed" if not BAD[0] else f"\n{BAD[0]} failed")
sys.exit(1 if BAD[0] else 0)
