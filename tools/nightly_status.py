"""Status and timing of the nightly jobs that are enrolled for the health board.

A nightly job writes one small status file of its own, `~/.local/state/bromigos/nightly/<job>.json`,
when a full run starts and when it ends (`begin`, `finish`). The exporter (tools/vector-exporter.py)
reads that file for each job in ENROLLED and nothing else: no other file in the folder, no log, no
service list, no timer. A file holds only numbers and a result word, never content or error text:

    {"job": "bromigos-kb-sync",
     "attempt": {"started": 1767225600.0, "finished": 1767226020.0, "result": "partial",
                 "writes": 120, "skipped": 3, "run": "4242-1767225600.000000"},
     "last_success": {"started": ..., "finished": ..., "duration_s": 402.0}}

`attempt` is always the latest run (`run` is its id, so a run that finishes after a newer one
started leaves the newer one alone). `last_success` moves only when a run finishes as "success": a
partial run (it exited 0 but some writes did not land) or a crash leaves the earlier one in place.
This module needs no third-party package, so the test runs without prometheus_client.
"""
import contextlib
import fcntl
import json
import os
import time

DIR = os.path.join(os.path.expanduser("~"), ".local/state/bromigos/nightly")

# The jobs the exporter reports, by name. A job is reported only when it is listed here, however
# many status files sit in DIR. window_s: how long after an attempt the next one must have started
# (the job runs once a night; two hours of slack), after which the board says the window was missed.
ENROLLED = {
    "bromigos-kb-sync": {"window_s": 26 * 3600},
}

RESULTS = ("success", "partial", "crash", "running")


def path(job, root=None):
    if job not in ENROLLED:
        raise ValueError("not an enrolled nightly job")
    return os.path.join(root or DIR, job + ".json")


class Unreadable(Exception):
    """The status file is there but could not be read (refused, an I/O error, half-written JSON).
    begin and finish then leave it exactly as it is rather than rewrite it without its last success."""


def read(job, root=None):
    """The job's status file, or None when it is missing or unreadable (the board shows missing telemetry)."""
    try:
        return _load(job, root) or None
    except Unreadable:
        return None


def _load(job, root=None):
    """-> the status, {} when there is no file yet; raises Unreadable for any other failure."""
    try:
        with open(path(job, root)) as f:
            d = json.load(f)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as e:
        raise Unreadable(f"{job} status unreadable: {type(e).__name__}") from e
    if not isinstance(d, dict):
        raise Unreadable(f"{job} status unreadable: not an object")
    return d


def _write(job, d, root=None):
    p = path(job, root)
    tmp = p + ".tmp"
    with open(tmp, "w") as f:
        json.dump(d, f)
    os.replace(tmp, p)


@contextlib.contextmanager
def _locked(job, root=None):
    """One read-modify-write of a job's status at a time (a lock file beside it, never read by the exporter)."""
    p = path(job, root)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p + ".lock", "a") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lk, fcntl.LOCK_UN)


def begin(job, root=None, now=None):
    """A full run starts: the attempt is "running"; the last success is kept as it was.
    -> the attempt's id, which finish needs. Raises Unreadable, writing nothing, when the file can't be read."""
    started = float(now if now is not None else time.time())
    run = f"{os.getpid()}-{started:.6f}"
    with _locked(job, root):
        prev = _load(job, root)
        d = {"job": job, "attempt": {"started": started, "result": "running", "run": run}}
        if isinstance(prev.get("last_success"), dict):
            d["last_success"] = prev["last_success"]
        _write(job, d, root)
    return run


def finish(job, run, result, writes=0, skipped=0, root=None, now=None):
    """The attempt `run` (from begin) ends as "success", "partial" or "crash". Only "success" moves
    last_success. When a newer attempt has started since, the file is left as it is and None returned:
    an older run never overwrites a newer one's result and timing. Raises Unreadable, writing nothing,
    when the file can't be read."""
    if result not in ("success", "partial", "crash"):
        raise ValueError("result must be success, partial or crash")
    end = float(now if now is not None else time.time())
    with _locked(job, root):
        d = _load(job, root)
        att = d.get("attempt") if isinstance(d.get("attempt"), dict) else {}
        if att.get("run") != run:
            return None
        started = float(att.get("started", end))
        d["job"] = job
        d["attempt"] = {"started": started, "finished": end, "result": result,
                        "writes": int(writes), "skipped": int(skipped), "run": run}
        if result == "success":
            d["last_success"] = {"started": started, "finished": end, "duration_s": round(end - started, 3)}
        _write(job, d, root)
    return d


def _num(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if v == v and abs(v) != float("inf") else None


def series(job, status, now=None):
    """-> [(metric, {labels}, value)] for one enrolled job. Label values come only from the job's
    name and RESULTS, so nothing a status file says beyond its numbers can reach the board."""
    if job not in ENROLLED:
        return []
    now = float(now if now is not None else time.time())
    window = ENROLLED[job]["window_s"]
    att = status.get("attempt") if isinstance(status, dict) else None
    started = _num(att.get("started")) if isinstance(att, dict) else None
    out = [("vector_nightly_telemetry_present", {"job": job}, 1 if started is not None else 0)]
    if started is None:              # missing or unreadable: say so, and claim nothing else
        return out
    result = att.get("result") if att.get("result") in RESULTS else None
    for r in RESULTS:
        out.append(("vector_nightly_last_attempt_result", {"job": job, "result": r}, 1 if r == result else 0))
    out.append(("vector_nightly_last_attempt_start_timestamp_seconds", {"job": job}, started))
    end = _num(att.get("finished"))
    if end is not None:
        out.append(("vector_nightly_last_attempt_duration_seconds", {"job": job}, max(0.0, end - started)))
        out.append(("vector_nightly_last_attempt_skipped_writes", {"job": job}, _num(att.get("skipped")) or 0))
    out.append(("vector_nightly_window_missed", {"job": job}, 1 if now - started > window else 0))
    ok = status.get("last_success")
    if isinstance(ok, dict) and _num(ok.get("finished")) is not None:
        out.append(("vector_nightly_last_success_timestamp_seconds", {"job": job}, _num(ok["finished"])))
        if _num(ok.get("duration_s")) is not None:
            out.append(("vector_nightly_last_success_duration_seconds", {"job": job}, _num(ok["duration_s"])))
    return out


def all_series(root=None, now=None):
    """Every enrolled job's series, each read from its own status file only."""
    out = []
    for job in ENROLLED:
        out += series(job, read(job, root), now)
    return out


HELP = {
    "vector_nightly_telemetry_present": "1 when an enrolled nightly job has a readable status, 0 when it is missing",
    "vector_nightly_last_attempt_result": "The latest attempt's result: 1 on the one that holds (success, partial: "
                                          "it exited but some writes did not land, crash, running)",
    "vector_nightly_last_attempt_start_timestamp_seconds": "When the latest attempt started",
    "vector_nightly_last_attempt_duration_seconds": "How long the latest finished attempt took",
    "vector_nightly_last_attempt_skipped_writes": "Writes the latest attempt skipped or could not make",
    "vector_nightly_window_missed": "1 when no attempt has started within the job's window",
    "vector_nightly_last_success_timestamp_seconds": "When the job last finished a complete refresh",
    "vector_nightly_last_success_duration_seconds": "How long the last complete refresh took",
}
