#!/usr/bin/env python3
"""VECTOR's MCP servers (holo/vector/mcp_server.py, mcp_lan.py) on MCP 2026-07-28 and the older protocol.

    ~/.local/share/bromigos/venv-brain/bin/python tools/test-mcp.py

- Every act tool the LAN server publishes has one reviewed row of hints (ACT_HINTS), and the
  rows say what the tools do (snapshot_undo reverts, web_fetch reaches the open web, ...).
- Over HTTP (the LAN server's stateless app, on 127.0.0.1 here) a 2026-07-28 client gets
  `server/discover`, `tools/list` and `tools/call` with no handshake and no session, and an
  older client still gets `initialize` and then its calls; both see the same hints.
- Over stdio the same two eras work from one pipe.
- DNS-rebinding protection: a Host header outside the allowed list gets 421.

HOME is a temporary folder, so nothing here reads the operator's private overlay or writes
his audit log; the only tool called is time_now. Exit 1 on any failure.
"""
import ast
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, REPO)
TMP = tempfile.mkdtemp(prefix="vector-mcp-test-")
# A pip --user install (CI's) lives under the real HOME: keep the stdio subprocesses finding it.
os.environ.setdefault("PYTHONUSERBASE", __import__("site").getuserbase())
os.environ.update(HOME=TMP, BROMIGOS_PRIVATE_CONFIG=os.path.join(TMP, "none.json"))
os.environ.pop("VECTOR_MCP_READONLY", None)
try:                                   # CI: no bromigos-core, so no private overlay module; an empty one,
    import bromigos_private  # noqa: F401   as on a fresh clone (holo/private.py), the same as test-memory-versions.py's
except ImportError:
    with open(os.path.join(TMP, "bromigos_private.py"), "w") as f:
        f.write("def data(): return {}\ndef present(): return False\ndef get(key, default=None): return default\n"
                "def url(name, path='', default=''): return default\ndef vault(name, default=''): return default\n"
                "def vault_root(default=''): return default\ndef lan_domain(default=''): return default\n"
                "def path(name, default=''): return default\nPATH = ''\n")
    sys.path.insert(0, TMP)
    # the stdio servers below are subprocesses: they need the stub too
    os.environ["PYTHONPATH"] = os.pathsep.join(filter(None, [TMP, os.environ.get("PYTHONPATH", "")]))
NEW, OLD = "2026-07-28", "2025-11-25"

BAD = [0]


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond else f"  {detail}"))
    if not cond:
        BAD[0] += 1


# ------------------------------------------------------------------ the hints table, from source
src = open(os.path.join(REPO, "holo/vector/mcp_server.py")).read()
lists = {t.id: ast.literal_eval(n.value) for n in ast.parse(src).body if isinstance(n, ast.Assign)
         for t in n.targets if isinstance(t, ast.Name) and t.id in ("READ_ONLY", "ACT", "ACT_HINTS")}
ACT, HINTS = lists["ACT"], lists["ACT_HINTS"]
ok(set(ACT) == set(HINTS), "every act tool has exactly one row of hints", set(ACT) ^ set(HINTS))
ok(all(isinstance(v, tuple) and len(v) == 4 and all(isinstance(b, bool) for b in v) for v in HINTS.values()),
   "each row is (readOnly, destructive, idempotent, openWorld)")
ro = {n for n, v in HINTS.items() if v[0]}
de = {n for n, v in HINTS.items() if v[1]}
ow = {n for n, v in HINTS.items() if v[3]}
ok(not ro & de, "nothing is both read-only and destructive", ro & de)
ok({"k8s_delete_pod", "k8s_scale", "vault_put", "vault_copy", "run_detached", "window", "snapshot_undo",
    "tv_channel_remove_item", "argocd_sync", "media_language"} <= de,
   "the tools that delete, stop, overwrite or revert are destructive", sorted({"snapshot_undo", "tv_channel_remove_item"} - de))
ok(not {"kb_write", "k8s_run_job", "snapshot_create", "tv_channel_add_item", "launch_app", "github_repo_create"} & de,
   "the tools that only add are not destructive")
ok({n for n in HINTS if n.startswith("nolgia")} | {"ci_watch", "github_repo_create", "media_get", "run_detached"} <= ow,
   "nolgia, GitHub, downloads and the terminal are open-world")
ok(not {"vault_put", "vault_copy", "k8s_restart", "launch_app", "media_get", "nolgia_generate"} & ro,
   "nothing that changes something is read-only")

# ------------------------------------------------------------------ the live servers
try:
    import uvicorn  # noqa: F401
    from mcp.server.transport_security import TransportSecuritySettings
except ImportError:
    print("skip: the mcp package isn't installed here (the brain's venv has it)")
    sys.exit(1 if BAD[0] else 0)

from holo.vector import mcp_server  # noqa: E402

srv = mcp_server.build(desktop=True)
s = socket.socket()
s.bind(("127.0.0.1", 0))
PORT = s.getsockname()[1]
s.close()
app = srv.streamable_http_app(host="127.0.0.1", stateless_http=True, transport_security=TransportSecuritySettings(
    enable_dns_rebinding_protection=True, allowed_hosts=[f"127.0.0.1:{PORT}"], allowed_origins=[]))
import uvicorn  # noqa: E402
userver = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=PORT, log_level="error"))
threading.Thread(target=userver.run, daemon=True).start()
for _ in range(100):
    if userver.started:
        break
    time.sleep(0.05)

META = {"io.modelcontextprotocol/protocolVersion": NEW, "io.modelcontextprotocol/clientCapabilities": {},
        "io.modelcontextprotocol/clientInfo": {"name": "test-mcp", "version": "0"}}


def post(body, version=None, host=None):
    h = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
    if version:
        h["MCP-Protocol-Version"] = version
    if version == NEW:
        h["Mcp-Method"] = body["method"]
        if body["method"] == "tools/call":
            h["Mcp-Name"] = body["params"]["name"]
    if host:
        h["Host"] = host
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}/mcp", data=json.dumps(body).encode(), headers=h)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            text, status, sid = r.read().decode(), r.status, r.headers.get("mcp-session-id")
    except urllib.error.HTTPError as e:
        return e.code, None, None
    if text.startswith("event:") or "\ndata:" in text or text.startswith("data:"):
        text = [ln[5:].strip() for ln in text.splitlines() if ln.startswith("data:")][-1]
    return status, json.loads(text) if text else None, sid


st, d, sid = post({"jsonrpc": "2.0", "id": 1, "method": "server/discover", "params": {"_meta": META}}, NEW)
res = (d or {}).get("result", {})
ok(st == 200 and NEW in res.get("supportedVersions", []), "HTTP 2026-07-28: server/discover", d)
info = res.get("_meta", {}).get("io.modelcontextprotocol/serverInfo", {})
ok(info.get("name") == "vector" and info.get("version") == open(os.path.join(REPO, "VERSION")).read().strip(),
   "server/discover names the server and its version", info)
ok(sid is None, "no session id in 2026-07-28")
st, d, _ = post({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {"_meta": META}}, NEW)
tl = (d or {}).get("result", {})
new_tools = {t["name"]: t for t in tl.get("tools", [])}
ok(st == 200 and new_tools, "HTTP 2026-07-28: tools/list with no handshake", d and str(d)[:200])
ok(tl.get("ttlMs") == 300_000 and tl.get("cacheScope") == "private", "tools/list carries its cache hint", tl.get("ttlMs"))
published_act = [n for n in ACT if n in new_tools]
ok(published_act, "the LAN mode publishes act tools")
wrong = []
for n in published_act:
    a = new_tools[n].get("annotations") or {}
    want = dict(zip(("readOnlyHint", "destructiveHint", "idempotentHint", "openWorldHint"), HINTS[n]))
    if {k: a.get(k) for k in want} != want:
        wrong.append((n, a))
ok(not wrong, "every act tool carries its row of hints", wrong[:3])
reads = [n for n in lists["READ_ONLY"] if n in new_tools]
ok(reads and all(new_tools[n]["annotations"]["readOnlyHint"] is True for n in reads), "the read tools are read-only")
ok(all(new_tools[n]["annotations"]["openWorldHint"] is (n in mcp_server.OPEN_WORLD_READS) for n in reads)
   and new_tools.get("web_fetch", {}).get("annotations", {}).get("openWorldHint", True),
   "only the open web's reads are open-world")
st, d, _ = post({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                 "params": {"name": "time_now", "arguments": {}, "_meta": META}}, NEW)
r = (d or {}).get("result", {})
ok(st == 200 and r.get("resultType") == "complete" and not r.get("isError"), "HTTP 2026-07-28: tools/call", d)

st, d, _ = post({"jsonrpc": "2.0", "id": 4, "method": "initialize", "params": {
    "protocolVersion": OLD, "capabilities": {}, "clientInfo": {"name": "old", "version": "0"}}})
ok(st == 200 and (d or {}).get("result", {}).get("protocolVersion") == OLD, "HTTP 2025-11-25: initialize", d)
st, d, _ = post({"jsonrpc": "2.0", "id": 5, "method": "tools/list", "params": {}}, OLD)
old_tools = {t["name"]: t for t in (d or {}).get("result", {}).get("tools", [])}
ok(st == 200 and set(old_tools) == set(new_tools), "HTTP 2025-11-25: the same tools after initialize", st)
ok(all(old_tools[n].get("annotations") == new_tools[n].get("annotations") for n in published_act),
   "both eras see the same hints")

st, _, _ = post({"jsonrpc": "2.0", "id": 6, "method": "server/discover", "params": {"_meta": META}}, NEW,
                host="attacker.example:80")
ok(st == 421, "a Host outside the allowed list gets 421 (DNS-rebinding protection)", st)
userver.should_exit = True

# ------------------------------------------------------------------ stdio, both eras on one pipe
ERR = os.path.join(TMP, "stdio.err")
p = subprocess.Popen([sys.executable, "-m", "holo.vector.mcp_server"], cwd=REPO, stdin=subprocess.PIPE,
                     stdout=subprocess.PIPE, stderr=open(ERR, "a"), text=True)


def rpc(body):
    p.stdin.write(json.dumps(body) + "\n")
    p.stdin.flush()
    while True:
        line = p.stdout.readline()
        if not line:
            with open(ERR) as f:              # the server died: say why
                print(f.read()[-2000:])
            return {}
        msg = json.loads(line)
        if msg.get("id") == body.get("id"):
            return msg


d = rpc({"jsonrpc": "2.0", "id": 1, "method": "server/discover", "params": {"_meta": META}})
ok(NEW in d.get("result", {}).get("supportedVersions", []), "stdio 2026-07-28: server/discover", d)
d = rpc({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {"_meta": META}})
stdio_tools = {t["name"] for t in d.get("result", {}).get("tools", [])}
ok(stdio_tools and not set(ACT) & stdio_tools, "stdio stays read-only: no act tools", sorted(set(ACT) & stdio_tools)[:3])
p.stdin.close()
p.wait(timeout=10)
p = subprocess.Popen([sys.executable, "-m", "holo.vector.mcp_server"], cwd=REPO, stdin=subprocess.PIPE,
                     stdout=subprocess.PIPE, stderr=open(ERR, "a"), text=True)
d = rpc({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
    "protocolVersion": OLD, "capabilities": {}, "clientInfo": {"name": "old", "version": "0"}}})
ok(d.get("result", {}).get("protocolVersion") == OLD, "stdio 2025-11-25: initialize", d)
p.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
d = rpc({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
ok({t["name"] for t in d.get("result", {}).get("tools", [])} == stdio_tools, "stdio 2025-11-25: the same tools")
p.stdin.close()
p.wait(timeout=10)

print("FAILED" if BAD[0] else "all passed")
sys.exit(1 if BAD[0] else 0)
