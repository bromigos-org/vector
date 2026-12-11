"""VECTOR's tools on the LAN, for his brain on Hermes (the homelab's Hermes deployment).

The one assistant is VECTOR: Hermes in the homelab is the brain (phone, schedules, background
work), this desktop is the body. The brain reaches the desktop's tools here: the same server
mcp_server.build() publishes (and whatever it publishes, it publishes), served as streamable
HTTP on the workstation's LAN address, behind a bearer token. Every call still goes through
tools.call(), so VECTOR's own limits hold whoever calls: the allowlists and argument checks,
the shell's refusals, no real money, Vault values never returned. The Hermes side adds its own
per-tool allowlist on top (homelab repo, helm/agents).

    ~/.local/share/bromigos/venv-brain/bin/python -m holo.vector.mcp_lan
    (bromigos-vector-mcp.service; https://vector-mcp.<lan.domain>/mcp through the lab's front
    door, or http://<this host>:8765/mcp directly)

  token     ~/.local/share/bromigos/vector-mcp-token (mode 600); the same value is in Vault
            (the private notes say where), which Hermes reads through ESO. Without a token
            file the server refuses to start.
  bind      the address this machine uses to reach the LAN gateway (private overlay
            netmap.gateway.ip; VECTOR_MCP_HOST overrides), port 8765 (VECTOR_MCP_PORT).
            Never 0.0.0.0 or loopback.
  clients   the private overlay's vector_mcp.clients (CIDRs), else the /16 around the bind
            address (VECTOR_MCP_CLIENTS overrides, comma-separated); then the token.
  name      the TLS name the lab's front door serves this at: vector_mcp.host, else
            vector-mcp.<lan.domain> (VECTOR_MCP_PUBLIC_HOST overrides). The front door (the
            gateway's nginx terminates TLS with the lab CA's wildcard, the cluster's Traefik
            routes the name here) passes that Host through, so it is on the DNS-rebinding
            list beside this host's own names.
  proxies   the front door's addresses: vector_mcp.proxies (CIDRs; VECTOR_MCP_PROXIES
            overrides, comma-separated). Set, only the front door may connect (a direct
            client gets 403, so the bearer never crosses the LAN in clear), and the client
            network is checked on the right-most X-Forwarded-For address that isn't one of
            the proxies, which is the client the front door saw.
  learned   with no proxies set and a front-door name known, the server learns them from
            the lab's own routing (BROMI-1668): it asks https://<name>/mcp/.front-door/<nonce>
            itself, a one-time path only it knows; the request comes back through the front
            door, and the peer it arrives from plus the X-Forwarded-For hops after this
            host's own address are the front door. From then on the direct path is closed.
            Asked again every 10 minutes (a failed ask keeps what was learned). Until the
            first answer, and where no front door answers at all, it serves as before.
            VECTOR_MCP_FRONT_DOOR=off turns learning off.
Every request is logged (time, client, status; never the token or the body) to
~/.local/state/bromigos/vector-mcp.log; tool calls are in the usual vector-audit.log.
"""
import hmac
import ipaddress
import json
import os
import secrets
import socket
import ssl
import sys
import threading
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from mcp.server.transport_security import TransportSecuritySettings  # noqa: E402

from holo.private import PRIV  # noqa: E402
from holo.vector import mcp_server  # noqa: E402

TOKEN_FILE = os.path.expanduser("~/.local/share/bromigos/vector-mcp-token")
LOG = os.path.expanduser("~/.local/state/bromigos/vector-mcp.log")
PORT = int(os.environ.get("VECTOR_MCP_PORT", "8765"))
PROBE = "/mcp/.front-door/"       # the one-time path the server asks itself through the front door
LEARN_EVERY = 600                 # seconds between asks once learned
LEARN_RETRY = 15                  # seconds between asks until the first answer


def host_names(host):
    """The names a client may use for this host (DNS-rebinding protection checks Host): the
    hostname, the LAN's reverse-DNS name for the bound address, and <short>.<lan.domain>."""
    short = socket.gethostname().split(".")[0]
    names = {short, socket.getfqdn()}
    try:
        name, aliases, _ = socket.gethostbyaddr(host)
        names.update([name, *aliases])
    except OSError:
        pass
    domain = PRIV.get("lan.domain", "")
    if domain:
        names.add(f"{short}.{domain}")
    return sorted(n for n in names if n)


def client_networks(host):
    raw = os.environ.get("VECTOR_MCP_CLIENTS") or PRIV.get("vector_mcp.clients", [])
    if isinstance(raw, str):
        raw = raw.split(",")
    nets = [ipaddress.ip_network(c.strip(), strict=False) for c in raw if c and c.strip()]
    return nets or [ipaddress.ip_network(f"{host}/16", strict=False)]


def public_host():
    """The name the lab's front door serves this at (TLS ends there), or "" when none is known."""
    name = os.environ.get("VECTOR_MCP_PUBLIC_HOST") or PRIV.get("vector_mcp.host", "")
    if not name and PRIV.get("lan.domain", ""):
        name = "vector-mcp." + PRIV.get("lan.domain")
    return name.strip().lower()


def proxies():
    """The front door's peer addresses (CIDRs): only they may connect when set."""
    raw = os.environ.get("VECTOR_MCP_PROXIES") or PRIV.get("vector_mcp.proxies", [])
    if isinstance(raw, str):
        raw = raw.split(",")
    return [ipaddress.ip_network(c.strip(), strict=False) for c in raw if c and c.strip()]


def allowed_hosts(host, names, public):
    """Host headers DNS-rebinding protection accepts: this host's own names on the port, and the
    front door's name as it forwards it (no port, or :443)."""
    out = [f"{h}:{PORT}" for h in (host, *names)]
    if public:
        out += [public, f"{public}:443"]
    return out


def _within(addr, nets):
    try:
        ip = ipaddress.ip_address(addr)
    except ValueError:
        return False
    return any(ip in n for n in nets)


def forwarded_client(headers, nets):
    """The right-most X-Forwarded-For address that isn't one of the proxies: the client the front
    door saw (entries to its left were written by the client and prove nothing)."""
    chain = [a.strip() for a in headers.get(b"x-forwarded-for", b"").decode("latin-1").split(",") if a.strip()]
    for addr in reversed(chain):
        if not _within(addr, nets):
            return addr
    return None


def front_door_nets(peer, xff, host):
    """The front door's addresses from the server's own request as it arrived: the peer and every
    X-Forwarded-For hop after this host's own address (the client the front door saw). None when
    the chain doesn't hold this host, or the peer is this host (no front door in between)."""
    chain = [a.strip() for a in (xff or "").split(",") if a.strip()]
    if host not in chain or peer == host:
        return None
    hops = chain[len(chain) - 1 - chain[::-1].index(host) + 1:]
    nets = []
    for addr in (peer, *hops):
        try:
            net = ipaddress.ip_network(addr)
        except ValueError:
            return None
        if addr != host and net not in nets:
            nets.append(net)
    return nets or None


def _fetch(url):
    with urllib.request.urlopen(urllib.request.Request(url, method="GET"), timeout=10,
                                context=ssl.create_default_context()) as r:
        return r.status


class FrontDoor:
    """The front door's addresses, learned by asking the server itself through it (module doc,
    `learned`). `nets` is empty until the first answer."""

    def __init__(self, name, host, fetch=_fetch):
        self.name, self.host, self.fetch = name, host, fetch
        self.nets = []
        self._nonce = None
        self._seen = None

    def record(self, nonce, peer, xff):
        """The server's half: True (and kept) only for the ask in flight."""
        if not self._nonce or not hmac.compare_digest(nonce.encode(), self._nonce.encode()):
            return False
        self._seen = (peer, xff)
        return True

    def ask(self):
        """One ask; True when it taught the addresses."""
        self._nonce, self._seen = secrets.token_urlsafe(24), None
        try:
            self.fetch(f"https://{self.name}{PROBE}{self._nonce}")
        except Exception:
            pass
        finally:
            self._nonce = None
        nets = front_door_nets(*self._seen, self.host) if self._seen else None
        if not nets:
            return False
        if nets != self.nets:
            log(event="front_door", proxies=[str(n) for n in nets])
        self.nets = nets
        return True

    def keep_learning(self, sleep=time.sleep):
        sleep(2)                       # the server is listening by then
        while True:
            sleep(LEARN_EVERY if self.ask() else LEARN_RETRY)


def lan_address():
    """The source address of the route to the LAN gateway: the LAN interface, not 0.0.0.0."""
    if os.environ.get("VECTOR_MCP_HOST"):
        return os.environ["VECTOR_MCP_HOST"]
    gateway = PRIV.get("netmap.gateway.ip", "")
    if not gateway:
        sys.exit("vector-mcp: no LAN gateway in the private overlay (netmap.gateway.ip); set VECTOR_MCP_HOST")
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect((gateway, 9))            # no packet is sent; this only picks the route
        return s.getsockname()[0]
    finally:
        s.close()


def log(**kw):
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG, "a") as f:
        f.write(json.dumps({"t": time.strftime("%Y-%m-%dT%H:%M:%S%z"), **kw}) + "\n")


class Gate:
    """ASGI middleware: client network (behind the front door: the peer must be the front door,
    and the client it forwards must be in the network), then a constant-time bearer check.
    Lifespan passes through."""

    def __init__(self, app, token, clients, proxies=(), door=None):
        self.app = app
        self.token = token.encode()
        self.clients = clients
        self.proxies = list(proxies)
        self.door = door

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        peer = (scope.get("client") or ("?", 0))[0]
        headers = dict(scope.get("headers") or [])
        path = scope.get("path") or ""
        if self.door is not None and path.startswith(PROBE):
            mine = self.door.record(path[len(PROBE):], peer, headers.get(b"x-forwarded-for", b"").decode("latin-1"))
            await send({"type": "http.response.start", "status": 204 if mine else 404, "headers": []})
            await send({"type": "http.response.body", "body": b""})
            return
        proxies = self.proxies or (self.door.nets if self.door is not None else [])
        if proxies:
            client = forwarded_client(headers, proxies) if _within(peer, proxies) else None
            ok_net = client is not None and _within(client, self.clients)
        else:
            client = peer
            ok_net = _within(peer, self.clients)
        auth = headers.get(b"authorization", b"")
        ok_tok = auth.startswith(b"Bearer ") and hmac.compare_digest(auth[7:].strip(), self.token)
        if not (ok_net and ok_tok):
            log(client=client or "?", peer=peer, path=scope.get("path"), status=403 if not ok_net else 401)
            body = b'{"error": "forbidden"}'
            await send({"type": "http.response.start", "status": 403 if not ok_net else 401,
                        "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
            await send({"type": "http.response.body", "body": body})
            return
        log(client=client, peer=peer, path=scope.get("path"), method=scope.get("method"), status="pass")
        return await self.app(scope, receive, send)


def main():
    try:
        with open(TOKEN_FILE) as f:
            token = f.read().strip()
    except OSError:
        sys.exit(f"vector-mcp: no token at {TOKEN_FILE}; refusing to serve on the LAN without one")
    if len(token) < 32:
        sys.exit("vector-mcp: token too short")
    host = lan_address()
    if host in ("0.0.0.0", "::") or host.startswith("127."):
        sys.exit(f"vector-mcp: refusing to bind {host}; set VECTOR_MCP_HOST to the LAN address")
    public = public_host()
    allowed = allowed_hosts(host, host_names(host), public)
    clients = client_networks(host)
    front = proxies()
    door = None
    if not front and public and os.environ.get("VECTOR_MCP_FRONT_DOOR", "").lower() != "off":
        door = FrontDoor(public, host)
        threading.Thread(target=door.keep_learning, name="front-door", daemon=True).start()
    server = mcp_server.build()
    # Stateless: no Mcp-Session-Id. 2026-07-28 clients send self-contained requests anyway, and an
    # older client's initialize still works; a restart here (or of the front door) strands no session.
    app = server.streamable_http_app(
        host=host, stateless_http=True,
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True, allowed_hosts=allowed, allowed_origins=[]))
    import uvicorn
    log(event="start", host=host, port=PORT, clients=[str(n) for n in clients], name=public,
        proxies=[str(n) for n in front], learning=door is not None)
    uvicorn.run(Gate(app, token, clients, front, door), host=host, port=PORT, log_level="warning", proxy_headers=False)


if __name__ == "__main__":
    main()
