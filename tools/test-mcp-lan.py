#!/usr/bin/env python3
"""VECTOR's LAN tool server's gate (holo/vector/mcp_lan.py), direct and behind the lab's TLS front door.

    python3 tools/test-mcp-lan.py

- Direct (no proxies set): a client in the network with the bearer passes; outside the network
  403; without the bearer, or with a wrong one, 401. As before.
- Behind the front door (proxies set): only the front door may connect, so a client in the
  network talking to the port directly gets 403 even with the bearer (it would send it in
  clear); through the front door the network is checked on the client it forwarded (the
  right-most X-Forwarded-For entry that isn't a proxy), so a forged left-hand entry proves
  nothing; the bearer is still required.
- DNS-rebinding protection's list holds this host's names on the port and the front door's
  name as it forwards it; the name comes from vector_mcp.host or vector-mcp.<lan.domain>.

The MCP SDK isn't needed: its two imports are stubbed, and the gate wraps a fake app. Only
documentation addresses (192.0.2.0/24, 198.51.100.0/24, 203.0.113.0/24) appear. Exit 1 on any failure.
"""
import asyncio
import json
import os
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
TMP = tempfile.mkdtemp(prefix="vector-mcp-lan-test-")
PRIVATE = os.path.join(TMP, "private.json")
with open(PRIVATE, "w") as f:
    json.dump({"lan": {"domain": "lab.example"}}, f)
os.environ.update(HOME=TMP, BROMIGOS_PRIVATE_CONFIG=PRIVATE)
for k in ("VECTOR_MCP_PROXIES", "VECTOR_MCP_PUBLIC_HOST", "VECTOR_MCP_CLIENTS"):
    os.environ.pop(k, None)
try:                                   # CI: no bromigos-core, so no private overlay module. A small one
    import bromigos_private  # noqa: F401   that reads BROMIGOS_PRIVATE_CONFIG the way the real one does
except ImportError:
    with open(os.path.join(TMP, "bromigos_private.py"), "w") as f:
        f.write("import json, os\n"
                "def data():\n"
                "    try:\n"
                "        with open(os.environ['BROMIGOS_PRIVATE_CONFIG']) as f:\n"
                "            return json.load(f)\n"
                "    except (KeyError, OSError, ValueError):\n"
                "        return {}\n"
                "def present(): return bool(data())\n"
                "def get(key, default=None):\n"
                "    v = data()\n"
                "    for part in key.split('.'):\n"
                "        if not isinstance(v, dict) or part not in v:\n"
                "            return default\n"
                "        v = v[part]\n"
                "    return v\n"
                "def lan_domain(default=''): return get('lan.domain', default)\n")
    sys.path.insert(0, TMP)

ts = types.ModuleType("mcp.server.transport_security")
ts.TransportSecuritySettings = object
for name in ("mcp", "mcp.server"):
    sys.modules.setdefault(name, types.ModuleType(name))
sys.modules["mcp.server.transport_security"] = ts
import holo.vector  # noqa: E402
stub = types.ModuleType("holo.vector.mcp_server")
sys.modules["holo.vector.mcp_server"] = holo.vector.mcp_server = stub

from holo.vector import mcp_lan  # noqa: E402
import ipaddress  # noqa: E402

BAD = [0]


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond else f"  {detail}"))
    if not cond:
        BAD[0] += 1


TOKEN = "t" * 40
NET = [ipaddress.ip_network("192.0.2.0/24")]
FRONT = [ipaddress.ip_network("198.51.100.10/32"), ipaddress.ip_network("198.51.100.1/32")]


async def _app(scope, receive, send):
    await send({"type": "http.response.start", "status": 200, "headers": []})
    await send({"type": "http.response.body", "body": b"{}"})


def status(gate, peer, token=TOKEN, xff=None):
    headers = []
    if token is not None:
        headers.append((b"authorization", b"Bearer " + token.encode()))
    if xff is not None:
        headers.append((b"x-forwarded-for", xff.encode()))
    scope = {"type": "http", "client": (peer, 40000), "headers": headers, "path": "/mcp", "method": "POST"}
    sent = []

    async def receive():
        return {"type": "http.request", "body": b""}

    async def send(msg):
        sent.append(msg)
    asyncio.run(gate(scope, receive, send))
    return next(m["status"] for m in sent if m["type"] == "http.response.start")


direct = mcp_lan.Gate(_app, TOKEN, NET)
ok(status(direct, "192.0.2.7") == 200, "direct: a client in the network with the bearer passes")
ok(status(direct, "203.0.113.5") == 403, "direct: outside the network, 403")
ok(status(direct, "192.0.2.7", token=None) == 401, "direct: no bearer, 401")
ok(status(direct, "192.0.2.7", token="x" * 40) == 401, "direct: a wrong bearer, 401")

front = mcp_lan.Gate(_app, TOKEN, NET, FRONT)
ok(status(front, "192.0.2.7") == 403, "front door set: a direct client in the network gets 403, bearer or not")
ok(status(front, "198.51.100.10", xff="192.0.2.7, 198.51.100.1") == 200,
   "through the front door: the forwarded client is in the network, with the bearer: passes")
ok(status(front, "198.51.100.10", xff="192.0.2.7, 198.51.100.1", token=None) == 401,
   "through the front door without the bearer: 401")
ok(status(front, "198.51.100.10", xff="203.0.113.5, 198.51.100.1") == 403,
   "through the front door from outside the network: 403")
ok(status(front, "198.51.100.10", xff="192.0.2.7, 203.0.113.5, 198.51.100.1") == 403,
   "a forged left-hand X-Forwarded-For entry proves nothing (the right-most non-proxy is checked)")
ok(status(front, "198.51.100.10") == 403, "through the front door with no forwarded client: 403")
ok(status(front, "198.51.100.10", xff="198.51.100.1") == 403, "only proxies in the chain: 403")

ok(mcp_lan.public_host() == "vector-mcp.lab.example", "the front door's name is vector-mcp.<lan.domain>",
   mcp_lan.public_host())
os.environ["VECTOR_MCP_PUBLIC_HOST"] = "Tools.Lab.Example"
ok(mcp_lan.public_host() == "tools.lab.example", "VECTOR_MCP_PUBLIC_HOST overrides it")
os.environ.pop("VECTOR_MCP_PUBLIC_HOST")
hosts = mcp_lan.allowed_hosts("192.0.2.20", ["ws", "ws.lab.example"], "vector-mcp.lab.example")
ok(set(hosts) == {f"192.0.2.20:{mcp_lan.PORT}", f"ws:{mcp_lan.PORT}", f"ws.lab.example:{mcp_lan.PORT}",
                  "vector-mcp.lab.example", "vector-mcp.lab.example:443"},
   "DNS-rebinding list: own names on the port, the front door's name as forwarded", hosts)
ok(all(":" in h for h in mcp_lan.allowed_hosts("192.0.2.20", ["ws"], "")), "no name, no portless entry")
ok(mcp_lan.proxies() == [], "no proxies unless set: the direct path stays as it was")
os.environ["VECTOR_MCP_PROXIES"] = "198.51.100.10/32, 198.51.100.1"
ok([str(n) for n in mcp_lan.proxies()] == ["198.51.100.10/32", "198.51.100.1/32"], "VECTOR_MCP_PROXIES")

print("FAILED" if BAD[0] else "all passed")
sys.exit(1 if BAD[0] else 0)
