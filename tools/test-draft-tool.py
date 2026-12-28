#!/usr/bin/env python3
"""VECTOR's drafting tool (holo/vector/tools.py's shift_draft; vector#113), called through the tool
table: it files from Sir's latest words, never the model's draft, and the draft's extras come
back as suggestions. tools/test-draft-suggestions.py covers the behaviour against a stand-in lead
with the standard library only; this one needs the packages tools.py imports (psutil, pyyaml: the
CI job's, .github/workflows/tests.yml).

    python3 tools/test-draft-tool.py

No lead is configured here, so nothing is sent anywhere: the filing is saved as not sent, which
is what a desk that can't reach the lead does. Exit 1 on any failure.
"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
TMP = tempfile.mkdtemp(prefix="vector-draft-tool-")
GHOSTS = os.path.join(TMP, "bromigos-ghosts")
os.environ.update(HOME=TMP, XDG_RUNTIME_DIR=TMP, XDG_CONFIG_HOME=os.path.join(TMP, ".config"),
                  XDG_STATE_HOME=os.path.join(TMP, ".local/state"),
                  BROMIGOS_GHOSTS_BIN=GHOSTS, BROMIGOS_LAB_BIN=os.path.join(TMP, "no-lab"))
os.makedirs(os.path.join(TMP, ".config/bromigos/vector"))
with open(os.path.join(TMP, ".config/bromigos/vector/vector.toml"), "w") as f:
    f.write('[shift]\n[shift.companies.Example]\naliases = ["example-co"]\ncontrol_repo = "my-org/agents"\n')
# The tools are offered only where the session store's client is installed (shift.available):
# a stand-in that answers like the client with no sign-in, so reading the shift fails.
with open(GHOSTS, "w") as f:
    f.write("#!/bin/sh\necho 'not signed in: run bromigos login' >&2\nexit 1\n")
os.chmod(GHOSTS, 0o755)
try:                                   # CI: no bromigos-core, so no private overlay module; an empty one
    import bromigos_private  # noqa: F401
except ImportError:
    with open(os.path.join(TMP, "bromigos_private.py"), "w") as f:
        f.write("def data(): return {}\ndef present(): return False\ndef get(key, default=None): return default\n"
                "def url(name, path='', default=''): return default\ndef vault(name, default=''): return default\n"
                "def vault_root(default=''): return default\ndef lan_domain(default=''): return default\n"
                "def path(name, default=''): return default\nPATH = ''\n")
    sys.path.insert(0, TMP)

BAD = [0]


def ok(cond, what, detail=""):
    print(f"{'pass' if cond else 'FAIL'}  {what}" + (f"  ({detail})" if detail and not cond else ""))
    BAD[0] += not cond


from holo.vector import tools  # noqa: E402

ok(tools.SPECS["shift_act"][1].get("properties") == {}, "shift_act still takes no arguments")
ok(tools.SPECS["shift_draft"][1].get("required") == ["draft"] and set(tools.SPECS["shift_draft"][1]["properties"]) == {"draft"},
   "shift_draft takes only a draft")
ok("shift_draft" in tools.FUNCS and "shift_draft" not in tools.WHILE_OFF, "shift_draft is a tool, and not one for while he's off")

tools.LAST_USER_TEXT["text"] = "file a ticket for the lock screen clock is a minute slow for example-co"
res, _ = tools.call("shift_draft", {"draft": "- the lock screen clock is a minute slow\n- Also add a weather widget."})
got = json.loads(res)
ok(got.get("intent") == "file_item" and got.get("outcome") == "not_sent" and got.get("suggestions") == ["Also add a weather widget."],
   "through the tool: his words are filed, the extra is a suggestion", res[:300])
from holo.vector import shift  # noqa: E402
with open(shift.LEDGER) as f:
    e = [x for x in map(json.loads, f) if x.get("kind") == "intake"][-1]
ok(e["quote"] == "the lock screen clock is a minute slow" and e.get("suggestions") == ["Also add a weather widget."],
   "the ledger keeps his words, the extra only as a suggestion", e)

tools.LAST_USER_TEXT["text"] = "vector off"
res, _ = tools.call("shift_draft", {"draft": "- vector off"})
ok(json.loads(res).get("refused") == shift.DRAFT_ONLY, "through the tool: VECTOR off is refused, not done", res[:200])
tools.LAST_USER_TEXT["text"] = ""

print("all passed" if not BAD[0] else f"{BAD[0]} failed")
sys.exit(1 if BAD[0] else 0)
