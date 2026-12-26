# Interfaces

This page is for code that talks to VECTOR: bromigOS's bar, live layer and keyboard
module, scripts, and other AI agents. It covers the launcher's commands, the control
socket, the state file, the event feed and the MCP servers.

## The launcher

`bromigos-holo` (`bin/bromigos-holo`) starts the daemon and sends it commands.
`bromigos vector <command>` is the same thing. bromigOS starts the daemon at login, so
VECTOR can [speak up](safety.md#speaking-up) before you first use him. Any command that
needs him starts the daemon too, if it isn't running.

| Command | What it does |
|---|---|
| `bromigos-holo start` | Starts the daemon if it isn't running. Says `started` or `already running`. Shows no window and sends him nothing; login runs it |
| `bromigos-holo vector` | Shows or minimizes VECTOR |
| `bromigos-holo vector-show` | Shows him, never minimizes (the app launcher's entry) |
| `bromigos-holo ask "…"` | Asks him something without typing in his window |
| `bromigos-holo ask --file PATH [--file PATH …] "…"` | The same, with files or images attached ([safety.md](safety.md#attachments)) |
| `bromigos-holo conversation` | Turns conversation mode on or off |
| `bromigos-holo chat` | Pins his chat box shown, or folds it away |
| `bromigos-holo history` | Opens or closes past conversations |
| `bromigos-holo ptt on`, `ptt off` | Push to talk, bound to Super+V press and release |
| `bromigos-holo gallery [model]` | Opens or closes the hologram gallery |
| `bromigos-holo gallery-show [model]` | Opens the gallery, never closes it |
| `bromigos-holo mute [on\|off\|toggle\|status]` | His voice only. On its own, it toggles |
| `bromigos-holo voice [auto\|<voice>\|cycle]` | Pins a voice by its key in `voice.json`'s `voices` (`main`), or lets him choose |
| `bromigos-holo off`, `on` | The emergency switch ([safety.md](safety.md#the-emergency-switch)). Neither starts the daemon |
| `bromigos-holo switch [status\|toggle]` | Says on or off. `toggle` switches him off at once, or asks YES before switching him on (Super+Ctrl+Esc, the bar) |
| `bromigos-holo shell [on\|off\|stop]` | `on` and `off` are the old names of the switch. `stop` stops the running command only |
| `bromigos-holo guard log [N]` | The guard's audit log, the last N changes (30 by default), in local time |
| `bromigos-holo status` | Prints the daemon's state as JSON, or "not running". Never starts him |
| `bromigos-holo stop [now]` | Stops the daemon after the current turn, waiting 90 s at most. With `now`, stops it at once. He stays stopped until a start or a command that needs him |
| `bromigos-holo restart [now]` | Stops the daemon the same way, then starts it |
| `bromigos-holo log` | Shows the end of the daemon's log, `~/.local/state/bromigos/holo.log` |
| `bromigos-holo evals [--only CAT] [--task ID] [--list]` | Runs the eval suite ([development.md](development.md#evals)) |
| `bromigos-holo setup [brain\|voice\|voice-cpu]` | Builds a Python environment ([configuration.md](configuration.md#python-environments)) |

The old `pilot` commands still work. VECTOR was called PILOT before.

### His service

Where a systemd user manager runs, the daemon is the user service `bromigos-vector.service`
(`packaging/bromigos-vector/`, installed in `/usr/lib/systemd/user`). The launcher starts,
stops and restarts it. The service isn't enabled: bromigOS's Hyprland defaults run
`bromigos-holo start` at login, after `bromigos session adopt`. To keep him from starting
at login, set `bromigos.vector_autostart = false` in your `~/.config/hypr/hyprland.lua`
(bromigOS's `desktop/hypr/hyprland.lua`). He then starts the first time you use him.

- **He comes back after a crash.** The service has `Restart=on-failure`. After 5 starts
  in 5 minutes it gives up rather than loop. `bromigos vector start`, or any command
  that needs him, gives it a fresh try.
- **A stop you ask for stays a stop.** `bromigos-holo stop`, an update's restart and the
  end of the session all stop the daemon cleanly, and the service doesn't bring it back.
  `stop` also stops the service, so a daemon that's about to come back after a crash
  stays down.
- **The emergency switch doesn't stop the daemon.** It stops his commands, his turn and
  his speech, as [safety.md](safety.md#the-emergency-switch) says. Those commands run in
  `vector-sandbox.slice`, not in the service. While he's off, he keeps running and
  `status` says so.
- **It runs only while a Hyprland session runs.** Its `ExecCondition` is
  `bromigos-holo ready`, the same check as bromigOS's bar. The daemon runs under the live
  session's display (`bromigos session exec bromigos-holo run`). Its log is still
  `~/.local/state/bromigos/holo.log`.
- **Only the daemon belongs to the service** (`KillMode=process`). His voice server keeps
  its models loaded across his restarts and exits by itself when it's idle, as before.

So "not running" from `bromigos vector status` means one of three things: you stopped
him, he hasn't been started this session (the login start is off and you haven't used
him yet), or he failed. When the service knows he crashed, `status` adds a line saying
he's coming back, or that the service gave up and how to start him again.

Without a user manager, such as in a nested test desktop or a throwaway runtime directory,
or with `BROMIGOS_NO_UNITS=1`, the launcher starts the daemon detached, as before. A
launcher run from a checkout does the same, because the service runs the package's code.

## The control socket

The daemon listens on `$XDG_RUNTIME_DIR/bromigos-holo.sock`, a Unix socket with mode 600.
A client connects, sends one command as text, such as `status` or `ask what time is it`,
and reads one reply. The daemon answers within 5 seconds. Besides the launcher's
commands, it accepts `release` (hand the keyboard back) and `say …` (speak a short notice;
the build watcher uses it).

`ask --file` arrives as `ask-files` and a JSON object, `{"text": "…", "files": ["/abs/path",
…]}`. The daemon refuses it from a caller in another mount namespace or in his sandbox's
slice, so only you hand him files.

The emergency switch sends `switch off <who>` and `switch on <who>` after it has written
or removed its files. The daemon answers these at once, outside its main loop. `switch off`
stops his command, his turn and his speech. `switch on` only refreshes what he shows: it
can't turn him on while a marker is there.

## The state file

`$XDG_RUNTIME_DIR/bromigos-vector.json` says what VECTOR is doing now. The daemon rewrites
it atomically whenever it changes.

| Field | Values |
|---|---|
| `state` | `idle`, `listening`, `thinking`, `speaking` or `error` |
| `mood` | `calm`, `excited`, `concerned` or `alarmed` |
| `voice` | The voice in use |
| `voice_mode` | `auto`, or the pinned voice |
| `voices` | Every voice in `voice.json`'s order, each `{"role", "name", "colour"}` |
| `voice_colour` | The colour of the voice in use |
| `muted`, `conversation`, `shown` | True or false |
| `unread` | Replies you haven't seen |
| `model` | The brain's model |
| `watching` | Watch mode's details while it's on, else null |
| `suppressed` | A notice held back because of what's on screen, else null |
| `switch` | `on`, or `off` while the emergency switch is off |

Colours are the ones his construct shows, in the theme's hues.

Readers in bromigOS:

- the bar's VECTOR icon (`desktop/waybar/scripts/vector.py`)
- the live layer's worlds
- the keyboard module, whose dial steps through `voices` and whose lighting follows
  `voice_colour` and the mood

`tools/test-state.py` tests the voices and colour fields.

## Event feed

VECTOR tells the desktop what he's doing through
`$XDG_RUNTIME_DIR/bromigos-vector-events.jsonl` (`holo/vector/events.py`). Each line is
one JSON object:

```json
{"v": 1, "t": "2026-10-09T14:02:31.120-07:00", "ts": 1791579751.12, "type": "tool.end", "id": "4242-7", "name": "web_search", "ok": true, "ms": 812, "outcome": "5 items"}
```

The file rotates to `.1` at about 5 MB. It never holds memory text, file contents or
secret values. Readers must ignore types and fields they don't know.

| Type | Fields |
|---|---|
| `memory.recall` | `space`, `ids`, `n`, `ms`, `source` |
| `memory.file` | `space`, `category` |
| `memory.forget` | `space`, `n` |
| `tool.start` | `id`, `name`, `args` (a short summary) |
| `tool.end` | `id`, `name`, `ok`, `ms`, `outcome` |
| `task.progress` | `task`, `title`, `step`, `note`, `state`, `pct` |
| `git.push` | `repo`, `branch`, `sha`, `ok` |
| `ci.result` | `repo`, `sha`, `workflow`, `status`, `conclusion`, `url` |
| `argo.sync` | `app`, `action`, `sync`, `health`, `revision` |
| `k8s.action` | `action`, `namespace`, `kind`, `name`, `replicas`, `ok` |
| `vault.op` | `op`, `path`, `key` (never a value) |
| `shift.show` | `ref`, `short`, `link`, `lane`, `state`, `pr_url` (the ticket's lane and state phrase, and its pull request's URL or `null`, from the shift's own tracker data) |
| `browser.action` | What his browser did |
| `voice.stt`, `voice.first_audio` | Speech timings |
| `skill.load` | The skill he loaded |

bromigOS's live layer draws the feed in its decks (`live/live/vfeed.py` there).

In a call, the holo projector under his portrait follows the feed too: started with
`--feed`, `holo/portrait.py` shows each `shift.show` written after it started as a `ticket`
projection, with the ticket's lane, its state phrase and its pull request's link. BRODEC's
desktop panel shows that projector. The link is a hit region on the `regions` line,
`{"id": "pr", "url": "https://github.com/…/pull/44", "x", "y", "w", "h"}`, and the caller opens
the URL on a click. Only a GitHub pull request URL becomes a link. With `pr_url` null the
projector says "no pull request". The caller's next `project` command replaces the ticket.

```bash
python3 holo/portrait.py --size 132 --shm "$XDG_RUNTIME_DIR/holo.shm" --projector 426 220 --scale 2 --feed
```

`--feed PATH` follows another file. The portrait protocol is in `holo/portrait.py`'s
docstring, and the projection's fields are in `holo/projector.py`'s. `holo/callfeed.py` turns the
event into the projection.

## MCP servers

`holo/vector/mcp_server.py` publishes his read tools as an MCP server, for other agents on
this machine. Every call still goes through his tool gate, with the same checks and audit
log.

```bash
cd /usr/lib/bromigos/vector
~/.local/share/bromigos/venv-brain/bin/python -m holo.vector.mcp_server             # stdio
~/.local/share/bromigos/venv-brain/bin/python -m holo.vector.mcp_server --http 8770 # HTTP on 127.0.0.1
```

`holo/vector/mcp_lan.py` serves the same tools, plus his desktop actions, over HTTP on
your LAN. It's for a setup where another assistant on your homelab uses this desktop's
tools.

- It needs a bearer token in `~/.local/share/bromigos/vector-mcp-token`, and refuses to
  start without one.
- It never binds to all interfaces or to loopback.
- It accepts only the client networks it's told about.
- It logs every request without the token or the body.
- It can sit behind your lab's TLS front door: a reverse proxy that ends TLS with your lab's
  certificate and forwards `vector-mcp.<your LAN domain>` to this port. That name is on its
  DNS-rebinding list. It learns the front door's addresses by itself: it asks
  `https://vector-mcp.<your LAN domain>/mcp/.front-door/<one-time code>` and reads, on the
  request that comes back, the address it arrived from and the `X-Forwarded-For` hops after its
  own. From then on only the front door may connect, so the token never crosses the LAN in
  clear; it asks again every 10 minutes. Until a front door answers (or where there is none) it
  serves directly, as before. `vector_mcp.proxies` in the private overlay (or
  `VECTOR_MCP_PROXIES`) sets the addresses instead; `VECTOR_MCP_FRONT_DOOR=off` turns learning
  off. The client network is checked on the client the front door forwarded (the right-most
  `X-Forwarded-For` entry that isn't a proxy). `tools/test-mcp-lan.py` checks the gate. A
  package update restarts the service (`packaging/bromigos-vector/restart.toml`).

Both speak MCP 2026-07-28 and the older protocol from the same pipe or endpoint, through the
official SDK (`mcp` 2.x): a 2026-07-28 client calls `server/discover` and sends self-contained
requests with no session, and an older client still starts with `initialize`. The HTTP servers
are stateless (no `Mcp-Session-Id`), so a restart strands no client.

Every tool carries MCP's hints. Read tools are read-only, and only `web_search`, `web_fetch` and
`github` are marked open-world. Each act tool has one reviewed row in `ACT_HINTS`
(`mcp_server.py`): read-only, destructive (deletes, overwrites, stops or reverts something),
idempotent and open-world (the internet, GitHub, nolgia). An act tool without a row isn't
published. `tools/test-mcp.py` checks both protocol eras and the hints.

The module's docstring lists its settings. The package doesn't start either server. When
the LAN server runs as the user service `bromigos-vector-mcp`, `bromigos update` restarts it
after the package upgrades, so the new code serves at once
(`packaging/bromigos-vector/restart.toml`).

## Lab model gateway

Look for these names in the lab model gateway's per-caller usage counts. VECTOR
sends each name in the request's `user` field.

| Caller name | What the call does |
|---|---|
| `vector-brain` | Runs the chat model for VECTOR's brain |
| `vector-memory` | Embeds memories for search or extracts facts from a conversation |
| `vector-eyes` | Asks the vision model to interpret an image |
| `vector-briefing` | Writes a briefing |
| `vector-alerts` | Explains a burst of lab alerts |

## In a terminal, without the desktop (bromigOS Field Kit)

bromigOS's Field Kit and bromigOS Server have no desktop, so the hologram and this package
don't run there. They have their own terminal screen for VECTOR, in bromigos-core
(`bromigos fieldkit vector`, the VECTOR section of the Field Kit menu). It reuses what this
repository defines rather than a second personality:

- **Who he is:** where this package is installed, the screen takes its prompt from
  `holo/vector/persona.py` (`persona.build()`), up to the desktop's tool rules. Without it, a
  short summary of the same "who you are" sections, which says where it came from.
- **The emergency switch:** the same markers `holo/vector/switch.py` reads. Any one present,
  he can talk but runs nothing; it's checked again just before anything runs.
- **Hard limits:** never money, never secrets, never the switch, as in [safety.md](safety.md).

What he can do there is narrower than on the desktop: he proposes Field Kit's own repairs,
each shown with its exact change, and nothing runs until the person approves it on the
screen. His brain is the lab's model over the local network, or a configured service when
online. bromigOS's `docs/fieldkit-vector.md` has the details.
