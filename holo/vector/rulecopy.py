"""The company-copy check: a rule the coordinator keeps only in Claude Code's memory is flagged
once it is a day old.

    python3 -m holo.vector.rulecopy --rules company-rules.yml [--project NAME] [--hours 24] [--json]

The coordinator (the owner's Claude Code session on this machine) files what the owner tells it
in Claude Code's memory: one Markdown file per note under projects/<project>/memory/, each with
front matter naming its type (user, feedback, project or reference). A `feedback` note is
guidance on how to work: a rule. VECTOR's brain in the lab and the lead never read that memory,
so a rule that is the company's needs a copy in the company's rules file (the control
repository's company rules or standing decisions). This check reads both and reports each rule:

  copied    a company entry is its copy: the entry names the memory (its `name:` or its file
            name, anywhere in the entry, e.g. `memory: <name>` or `source: ... <name>`), or it
            carries most of the memory's own words (at least 60% of the description's words)
  waiting   no copy yet, and the note is younger than the window (24 hours by default)
  overdue   no copy, and older than the window: flagged

What stays out: the owner's personal and private notes. Only `feedback` notes are rules; user,
project and reference notes are never read past their front matter, and a feedback note marked
`scope: personal` or `scope: private` (or `personal: true`, `private: true`), at the top or
under `metadata:`, is skipped. The report names a note by its file and its one-line
description, redacted (redact.py); a note's body is never printed.

When a note was added: its front matter's `created:` (a date or a time, at the top or under
`metadata:`), else the file's modification time.

Files are opened only through claude.py's allowlist (claude._open): Claude Code's memory files
and nothing else of its. Read only: nothing is written, moved or sent.

Exit 0 when nothing is overdue, 1 when a rule is overdue, 2 when the check can't tell (no rules
file, a rules file it can't read, no Claude Code memory on this machine, a memory file
it can't or may not open: an unread note might be a rule).
"""
import argparse
import datetime as dt
import glob
import json
import os
import re
import sys
import time

from . import claude
from .redact import redact

WINDOW_H = 24
RULE_TYPES = ("feedback",)
PERSONAL = ("personal", "private")
MIN_WORDS = 4            # a description shorter than this is matched only by its name
WORD_SHARE = 0.6
_STOP = set("""
about above after again against also always because been before being below between both
could does doing done down during each every from further have having here into itself just
keep more most must need never once only other over same should since some such than that
their them then there these they this those through under until very want were what when where
which while will with would your yours without within instead
""".split())


class CantTell(Exception):
    """The check can't give an answer: exit 2."""


# ------------------------------------------------------------------ the coordinator's memory
def _front(text):
    """A memory file's front matter as a dict ({} when it has none or it can't be read)."""
    import yaml
    m = re.match(r"\A---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|\Z)", text, re.S)
    if not m:
        return {}
    try:
        data = yaml.safe_load(m.group(1))
    except yaml.YAMLError:
        return {}
    return data if isinstance(data, dict) else {}


def _field(front, key):
    """A front-matter key, at the top or under metadata:."""
    if key in front:
        return front[key]
    meta = front.get("metadata")
    return meta.get(key) if isinstance(meta, dict) else None


def _personal(front):
    scope = str(_field(front, "scope") or "").strip().lower()
    return scope in PERSONAL or any(_field(front, k) is True for k in PERSONAL)


def _added(front, path):
    created = _field(front, "created")
    if isinstance(created, dt.datetime):
        return (created if created.tzinfo else created.replace(tzinfo=dt.timezone.utc)).timestamp()
    if isinstance(created, dt.date):
        return dt.datetime(created.year, created.month, created.day, tzinfo=dt.timezone.utc).timestamp()
    if isinstance(created, str):
        try:
            t = dt.datetime.fromisoformat(created.strip().replace("Z", "+00:00"))
            return (t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)).timestamp()
        except ValueError:
            pass
    return os.path.getmtime(path)


def rules(project=None):
    """Every rule in the coordinator's memory: [{project, file, name, description, added}].
    Raises CantTell when this machine has no Claude Code memory (for that project)."""
    out, found = [], False
    for pdir in claude._projects():
        mem = os.path.join(pdir, "memory")
        if not os.path.isdir(mem):
            continue
        where = claude._decoded(pdir) or os.path.basename(pdir)
        if project and project.lower() not in (pdir + " " + where).lower():
            continue
        found = True
        for path in sorted(glob.glob(os.path.join(glob.escape(mem), "*.md"))):
            fn = os.path.basename(path)
            if fn == "MEMORY.md":
                continue
            try:
                with claude._open(path) as f:
                    front = _front(f.read().decode("utf-8", "replace"))
            except (OSError, PermissionError) as e:     # fail closed: an unread note might be a rule
                raise CantTell(f"can't read the memory file {fn}: {e}")
            kind = str(_field(front, "type") or "").strip().lower()
            if kind not in RULE_TYPES or _personal(front):
                continue
            out.append({"project": where, "file": fn, "name": str(front.get("name") or fn[:-3]),
                        "description": str(front.get("description") or ""), "added": _added(front, path)})
    if not found:
        raise CantTell("no Claude Code memory on this machine" + (f" for {project!r}" if project else ""))
    return out


# ------------------------------------------------------------------ the company's copies
def _entries(data):
    """A rules file's entries: a list of them, a mapping whose lists hold them, or a mapping
    of id -> entry."""
    if isinstance(data, list):
        return [e for e in data if isinstance(e, dict)]
    if isinstance(data, dict):
        lists = [v for v in data.values() if isinstance(v, list)]
        if lists:
            return [e for v in lists for e in v if isinstance(e, dict)]
        return [dict(v, id=v.get("id", k)) for k, v in data.items() if isinstance(v, dict)]
    return []


def company(paths):
    """Every entry of the company's rules files: [(file, id, text)]. Raises CantTell when a
    file is missing, can't be parsed, or holds no entries."""
    import yaml
    if not paths:
        raise CantTell("no company rules file: pass --rules, or set VECTOR_COMPANY_RULES")
    out = []
    for p in paths:
        try:
            with open(p, encoding="utf-8") as f:
                data = yaml.safe_load(f)
        except OSError as e:
            raise CantTell(f"can't read the company rules file {p}: {e.strerror or e}")
        except yaml.YAMLError as e:
            raise CantTell(f"the company rules file {p} isn't YAML: {str(e).splitlines()[0]}")
        entries = _entries(data)
        if not entries:
            raise CantTell(f"the company rules file {p} holds no entries")
        for e in entries:
            out.append((p, str(e.get("id", "")), _flat(e)))
    return out


def _flat(v):
    if isinstance(v, dict):
        return " ".join(_flat(x) for x in v.values())
    if isinstance(v, (list, tuple)):
        return " ".join(_flat(x) for x in v)
    return "" if v is None else str(v)


def _stem(w):
    """A word without its plural, possessive or tense ending: merging, merged, merges -> merg."""
    w = w.removesuffix("'s").strip("'-")
    for end in ("ing", "ed", "es", "s", "e"):
        if w.endswith(end) and len(w) - len(end) >= 4:
            return w[:-len(end)]
    return w


def _words(text):
    return {_stem(w) for w in re.findall(r"[a-z][a-z'-]{3,}", text.lower()) if w not in _STOP}


def copy_of(rule, entries):
    """The company entry that is this rule's copy, as (file, id, how), or None."""
    names = {n for n in (rule["name"], rule["file"][:-3]) if len(n) >= 3}
    for p, eid, text in entries:
        for n in names:
            if re.search(r"(?<![\w-])" + re.escape(n) + r"(?![\w-])", text, re.I):
                return p, eid, "names it"
    want = _words(rule["description"])
    if len(want) >= MIN_WORDS:
        for p, eid, text in entries:
            if len(want & _words(text)) >= WORD_SHARE * len(want):
                return p, eid, "carries its words"
    return None


# ------------------------------------------------------------------ the check
def check(rules_paths, project=None, hours=WINDOW_H, now=None):
    """{"copied": [...], "waiting": [...], "overdue": [...]}, each rule with its age in hours."""
    now = time.time() if now is None else now
    entries = company(rules_paths)
    out = {"copied": [], "waiting": [], "overdue": []}
    for r in rules(project):
        row = {"project": r["project"], "file": r["file"], "description": redact(claude._clip(r["description"], 200)),
               "age_h": round(max(0.0, now - r["added"]) / 3600, 1)}
        found = copy_of(r, entries)
        if found:
            row["copy"] = {"file": os.path.basename(found[0]), "id": found[1], "how": found[2]}
            out["copied"].append(row)
        elif now - r["added"] > hours * 3600:
            out["overdue"].append(row)
        else:
            out["waiting"].append(row)
    return out


def _say(res, hours):
    lines = []
    for row in res["overdue"]:
        lines.append(f"OVERDUE  {row['project']}/{row['file']}: no company copy after {row['age_h']} h"
                     f" (over {hours} h): {row['description']}")
    for row in res["waiting"]:
        lines.append(f"waiting  {row['project']}/{row['file']}: no company copy yet ({row['age_h']} h old)")
    for row in res["copied"]:
        c = row["copy"]
        lines.append(f"copied   {row['project']}/{row['file']}: {c['file']} {c['id']} ({c['how']})".rstrip())
    n = len(res["overdue"])
    lines.append(f"{n} rule{'s' if n != 1 else ''} in the coordinator's memory with no company copy after {hours} h;"
                 f" {len(res['waiting'])} waiting, {len(res['copied'])} copied")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python3 -m holo.vector.rulecopy",
                                 description="Flag rules in the coordinator's Claude Code memory with no company copy.")
    ap.add_argument("--rules", action="append", default=[],
                    help="the company's rules file (YAML); repeat for several. Default: $VECTOR_COMPANY_RULES")
    ap.add_argument("--project", help="only this Claude Code project's memory")
    ap.add_argument("--hours", type=float, default=WINDOW_H, help="how long a rule may wait for its copy (24)")
    ap.add_argument("--json", action="store_true", help="the report as JSON")
    a = ap.parse_args(argv)
    paths = a.rules or [p for p in os.environ.get("VECTOR_COMPANY_RULES", "").split(os.pathsep) if p]
    hours = int(a.hours) if a.hours == int(a.hours) else a.hours
    try:
        res = check(paths, a.project, a.hours)
    except CantTell as e:
        print(f"can't tell: {e}", file=sys.stderr)
        return 2
    print(json.dumps(res, indent=2) if a.json else _say(res, hours))
    return 1 if res["overdue"] else 0


if __name__ == "__main__":
    sys.exit(main())
