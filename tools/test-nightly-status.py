#!/usr/bin/env python3
"""The nightly knowledge-base refresh's result and timing, as the health board reads them (vector#121).

    python3 tools/test-nightly-status.py

Two parts, both offline, in a throwaway home. Exit 1 on any failure.

1. kb-sync's own main(), four full runs in a row over a throwaway repository, against a stand-in for
   the Gnosis gate: a run where every write lands is "success"; one where Gnosis answers without a
   memory id for its writes exits 0 but is "partial"; one where Gnosis refuses the write is "crash".
   Only a success moves last_success; partial and crash keep the one before.
2. The fixtures in tools/fixtures/nightly/ (success, partial, crash, missed window, and no file for
   missing telemetry) through nightly_status.series, the exporter's metric builder: what each case
   reports, and that an unenrolled job's file, error text and content text never reach a series.
3. The status file is never rewritten from a failed read: a status file that exists but can't be read
   (a refused open, half-written JSON) is left exactly as it was, so its last success survives, and
   kb-sync still syncs and says in its log that the status was not recorded. Overlapping runs: a run
   that finishes after a newer one has started leaves the newer attempt's result and timing alone.

The stand-in replaces urllib.request.urlopen inside kb-sync, so kb-sync's own Gnosis.call (its retries,
its 404-on-DELETE rule) runs unchanged. It serves only the two routes kb-sync uses and refuses the rest
as the gate does: POST /v1/memories with a JSON body holding a scope (tenant_id, space_id, agent_id,
user_id) and content, answered {"results": [{"memory_id": ...}]}; DELETE /v1/memories/<id>, a 404 for
an id it does not hold. Without the bearer header: 401; another route: 404; another verb: 405; a body
without scope or content: 422. Where that shape is defined: tools/kb-sync.py (Gnosis.call, write(),
scope()) and holo/vector/act.py (kb_write: the same POST, its "results"/"memory_id" answer). An answer
of {"results": []} is what kb-sync's write() already allows for ((d.get("results") or [{}])[0]): the
partial case. The live gate is not called here.
"""
import contextlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.error
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
FIX = os.path.join(HERE, "fixtures", "nightly")
TMP = tempfile.mkdtemp(prefix="vector-nightly-status-")
HOME = os.path.join(TMP, "home")
os.makedirs(HOME)
os.environ.update(HOME=HOME, XDG_STATE_HOME=os.path.join(HOME, ".local/state"),
                  XDG_CONFIG_HOME=os.path.join(HOME, ".config"), GIT_CONFIG_GLOBAL=os.devnull,
                  GIT_CONFIG_NOSYSTEM="1")
sys.path.insert(0, HERE)

# kb-sync imports the operator's private overlay from ~/.config/bromigos/lib: an empty one, as on a fresh clone
LIB = os.path.join(HOME, ".config/bromigos/lib")
os.makedirs(LIB)
with open(os.path.join(LIB, "bromigos_private.py"), "w") as f:
    f.write("def url(name, path='', default=''): return default\n")

import nightly_status  # noqa: E402

BAD = [0]
JOB = "bromigos-kb-sync"
GATE = "https://gnosis.invalid"


def ok(cond, what, detail=""):
    print(f"{'pass' if cond else 'FAIL'}  {what}" + (f"  ({detail})" if detail and not cond else ""))
    BAD[0] += not cond


# ------------------------------------------------------------------ the Gnosis gate's stand-in
class Gate:
    def __init__(self):
        self.held, self.n, self.mode = {}, 0, "ok"     # mode: ok | no_id | refuse

    def _err(self, url, code):
        return urllib.error.HTTPError(url, code, "refused", {}, io.BytesIO(b"{}"))

    def urlopen(self, req, timeout=None, context=None):
        url, verb = req.full_url, req.get_method()
        if not url.startswith(GATE + "/v1/memories"):
            raise self._err(url, 404)
        if not (req.get_header("Authorization") or "").startswith("Bearer "):
            raise self._err(url, 401)
        try:
            body = json.loads(req.data or b"")
        except ValueError:
            raise self._err(url, 422)
        sc = body.get("scope") or {}
        if not all(sc.get(k) for k in ("tenant_id", "space_id", "agent_id", "user_id")):
            raise self._err(url, 422)
        rest = url[len(GATE + "/v1/memories"):]
        if rest == "" and verb == "POST":
            if not body.get("content"):
                raise self._err(url, 422)
            if self.mode == "refuse":
                raise self._err(url, 400)
            if self.mode == "no_id":
                return self._answer({"results": []})
            self.n += 1
            mid = f"m{self.n}"
            self.held[mid] = body["content"]
            return self._answer({"results": [{"memory_id": mid}]})
        if rest.startswith("/") and "/" not in rest[1:] and verb == "DELETE":
            if self.held.pop(rest[1:], None) is None:
                raise self._err(url, 404)
            return self._answer({})
        if rest == "" or rest.startswith("/"):
            raise self._err(url, 405)
        raise self._err(url, 404)

    def _answer(self, d):
        return _Resp(json.dumps(d).encode())


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def load_kbsync():
    spec = importlib.util.spec_from_file_location("kb_sync", os.path.join(HERE, "kb-sync.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.GATE = GATE
    return mod


def readme(text):
    repo = os.path.join(HOME, "github.com/bromigos-org/demo")
    os.makedirs(repo, exist_ok=True)
    with open(os.path.join(repo, "README.md"), "w") as f:
        f.write(text)
    if not os.path.isdir(os.path.join(repo, ".git")):
        subprocess.run(["git", "init", "-q", repo], check=True)
    subprocess.run(["git", "-C", repo, "add", "README.md"], check=True)


def section(n, word):
    return f"## Part {n}\n\n" + (f"This part of the demo repository talks about {word} at some length. " * 3) + "\n\n"


def run(kb, gate):
    """kb-sync's main() as the nightly timer runs it (no arguments) -> (raised?, stdout)."""
    out = io.StringIO()
    raised = False
    with mock.patch.object(kb.urllib.request, "urlopen", gate.urlopen), contextlib.redirect_stdout(out):
        try:
            kb.main([])
        except urllib.error.HTTPError:
            raised = True
    return raised, out.getvalue()


def kb_runs():
    os.makedirs(os.path.join(HOME, ".local/share/bromigos"), exist_ok=True)
    with open(os.path.join(HOME, ".local/share/bromigos/gnosis-kb-ingest-token"), "w") as f:
        f.write("offline-stand-in\n")
    kb = load_kbsync()
    gate = Gate()
    ok(kb.nightly_status.path(JOB) == os.path.join(HOME, ".local/state/bromigos/nightly", JOB + ".json"),
       "kb-sync writes its status where the exporter reads it")

    # 1. every write lands
    readme("# Demo\n\n" + section(1, "lanterns") + section(2, "harbours"))
    raised, _ = run(kb, gate)
    s1 = nightly_status.read(JOB) or {}
    a1 = s1.get("attempt") or {}
    ok(not raised and a1.get("result") == "success", "success run is reported as success", a1)
    ok(a1.get("writes", 0) > 0 and a1.get("skipped") == 0, "success run counts its writes", a1)
    ok((s1.get("last_success") or {}).get("finished") == a1.get("finished"), "success run moves last success", s1)
    first = s1.get("last_success")

    # 2. the gate answers without memory ids: kb-sync exits normally, but the refresh is not complete
    readme("# Demo\n\n" + section(1, "lanterns") + section(2, "orchards") + section(3, "bridges"))
    gate.mode = "no_id"
    raised, out = run(kb, gate)
    s2 = nightly_status.read(JOB) or {}
    a2 = s2.get("attempt") or {}
    ok(not raised, "partial run exits without an error, as before")
    ok(a2.get("result") == "partial" and a2.get("skipped", 0) > 0, "partial run is reported as partial, with its skipped writes", a2)
    ok(s2.get("last_success") == first, "partial run keeps the previous last success", s2)
    ok("writes skipped" in out, "partial run says in its log line how many writes it skipped", out[-200:])
    with open(kb.STATE) as f:
        held = json.load(f).get("kb-bromigos", {})
    ok(all(v["id"] in gate.held for v in held.values()), "kb-sync's own state records only writes that landed",
       sorted(v["id"] for v in held.values()))

    # 3. the gate refuses the writes: kb-sync stops on the error
    gate.mode = "refuse"
    raised, _ = run(kb, gate)
    s3 = nightly_status.read(JOB) or {}
    a3 = s3.get("attempt") or {}
    ok(raised, "crash run still raises its error")
    ok(a3.get("result") == "crash" and a3.get("finished") is not None, "crash run is reported as a crash, with its timing", a3)
    ok(s3.get("last_success") == first, "crash run keeps the previous last success", s3)
    ok(set(a3) == {"started", "finished", "result", "writes", "skipped", "run"} and "refused" not in json.dumps(s3),
       "crash run's status holds no error text", s3)

    # 4. a later complete run moves last success again
    gate.mode = "ok"
    raised, _ = run(kb, gate)
    s4 = nightly_status.read(JOB) or {}
    ok(not raised and (s4.get("attempt") or {}).get("result") == "success"
       and (s4.get("last_success") or {}).get("finished", 0) > (first or {}).get("finished", 0),
       "the next complete run moves last success forward", s4)

    # a run of one space, or a dry run, is not a full refresh and leaves the status alone
    before = nightly_status.read(JOB)
    with mock.patch.object(kb.urllib.request, "urlopen", gate.urlopen), contextlib.redirect_stdout(io.StringIO()):
        kb.main(["--dry-run"])
        kb.main(["--space", "kb-bromigos"])
    ok(nightly_status.read(JOB) == before, "a dry run or a one-space run leaves the status as it was")


# ------------------------------------------------------------------ the fixtures, as the exporter reports them
NOW = 1767240000.0


def fixture_series(name):
    root = tempfile.mkdtemp(dir=TMP)
    if name:
        shutil.copy(os.path.join(FIX, f"{JOB}-{name}.json"), os.path.join(root, JOB + ".json"))
    return {(m, tuple(sorted(lb.items()))): v for m, lb, v in nightly_status.all_series(root, NOW)}, root


def val(s, metric, **lb):
    lb = {"job": JOB, **lb}
    return s.get((metric, tuple(sorted(lb.items()))))


def result_of(s):
    on = [r for r in nightly_status.RESULTS if val(s, "vector_nightly_last_attempt_result", result=r) == 1]
    return on[0] if len(on) == 1 else on


def fixtures():
    s, _ = fixture_series("success")
    ok(result_of(s) == "success", "fixture success: latest attempt is success", s)
    ok(val(s, "vector_nightly_last_attempt_duration_seconds") == 402.5, "fixture success: attempt took 402.5 s")
    ok(val(s, "vector_nightly_last_success_timestamp_seconds") == 1767236802.5, "fixture success: last success is tonight")
    ok(val(s, "vector_nightly_window_missed") == 0, "fixture success: window not missed")

    s, _ = fixture_series("partial")
    ok(result_of(s) == "partial", "fixture partial: latest attempt is partial", s)
    ok(val(s, "vector_nightly_last_attempt_skipped_writes") == 3, "fixture partial: 3 skipped writes")
    ok(val(s, "vector_nightly_last_success_timestamp_seconds") == 1767150390.0,
       "fixture partial: last success stays the night before")

    s, _ = fixture_series("crash")
    ok(result_of(s) == "crash", "fixture crash: latest attempt is crash", s)
    ok(val(s, "vector_nightly_last_success_timestamp_seconds") == 1767150390.0,
       "fixture crash: last success stays the night before")
    ok(val(s, "vector_nightly_window_missed") == 0, "fixture crash: window not missed (it did run)")

    s, _ = fixture_series("missed-window")
    ok(val(s, "vector_nightly_window_missed") == 1, "fixture missed-window: window missed is 1", s)
    ok(val(s, "vector_nightly_telemetry_present") == 1, "fixture missed-window: telemetry present is 1")

    s, _ = fixture_series(None)
    ok(val(s, "vector_nightly_telemetry_present") == 0, "fixture missing: telemetry present is 0", s)
    ok(len(s) == 1, "fixture missing: no result, timing or last success is claimed", s)

    s, root = fixture_series("with-text")
    shutil.copy(os.path.join(FIX, "unenrolled-job.json"), os.path.join(root, "unenrolled-job.json"))
    s = nightly_status.all_series(root, NOW)
    shown = json.dumps(s)
    ok(all(lb["job"] in nightly_status.ENROLLED for _, lb, _ in s)
       and "unenrolled" not in shown and "FIXTURE-" not in shown and "Traceback" not in shown
       and all(lb.get("result", "success") in nightly_status.RESULTS for _, lb, _ in s)
       and all(isinstance(v, (int, float)) for _, _, v in s),
       "no unenrolled job, content or error text in the metrics", shown)
    refused = False
    try:
        nightly_status.path("unenrolled-job", root)
    except ValueError:
        refused = True
    ok(refused, "an unenrolled job has no status path")


def exporter():
    """The exporter's own collector, where prometheus_client is installed (it is not in CI)."""
    try:
        import prometheus_client  # noqa: F401
    except ImportError:
        print("skip  exporter render: prometheus_client is not installed here")
        return
    from prometheus_client import generate_latest
    from prometheus_client.core import CollectorRegistry
    spec = importlib.util.spec_from_file_location("vector_exporter", os.path.join(HERE, "vector-exporter.py"))
    ex = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ex)
    root = tempfile.mkdtemp(dir=TMP)
    shutil.copy(os.path.join(FIX, f"{JOB}-partial.json"), os.path.join(root, JOB + ".json"))
    shutil.copy(os.path.join(FIX, "unenrolled-job.json"), os.path.join(root, "unenrolled-job.json"))
    reg = CollectorRegistry()

    class Nightly:
        def collect(self):
            return ex.Gauges._nightly(None)
    reg.register(Nightly())
    with mock.patch.object(nightly_status, "DIR", root):
        text = generate_latest(reg).decode()
    ok('vector_nightly_last_attempt_result{job="bromigos-kb-sync",result="partial"} 1.0' in text
       and "unenrolled" not in text, "the exporter serves the enrolled job's series and no other", text)


def refused_open(target):
    """builtins.open that refuses the one status file, as a permission or I/O error would."""
    real = open

    def fake(file, *a, **kw):
        if os.path.abspath(str(file)) == os.path.abspath(target):
            raise PermissionError(13, "Permission denied", str(file))
        return real(file, *a, **kw)
    return mock.patch("builtins.open", fake)


def read_failures():
    # straight through the module: a refused read and a half-written file each leave the file as it was
    for case in ("refused", "half-written"):
        root = tempfile.mkdtemp(dir=TMP)
        shutil.copy(os.path.join(FIX, f"{JOB}-partial.json"), os.path.join(root, JOB + ".json"))
        p = os.path.join(root, JOB + ".json")
        if case == "half-written":
            with open(p, "w") as f:
                f.write('{"job": "bromigos-kb-sync", "attempt": {"started": 17672')
        with open(p, "rb") as f:
            before = f.read()
        refused = []
        for step in ("begin", "finish"):
            try:
                if case == "refused":
                    with refused_open(p):
                        (nightly_status.begin(JOB, root) if step == "begin"
                         else nightly_status.finish(JOB, "1-1", "success", root=root))
                else:
                    (nightly_status.begin(JOB, root) if step == "begin"
                     else nightly_status.finish(JOB, "1-1", "success", root=root))
            except nightly_status.Unreadable:
                refused.append(step)
        with open(p, "rb") as f:
            after = f.read()
        ok(refused == ["begin", "finish"] and after == before,
           f"a {case} status file is left as it was, last success included", (refused, after[:80]))

    # through kb-sync: the read is refused at the start of the night; the sync still runs and says so
    kb = load_kbsync()
    gate = Gate()
    p = kb.nightly_status.path(JOB)
    with open(p, "rb") as f:
        before = f.read()
    held = json.loads(before).get("last_success")
    readme("# Demo\n\n" + section(1, "lanterns") + section(4, "kites"))
    with refused_open(p):
        raised, out = run(kb, gate)
    with open(p, "rb") as f:
        after = f.read()
    ok(not raised and after == before and held, "a refused status read can't erase the last success", after[:120])
    ok("status not recorded" in out, "kb-sync says in its log that the status was not recorded", out[-300:])


def overlap():
    root = tempfile.mkdtemp(dir=TMP)
    old = nightly_status.begin(JOB, root, now=1000.0)
    nightly_status.finish(JOB, old, "success", root=root, now=1100.0)
    a = nightly_status.begin(JOB, root, now=2000.0)
    b = nightly_status.begin(JOB, root, now=2100.0)
    nightly_status.finish(JOB, a, "crash", root=root, now=2200.0)
    s = nightly_status.read(JOB, root) or {}
    ok((s.get("attempt") or {}).get("started") == 2100.0 and (s.get("attempt") or {}).get("result") == "running",
       "an older run finishing late leaves the newer attempt alone", s)
    nightly_status.finish(JOB, b, "success", root=root, now=2500.0)
    s = nightly_status.read(JOB, root) or {}
    ok((s.get("attempt") or {}).get("result") == "success"
       and (s.get("last_success") or {}).get("started") == 2100.0
       and (s.get("last_success") or {}).get("duration_s") == 400.0,
       "the newer run records its own result and timing", s)
    nightly_status.finish(JOB, a, "success", root=root, now=2600.0)
    ok((nightly_status.read(JOB, root) or {}).get("last_success", {}).get("started") == 2100.0,
       "a superseded run can't move the last success either")


kb_runs()
fixtures()
read_failures()
overlap()
exporter()
shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{'all passed' if not BAD[0] else f'{BAD[0]} failed'}")
sys.exit(1 if BAD[0] else 0)
