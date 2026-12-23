#!/usr/bin/env python3
"""The company-copy check (holo/vector/rulecopy.py): a rule in the coordinator's Claude Code
memory with no company copy is flagged once it is a day old (vector#90).

    python3 tools/test-rule-copy.py

A throwaway Claude Code home (VECTOR_CLAUDE_HOME) holds one project's memory, and a throwaway
company rules file holds the copies. Every file is made up; nothing real is read, nothing is
sent and no model is called. Exit 1 on any failure.

The memory files have the shape Claude Code's own memory writes: one Markdown file per note,
front matter with `name`, `description` and `metadata.type` (user, feedback, project or
reference), the body below, and MEMORY.md as the index (the memory instructions Claude Code
gives its sessions, read 2026-12-23); the older shape with `type:` at the top is covered too.
The files are opened through claude.py's own allowlist (claude._open), not a stand-in: a file
outside it is refused here as it is for VECTOR's Claude tools.

The rules file has the shape of the company's rules (an `id`, `kind`, `area`, `date`, the
rule's text and its `why` per entry, under `rules:`); the real file lives in the control
repository, which this repository can't read, so its exact key names are not checked here:
the check reads every value of an entry, whatever its key.
"""
import io
import json
import os
import subprocess
import sys
import tempfile
import time
from contextlib import redirect_stderr, redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
TMP = tempfile.mkdtemp(prefix="vector-rulecopy-test-")
HOME = os.path.join(TMP, "home")
CLAUDE = os.path.join(HOME, ".claude")
os.makedirs(HOME)
os.environ.update(HOME=HOME, VECTOR_CLAUDE_HOME=CLAUDE, VECTOR_CLAUDE_TASKS=os.path.join(TMP, "tasks"))
os.environ.pop("VECTOR_COMPANY_RULES", None)
sys.path.insert(0, REPO)

from holo.vector import rulecopy  # noqa: E402

BAD = [0]
NOW = time.time()
DAY = 86400
BODY = "BODYMARKER the owner's own words stay in the note"


def ok(cond, what, detail=""):
    print(f"{'pass' if cond else 'FAIL'}  {what}" + (f"  ({detail})" if detail and not cond else ""))
    BAD[0] += not cond


MEM = os.path.join(CLAUDE, "projects", "-home-someone-work", "memory")
os.makedirs(MEM)


def note(fn, front, age_h=0.0, body=BODY):
    path = os.path.join(MEM, fn)
    with open(path, "w") as f:
        f.write("---\n" + front.strip("\n") + "\n---\n\n" + body + "\n")
    t = NOW - age_h * 3600
    os.utime(path, (t, t))
    return path


def rules_file(text, name="company-rules.yml"):
    path = os.path.join(TMP, name)
    with open(path, "w") as f:
        f.write(text)
    return path


def run(*args):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = rulecopy.main(list(args))
    return code, out.getvalue(), err.getvalue()


with open(os.path.join(MEM, "MEMORY.md"), "w") as f:
    f.write("- [Index](x.md) — the index is never a rule\n")

# the rules
note("no-force-push.md", """
name: no-force-push
description: Never force-push a branch another session is working on
metadata:
  type: feedback
""", age_h=30)
note("cite-the-decision.md", """
name: cite-the-decision
description: Quote the decision record's id whenever a pull request follows one
metadata:
  type: feedback
""", age_h=40)
note("tests-before-merge.md", """
name: tests-before-merge
description: Merge only after reading every check's conclusion and finding each one green
metadata:
  type: feedback
""", age_h=50)
note("fresh-rule.md", """
name: fresh-rule
description: Label every preview render with the commit it came from
metadata:
  type: feedback
""", age_h=2)
note("dated-rule.md", """
name: dated-rule
description: Write release notes in plain words for people who never read code
type: feedback
created: %s
""" % time.strftime("%Y-%m-%d", time.gmtime(NOW - 3 * DAY)), age_h=0)

# the owner's personal and private notes, and notes that are not rules
note("user-role.md", "name: user-role\ndescription: The owner's role and the hours they like to work\n"
     "metadata:\n  type: user\n", age_h=100)
note("ref-dashboard.md", "name: ref-dashboard\ndescription: Where the build dashboard lives\n"
     "metadata:\n  type: reference\n", age_h=100)
note("proj-deadline.md", "name: proj-deadline\ndescription: The release is due before the holidays\n"
     "metadata:\n  type: project\n", age_h=100)
note("personal-pref.md", "name: personal-pref\ndescription: Answer in short sentences, the owner likes it\n"
     "metadata:\n  type: feedback\n  scope: personal\n", age_h=100)
note("private-pref.md", "name: private-pref\ndescription: Keep the family calendar out of summaries\n"
     "metadata:\n  type: feedback\n  private: true\n", age_h=100)
note("no-front.md", "", age_h=100, body="A note with no front matter at all")
os.utime(os.path.join(MEM, "no-front.md"), (NOW - 100 * 3600, NOW - 100 * 3600))

RULES = rules_file("""
rules:
  - id: CR-1
    kind: rule
    area: merge
    date: 2026-12-20
    rule: Never rewrite a branch someone else is on.
    why: A session lost its work.
    memory: no-force-push
  - id: CR-2
    kind: rule
    area: merge
    date: 2026-12-21
    rule: Before merging, read the conclusion of every check and refuse unless each one is green.
    why: Red changes were merged on a guess.
  - id: CR-3
    kind: rule
    area: docs
    date: 2026-12-21
    rule: Docs follow the code.
    why: They fell behind.
""")

res = rulecopy.check([RULES], now=NOW)
files = {k: sorted(r["file"] for r in v) for k, v in res.items()}
ok(files["overdue"] == ["cite-the-decision.md", "dated-rule.md"],
   "a rule a day old with no company copy is flagged", files)
ok("no-force-push.md" in files["copied"] and "tests-before-merge.md" in files["copied"]
   and "fresh-rule.md" not in files["copied"],
   "a rule with a company copy that names it is not flagged", files)
how = {r["file"]: r["copy"] for r in res["copied"]}
ok(how.get("no-force-push.md", {}).get("id") == "CR-1" and how["no-force-push.md"]["how"] == "names it",
   "the copy found by name is the entry that names it", how)
ok(how.get("tests-before-merge.md", {}).get("id") == "CR-2"
   and how["tests-before-merge.md"]["how"] == "carries its words",
   "a company entry that carries the rule's words is its copy", how)
ok(files["waiting"] == ["fresh-rule.md"], "a rule under a day old waits and is not flagged", files)
ok("dated-rule.md" in files["overdue"], "a note's own created: date counts, not the file's time", files)
seen = [f for v in files.values() for f in v]
ok(not any(f in seen for f in ("user-role.md", "ref-dashboard.md", "proj-deadline.md", "personal-pref.md",
                               "private-pref.md", "no-front.md", "MEMORY.md")),
   "personal and private notes stay out", seen)

code, out, err = run("--rules", RULES)
ok(code == 1 and "OVERDUE" in out and "cite-the-decision.md" in out, "an overdue rule makes the check exit 1",
   (code, out, err))
ok("BODYMARKER" not in out and "BODYMARKER" not in json.dumps(res), "a note's body is never printed")
ok("2 rules in the coordinator's memory with no company copy after 24 h" in out, "the summary counts them", out)

code, out, _ = run("--rules", RULES, "--hours", "200")
ok(code == 0 and "OVERDUE" not in out, "with nothing overdue the check exits 0", (code, out))

code, out, _ = run("--rules", RULES, "--json")
ok(code == 1 and sorted(r["file"] for r in json.loads(out)["overdue"]) == files["overdue"],
   "--json gives the same report", out)

os.environ["VECTOR_COMPANY_RULES"] = RULES
code, _, _ = run()
ok(code == 1, "VECTOR_COMPANY_RULES names the rules file", code)
os.environ.pop("VECTOR_COMPANY_RULES")

# a slug inside another word is not a copy
near = rules_file("rules:\n  - id: CR-9\n    rule: the cite-the-decision-maker is someone else\n", "near.yml")
res2 = rulecopy.check([near], now=NOW)
ok("cite-the-decision.md" in [r["file"] for r in res2["overdue"]],
   "a name inside a longer word is not a copy", res2)

# can't tell: exit 2, never "nothing overdue"
code, _, err = run()
ok(code == 2 and "no company rules file" in err, "no rules file: exit 2", (code, err))
code, _, err = run("--rules", os.path.join(TMP, "missing.yml"))
ok(code == 2 and "can't read" in err, "a missing rules file: exit 2", (code, err))
code, _, err = run("--rules", rules_file("rules: [unclosed\n", "bad.yml"))
ok(code == 2 and "isn't YAML" in err, "a rules file that isn't YAML: exit 2", (code, err))
code, _, err = run("--rules", rules_file("{}\n", "empty.yml"))
ok(code == 2 and "no entries" in err, "a rules file with no entries: exit 2", (code, err))
code, _, err = run("--rules", RULES, "--project", "nothing-like-it")
ok(code == 2 and "no Claude Code memory" in err, "no coordinator memory: exit 2", (code, err))

# the allowlist: a memory file that leads outside Claude Code's records is refused, and the check can't tell
outside = os.path.join(TMP, "outside.md")
with open(outside, "w") as f:
    f.write("---\nname: outside\nmetadata:\n  type: feedback\n---\nnot Claude Code's\n")
os.symlink(outside, os.path.join(MEM, "zz-outside.md"))
code, _, err = run("--rules", RULES)
ok(code == 2 and "zz-outside.md" in err, "a memory file outside Claude Code's records is not read: exit 2",
   (code, err))
os.remove(os.path.join(MEM, "zz-outside.md"))

# as a module, the way a person or a timer runs it
p = subprocess.run([sys.executable, "-m", "holo.vector.rulecopy", "--rules", RULES], cwd=REPO,
                   capture_output=True, text=True, env=dict(os.environ))
ok(p.returncode == 1 and "OVERDUE" in p.stdout, "python3 -m holo.vector.rulecopy runs", (p.returncode, p.stderr))

print("ok" if not BAD[0] else f"{BAD[0]} failed")
sys.exit(1 if BAD[0] else 0)
