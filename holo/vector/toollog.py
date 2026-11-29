"""'Did you call X?': answered from VECTOR's own logged tool events, never from memory.

Every tool call goes through tools.call, which writes one JSON line to the audit log
(~/.local/state/bromigos/vector-audit.log: time, tool, arguments with private ones hashed,
ok, ms, error) and posts tool.start / tool.end to the event feed (events.py, tmpfs). This
reads both: the audit log for what ran and how it ended, the feed for a call still running.
It says how far back the log goes, so "no" always means "not since <then>", and an empty or
missing log says it can't tell. The model only words the answer.

Once the session store holds VECTOR's own session (slice 2), its events join here.
"""
import datetime as dt
import json
import os
import re

HOME = os.path.expanduser("~")
AUDIT = os.path.join(HOME, ".local/state/bromigos/vector-audit.log")
MAX_LINES = 20000                  # the newest lines read from the audit log

# How Sir names a tool -> the tools (a trailing _ is a prefix)
SAID = {"terminal": "run_shell", "shell": "run_shell", "command": "run_shell", "commands": "run_shell",
        "browser": "browser_", "vault": "vault_", "memory": "remember", "claude": "claude_", "herdr": "herdr_",
        "github": "github", "gh": "github", "the lead": "shift_act", "lead": "shift_act", "stop": "shift_act",
        "kubectl": "k8s_", "kubernetes": "k8s_", "argo": "argocd_", "argocd": "argocd_", "lab": "lab_",
        "media": "media_", "tv": "tv_", "switch": "shell_off", "off switch": "shell_off",
        "shift": "shift_", "ghosts": "shift_", "web": "web_", "search": "web_search"}


def _tail(path, n):
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            f.seek(max(0, size - 8 * 1024 * 1024))
            data = f.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return None
    return data[-n:]


def _when(t):
    try:
        return dt.datetime.strptime(t, "%Y-%m-%dT%H:%M:%S%z")
    except (TypeError, ValueError):
        return None


def wanted(name, known=()):
    """The tool names (and prefixes ending in _) that Sir's name for a tool means."""
    n = re.sub(r"[\s-]+", "_", str(name or "").strip().lower()).strip("_?.!")
    n = re.sub(r"^(?:the_|a_|an_)", "", n)
    n = re.sub(r"_(?:tool|command|function)$", "", n)
    if not n:
        return []
    out = []
    plain = n.replace("_", " ")
    if plain in SAID:
        out.append(SAID[plain])
    if n in known or not known:
        out.append(n)
    out += [k for k in known if k != n and (n in k or (len(k) >= 4 and k in n))]
    return list(dict.fromkeys(out))


def _hit(tool, wants):
    return any(tool == w or (w.endswith("_") and tool.startswith(w)) for w in wants)


def calls(name="", since_hours=48, limit=12, audit=None, events=None, known=None, now=None):
    """What the log says about calls to `name` (empty: every tool) in the last since_hours."""
    audit = audit or AUDIT
    if events is None:
        from .events import PATH as events
    if known is None:
        try:
            from .tools import SPECS
            known = tuple(SPECS)
        except Exception:  # noqa: BLE001  (the log answers without the table too)
            known = ()
    now = now or dt.datetime.now().astimezone()
    lines = _tail(audit, MAX_LINES)
    if lines is None or not lines:
        return {"found": None, "calls": [], "log": "missing" if lines is None else "empty",
                "say": "Say: my log of tool calls is " + ("missing" if lines is None else "empty") +
                       ", so I can't say either way. Never answer from memory."}
    recs = []
    for line in lines:
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if isinstance(r, dict) and isinstance(r.get("tool"), str):
            recs.append(r)
    first = next((_when(r.get("t")) for r in recs if _when(r.get("t"))), None)
    wants = wanted(name, known) if name else []
    if name and not wants:
        wants = [re.sub(r"[\s-]+", "_", name.lower())]
    cut = now - dt.timedelta(hours=since_hours)
    hits = []
    for r in reversed(recs):
        w = _when(r.get("t"))
        if w is None or w < cut:
            continue
        if wants and not _hit(r["tool"], wants):
            continue
        args = r.get("args")
        hits.append({"t": r.get("t"), "tool": r["tool"], "ok": r.get("ok"), "ms": r.get("ms"),
                     "args": json.dumps(args, default=str)[:160] if args else "", "error": r.get("err") or ""})
        if len(hits) >= limit:
            break
    running = []
    for line in (_tail(events, 4000) or []):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get("type") == "tool.start" and (not wants or _hit(str(e.get("name")), wants)):
            running.append(e.get("id"))
        elif e.get("type") == "tool.end" and e.get("id") in running:
            running.remove(e.get("id"))
    since = max(first, cut) if first else cut
    covers = since.strftime("%a %H:%M")
    out = {"asked_about": name or "every tool", "matched": wants, "found": bool(hits), "calls": hits,
           "in_flight": len(running), "log_covers_from": since.isoformat(timespec="minutes"),
           "known_tool": (not name) or any(_hit(k, wants) for k in known) if known else None}
    if hits:
        out["say"] = ("Answer from calls only: each is a logged call with its time and whether it worked. "
                      "Never add a call that isn't here.")
    elif name:
        out["say"] = (f"Say: no call to {name} in my log since {covers}." +
                      ("" if out["known_tool"] in (True, None) else f" I have no tool by that name.") +
                      " Never answer from memory.")
    else:
        out["say"] = f"Say: no tool calls in my log since {covers}."
    return out
