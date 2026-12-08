"""VECTOR's tools as an MCP server: the read tools for background workers (stdio, or
`--http PORT` on 127.0.0.1), plus ACT, his desktop actions, for his brain on Hermes (mcp_lan.py
serves build() on the LAN behind a token). `--readonly` or VECTOR_MCP_READONLY=1 publishes
the read tools alone.

The read tools: Desktop actions (launch, panel, wallpaper, scan,
notes_append), memory writes (remember, forget) and the UI tools (show_hologram,
open_gallery, set_voice) are not. Every call still goes through tools.call(), so the
allowlist, the argument checks and the audit log are the same as on the desktop.

    ~/.local/share/bromigos/venv-brain/bin/python -m holo.vector.mcp_server

Protocol: the official SDK (mcp 2.3, requirements/brain.txt) serves MCP 2026-07-28 (stateless:
`server/discover`, every request carries its version in `_meta`) and the older `initialize`
handshake (2025-11-25 and before) from the same stdio pipe or HTTP endpoint; the client picks.
"""
import functools
import inspect
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from mcp.server.caching import CacheHint  # noqa: E402
from mcp.server.mcpserver import MCPServer  # noqa: E402
from mcp.types import ToolAnnotations  # noqa: E402

from holo.vector import tools  # noqa: E402

READ_ONLY = ["system_stats", "lab_status", "k8s_get", "k8s_logs", "k8s_events", "argocd_apps", "prometheus_query",
             "lab_vault_status",
             "github", "gnosis_search", "knowledge_search", "web_search", "web_fetch", "docs_search", "docs_read", "notes_read", "time_now", "calendar_month",
             "media_search", "media_status", "media_upcoming", "media_recent", "tv_channels",
             "claude_sessions", "claude_search", "shift_status", "shift_session"]
# Claude Code off the desktop: its sessions and a search, and claude_read as the latest view
# only (CLAUDE_LATEST: a fixed signature, latest=True, no tool output). Never here: its memory
# files and logs (claude_memory, claude_logs), reading aloud and follow mode.
DESKTOP_ONLY = {"tv_play", "tv_remote", "tv_cast_targets", "tv_cast", "tv_cast_control", "tv_cast_handback", "tv_channel_create", "tv_tune", "tv_channel_delete","claude_memory", "claude_logs", "claude_say_latest", "claude_follow"}


# Desktop-local actions for VECTOR's brain on Hermes (served on the LAN by mcp_lan.py).
# Every one runs through tools.call(), so its limits are enforced inside the tool, whoever
# calls: the terminal's refusals (run_detached), vector-operator's RBAC and admission
# (k8s_*), Vault's policy and no values back (vault_*), the nolgia credit cap (an over-cap
# spend needs the host's answer on the desktop line, so over MCP it fails closed), the eyes'
# blocklist and in-memory captures. Not here: the terminal itself (run_shell), the desktop
# UI and voice tools, memory writes, and the build loop (it lives in the desktop daemon).
ACT = ["k8s_restart", "k8s_scale", "k8s_delete_pod", "k8s_run_job", "argocd_sync", "argocd_refresh", "argocd_wait",
       "ci_watch", "kb_write", "vault_list", "vault_put", "vault_copy", "app_search", "launch_app", "run_detached",
       "open_path", "windows", "window", "changes_check", "github_repo_create", "nolgia_catalog", "nolgia_credits",
       "nolgia_read", "nolgia_generate", "nolgia_review", "look", "read_screen_text", "active_window",
       "conversation_history", "my_setup", "load_skill", "hologram_deck", "snapshot_create", "snapshot_list",
       "snapshot_undo", "briefing_now", "quiet", "media_get", "media_language", "tv_channel_add_item", "tv_channel_remove_item"]
# What each act tool does to the world, as MCP tool annotations: hints a client may show or act
# on (Hermes asks a person before any tool not marked read-only; other hosts confirm destructive
# ones). Reviewed tool by tool against its code on 2026-12-07 (BROMI-1667):
#   readOnly     changes nothing (a read, a wait, a look at the screen)
#   destructive  may delete, overwrite, stop or revert something; False: it only adds
#   idempotent   the same call again changes nothing more
#   openWorld    reaches past this workstation and the lab: the internet, GitHub, nolgia
# A tool in ACT without a row here isn't published (build() refuses it), so a new act tool
# can't go out with guessed hints.
#                          readOnly destructive idempotent openWorld
ACT_HINTS = {
    "k8s_restart":            (False, True,  False, False),  # replaces the running pods
    "k8s_scale":              (False, True,  True,  False),  # scaling down stops pods
    "k8s_delete_pod":         (False, True,  False, False),  # a StatefulSet's pod comes back under the same name
    "k8s_run_job":            (False, False, False, False),  # a new Job each call
    "argocd_sync":            (False, True,  True,  False),  # applies git over the live state
    "argocd_refresh":         (False, False, True,  False),  # Argo re-reads git; nothing applied
    "argocd_wait":            (True,  False, True,  False),
    "ci_watch":               (True,  False, True,  True),   # GitHub Actions
    "kb_write":               (False, False, False, False),  # adds a note; never replaces one
    "vault_list":             (True,  False, True,  False),  # key names only
    "vault_put":              (False, True,  False, False),  # replaces the key's value (generated anew each call)
    "vault_copy":             (False, True,  True,  False),  # replaces dst's value
    "app_search":             (True,  False, True,  False),
    "launch_app":             (False, False, False, False),
    "run_detached":           (False, True,  False, True),   # any command the terminal allows
    "open_path":              (False, False, False, True),   # a URL opens in the browser
    "windows":                (True,  False, True,  False),
    "window":                 (False, True,  False, False),  # close
    "changes_check":          (True,  False, True,  False),
    "github_repo_create":     (False, False, False, True),   # refuses a name that exists; creates and pushes
    "nolgia_catalog":         (True,  False, True,  True),
    "nolgia_credits":         (True,  False, True,  True),
    "nolgia_read":            (True,  False, True,  True),
    "nolgia_generate":        (False, False, False, True),   # spends credits
    "nolgia_review":          (True,  False, True,  True),   # the image goes to the vision model
    "look":                   (True,  False, True,  False),
    "read_screen_text":       (True,  False, True,  False),
    "active_window":          (True,  False, True,  False),
    "conversation_history":   (True,  False, True,  False),
    "my_setup":               (True,  False, True,  False),
    "load_skill":             (True,  False, True,  False),
    "hologram_deck":          (False, False, False, False),  # the live layer's display only
    "snapshot_create":        (False, False, False, False),
    "snapshot_list":          (True,  False, True,  False),
    "snapshot_undo":          (False, True,  False, False),  # reverts files
    "briefing_now":           (True,  False, True,  True),   # reads GitHub's CI too
    "quiet":                  (False, False, True,  False),
    "media_get":              (False, False, False, True),   # downloads from the internet
    "media_language":         (False, True,  True,  False),  # set replaces the languages
    "tv_channel_add_item":    (False, False, False, False),
    "tv_channel_remove_item": (False, True,  True,  False),
}
# The read tools that reach past the workstation and the lab (their results are the open web's).
OPEN_WORLD_READS = {"web_search", "web_fetch", "github"}
# Tool lists don't change while the server runs (plugins load at start), so a client may reuse
# them for five minutes; private: they depend on the server's mode (LAN or local).
CACHE = {"tools/list": CacheHint(ttl_ms=300_000), "server/discover": CacheHint(ttl_ms=300_000)}


def hints(name):
    """The ToolAnnotations a published tool carries."""
    if name in ACT_HINTS:
        ro, de, idem, ow = ACT_HINTS[name]
        return ToolAnnotations(readOnlyHint=ro, destructiveHint=de, idempotentHint=idem, openWorldHint=ow)
    return ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True,
                           openWorldHint=name in OPEN_WORLD_READS)


def version():
    try:
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                               "VERSION")) as f:
            return f.read().strip()
    except OSError:
        return ""


def _wrap(name):
    fn = tools.FUNCS[name]
    desc = tools.SPECS[name][0]

    @functools.wraps(fn)
    def call(**kwargs):
        result, _ = tools.call(name, {k: v for k, v in kwargs.items() if v is not None})
        try:
            return json.loads(result)
        except ValueError:
            return result
    sig = inspect.signature(fn)
    if name == "system_stats":                 # its `live` parameter is the desktop's, not the caller's
        sig = sig.replace(parameters=[])
    call.__signature__ = sig
    call.__doc__ = desc
    return call, desc


def claude_latest(session: str = "", limit: int = 10):
    """The latest messages of a Claude Code session (redacted): session is an id or a few words
    ('the bromigOS one'); empty picks the live one. Off the desktop this is the only view:
    no paging back, no tool output."""
    result, _ = tools.call("claude_read", {"session": session or None, "limit": max(1, min(int(limit or 10), 20)),
                                           "latest": True})
    try:
        return json.loads(result)
    except ValueError:
        return result


def build(desktop=None):
    """desktop: also publish ACT (the LAN server for Hermes does; VECTOR_MCP_READONLY=1 turns it off).
    The stdio server for local background workers stays read-only unless asked."""
    if desktop is None:          # the LAN server (mcp_lan) publishes the actions; local stdio stays read-only
        desktop = ("holo.vector.mcp_lan" in sys.modules or __import__("__main__").__spec__ is not None
                   and getattr(__import__("__main__").__spec__, "name", "") == "holo.vector.mcp_lan") \
            and os.environ.get("VECTOR_MCP_READONLY") != "1" and "--readonly" not in sys.argv
    server = MCPServer("vector", title="VECTOR", version=version(), cache_hints=CACHE, instructions="VECTOR's tools on the operator's workstation: read views of the "
                                              "machine, the homelab, the user's own systems and the docs, and (on the LAN server) "
                                              "his desktop actions, each with its limits enforced inside the tool. "
                                              "Nothing here trades, arms, or returns a secret value.")
    from . import plugins
    own = [n for n, t in plugins.TOOLS.items() if t.get("mcp") and t["level"] == "read" and n not in READ_ONLY]
    for name in READ_ONLY + own:            # and the plugins' read tools that ask to be here (plugins.tool mcp=True)
        if name not in tools.FUNCS or name in DESKTOP_ONLY:   # the homelab's read tools come with bromigos-homelab
            continue
        fn, desc = _wrap(name)
        server.add_tool(fn, name=name, description=desc, annotations=hints(name))
    if "claude_read" in tools.FUNCS:
        server.add_tool(claude_latest, name="claude_read", description=claude_latest.__doc__,
                        annotations=hints("claude_read"))
    if desktop:
        missing = [n for n in ACT if n not in ACT_HINTS]
        if missing:
            raise RuntimeError(f"vector-mcp: act tools without reviewed hints (ACT_HINTS): {missing}")
        for name in ACT:
            if name not in tools.FUNCS:
                continue
            fn, desc = _wrap(name)
            server.add_tool(fn, name=name, description=desc, annotations=hints(name))
    return server


if __name__ == "__main__":
    srv = build()
    if "--http" in sys.argv:
        import anyio
        port = int(sys.argv[sys.argv.index("--http") + 1])
        anyio.run(lambda: srv.run_streamable_http_async(host="127.0.0.1", port=port, stateless_http=True))
    else:
        srv.run()
