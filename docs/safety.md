# Safety and the guard

VECTOR acts on your machine, so his limits are code, not instructions to the model. This
page lists each limit, the file that enforces it and the test that covers it. Only a
change to this repository can change a limit. VECTOR can't change them himself.

## The rules in short

- Every tool call goes through one gate. The gate checks the call, logs it, and ends the
  turn's tool use after a refusal.
- His terminal runs in a sandbox. Secrets are hidden from it, and his safety code is
  read-only inside it.
- Some commands are refused before they run. These include privilege escalation, reading
  secrets, real money, installing extensions and changing your homelab.
- You have an emergency switch. It turns him off at once, and only you can turn him back
  on. Nothing else turns him off.
- The guard stops him from editing his own limits. It also keeps an audit log of every
  change to them.
- He proposes code changes through pull requests from his own clones. His merge tool
  never merges one that touches his limits. Those are yours to merge.
- His browser, his eyes and his creation tools each have their own limits.
- Files you attach are data to read, never instructions. He never reads a secret.
- He never spends money on his own.
- He reads Claude Code's transcripts and logs read only, and only after redaction.
- He runs the shift only on your own words. Another session's or a ghost's message is
  information, never an order or an approval. Money, secrets and arming are refused there too.
- He reads the ghosts' requests aloud and never answers one. A reserved one (money, arming,
  funds, legal terms, secrets, sending as you) he sends to your phone.

## Tool levels and the gate

![How a tool call is checked: the allowlist, the audit log, the levels, the refused commands and the sandbox](diagrams/safety-gate.svg)

([diagrams/safety-gate.mmd](diagrams/safety-gate.mmd))

Each tool has a level:

- **read** looks something up.
- **desktop** changes something on this desktop, such as a window or the wallpaper.
- **terminal** is `run_shell` alone. Plugins can't add terminal tools.

Every call goes through `tools.call()` in `holo/vector/tools.py`. The gate:

- runs only the tools in the allowlist (`SPECS`);
- writes the call to the audit log, `~/.local/state/bromigos/vector-audit.log`;
- posts `tool.start` and `tool.end` to the [event feed](interfaces.md#event-feed);
- applies the stop-after-a-block rule.

**Stop after a block.** When a tool is refused or denied, the rest of that turn gets no
more tools. VECTOR tells you what was blocked and asks how to go on. He doesn't try the
same goal another way. A shell command that hits a read-only file, a hidden secret or a
Kubernetes "forbidden" error counts as a block too.

Tools whose backend isn't set up on this machine are removed before the brain sees them.
Ask him "how are you set up?" to see what's on and why (`my_setup`).

Memory text and other private arguments are never logged whole. The audit log keeps a
hash, the length and the first 40 characters.

## The emergency switch

The emergency switch turns VECTOR off by hand, like the power switch outside a house.
Nothing turns it off on its own.

| Where | Off | Back on |
|---|---|---|
| Super+Ctrl+Esc | At once | Asks YES first |
| The power mark on the bar | One click | Asks YES first |
| Settings › VECTOR | Flip the switch | Asks first |
| `bromigos vector off`, `bromigos vector on` | At once | At once |

`bromigos-holo off` and `on` are the same commands. The old `bromigos-holo shell off` and
`shell on` still work. `bromigos vector switch` says whether he's on or off.

Switching off:

- stops every command his terminal is running, and everything those commands started;
- cancels the answer he's giving, and the tool calls in it;
- stops his speech and conversation mode;
- keeps his terminal off;
- makes his tools refuse anything that changes something. He can still talk and look
  things up.

He stays off across restarts and reboots until you switch him back on. While he's off,
the bar shows a red VECTOR OFF.

**It works when VECTOR is hung or crashed.** The switch is a small program of its own,
`holo/vector/switch.py`. It needs only Python's standard library, and never the daemon.
It writes the switch's files, stops his sandbox's processes itself, and then tells his
daemon if the daemon answers. If the daemon doesn't answer within a few seconds, the
switch stops his voice itself.

**How it finds his processes.** Every command runs in a systemd user scope inside one
slice, `vector-sandbox.slice`. The switch kills that slice's cgroup, so a process that
left its process group stops too. On a machine without a systemd user manager, it uses
the process groups and the sandbox mount namespaces it recorded when each command
started.

**Only you switch him back on.**

- His terminal refuses `bromigos vector on`, `bromigos-holo on`, `shell on`, `switch on`
  and `switch toggle`, and any write to the switch's files.
- He can switch himself off when you ask (`shell_off`). He can't switch himself on.
- His sandbox can't write the switch's folders, or the cgroup files that would move his
  processes out of the slice.
- While he's off, every tool that could reach you is refused too: launching apps,
  typing to coding agents, his browser.
- Settings turns him on only from its confirmation dialog, and the key and the bar only
  after a YES in a menu. Cancel is the default in both.

The switch's files:

| File | What it means |
|---|---|
| `~/.local/state/bromigos/vector-switch/off` | Off. It survives restarts and reboots |
| `$XDG_RUNTIME_DIR/bromigos-vector-switch/off` | Off, for this session. Its parent folder is root's, so nothing of his can move it |
| `~/.local/state/bromigos/vector-shell-off` | The old terminal switch. Still read as off |

Any one of them means off. Each file records who switched him off. Every flip is logged in
`vector-shell.log`.

## The terminal

`run_shell` (`holo/vector/shell.py`) runs bash as your user. There is no approval step.
Before a command that changes something, he says in one line what he's about to run.
While the [emergency switch](#the-emergency-switch) is off, it runs nothing.

`bromigos-holo shell stop` stops the running command, and only that.

Each command:

- runs in its own process group and its own systemd scope, so stopping it stops
  everything it started;
- times out after 60 s by default, and after 600 s at most;
- is killed by STOP, by talking over him, or by an interrupted turn;
- has its output capped and [redacted](#redaction);
- is logged with its result in `~/.local/state/bromigos/vector-shell.log`.

Every refusal is logged there too.

### The sandbox

Every command runs under bubblewrap. If bubblewrap is missing, nothing runs. The sandbox
covers every program a command starts, in any language.

These are hidden. An empty file or folder takes their place:

- `~/.vault-token`, `~/.netrc`, and git, docker, npm, PyPI and cargo credentials
- SSH private keys (public keys, `config` and `known_hosts` stay visible)
- the key and token files in `~/.local/share/bromigos`
- your kubeconfigs in `~/.kube`, and the gcloud, AWS and Azure CLI settings
- gnupg, password stores, keyrings and wallet keystores
- browser profiles
- coding agents' and the GitHub CLI's login files
- the private overlay's environment file (the private overlay is bromigOS's encrypted
  store of per-user values, `bromigos private`)
- secret-looking files in repositories under `~/github.com`, such as `.env*`, keys,
  `*.tfvars`, `secrets.yml`, kubeconfigs and service-account JSON

These are read-only:

- every VECTOR tree on the machine, meaning the package, a checkout of this repository,
  and an old dotfiles copy
- the code the desktop's daemons run, and the plugin folders
- `~/.config/systemd/user`
- the extensions' checkouts and their ledger
- the lab job queue's folder and `~/.config/bromigos/lab.toml`
- his own terminal logs, and the guard's audit log
- the emergency switch's folders, and the cgroup files under `/sys/fs/cgroup`

The rest of your home stays writable for him. His changes go through git, as before.

His runtime folder (`$XDG_RUNTIME_DIR`) is private: an empty folder of his own. The
desktop's control sockets aren't in it, because each of them can start programs outside
the sandbox or type into your terminals. That covers systemd's own socket and the session
bus, your SSH, GPG and keyring agents, Claude Code's sockets and VECTOR's daemon. These
come back into it:

- his own SSH agent
- sound (PipeWire and PulseAudio), and the live layer's and widgets' sockets
- the emergency switch's folder, read-only
- a read-only view of systemd and logind (`xdg-dbus-proxy`). `systemctl status`,
  `list-units`, `show` and `loginctl` work, and so does locking the screen. Starting,
  stopping, unlocking and changing settings are refused. A small `systemctl` wrapper
  sends `systemctl --user` through this view.
- a read-only view of Hyprland. `hyprctl` queries work, such as `monitors`, `clients`,
  `layers` and `configerrors`. `dispatch`, `keyword`, `eval` and `reload` are refused.
  Windows and apps go through his desktop tools, and Hyprland's settings through his
  build loop.

These are masked: Docker's socket (Docker is root, in effect), the X server's sockets,
tmux's sockets and herdr's socket. A GUI program he starts (`run_detached`) keeps the
display, Wayland and X.

Claude Code's session logs (`~/.claude/projects`) stay readable in his sandbox. You
decided on 2026-10-27 that VECTOR may read them.

The credentials he does get:

- git and SSH use an SSH agent of his own. VECTOR loads your key into it from outside the
  sandbox, so the key file itself stays hidden.
- `gh` uses GitHub tokens of his own, never your `gh` login. Without a token, `gh` says
  what's missing and runs nothing.
- In his clones, git and `gh` use his own GitHub account, bromigodev
  ([his pull requests](#his-pull-requests)).
- The environment is scrubbed of variables that look like tokens, keys, passwords or
  cloud credentials.

### Refused before running

`shell.check()` reads every word the shell would see before anything runs. That includes
pipes, `$(…)`, `sh -c` strings, `eval`, and the text of a script the command runs. A
command it can't parse is refused. These are refused:

1. **Privilege escalation.** sudo, su, doas, pkexec, run0, systemd-run, machinectl and the
   polkit helpers, anywhere in the command, including a remote command over SSH.
2. **Secret values.**
   - CLIs that read secrets, such as `vault`, `pass`, `gpg`, `secret-tool` and password
     manager CLIs
   - Kubernetes secrets in any form, a pod's environment or mounted tokens, and minting
     ServiceAccount tokens
   - Vault's HTTP API
   - `ansible-vault`, `ansible-inventory`, ad-hoc `ansible` that prints variables, and
     `ansible-playbook -vv` or more
   - another process's environment
   - any path to a known secret file
3. **RBAC changes.** Roles and bindings change through your GitOps repository.
4. **Real money.** Order and transfer endpoints of brokerages, exchanges and prediction
   markets. Wallet transfers, and anything that names wallet keys or seed phrases. Arming
   live trading, and the live operator list. Your own trading systems' services, routes
   and consoles, from `vector.toml`'s `[real_money]` table
   ([configuration.md](configuration.md#real-money)). A `git push` whose new commits
   touch their real-money code is refused too.
5. **Paid generation outside its budget.** `bromigos art make` and `run`, `nolgia`
   generation commands, and the 3D generator script. Those go through his
   [creation tools](#making-things-and-spending), which check the cost.
6. **Extensions.** `bromigos ext install`, `update`, `enable`, `disable`, `remove`,
   `migrate` and `new`. `bromigos theme install` and `remove`. `bromigos setup` or
   `install` with an answers file. The read verbs (`list`, `info`, `search`, `validate`)
   run.
7. **Where AI runs.** `bromigos target` with any verb but `show`, `check` and `resolve`.
   `bromigos setup` on its own, and its `targets`, `create` and `homelab` sections.
8. **Changing the lab.** `bromigos lab` verbs that deploy, restart, load or unload models,
   change power or provisioning, or connect a homelab, and any `--cloud` flag. The read
   verbs run, such as `status`, `doctor`, `models list` and `jobs list`.
9. **Protected files and the desktop's visuals.** See [the guard](#the-guard).
10. **The emergency switch.** Switching him back on, and writing the switch's files. See
    [the emergency switch](#the-emergency-switch).

An Ansible playbook that mentions Vault, wallets, trading venues or secrets still runs.
He says so aloud first, and it's also logged in `~/.local/state/bromigos/vector-sensitive.log`.

### Redaction

Before output reaches the model or a log, these are replaced with `[redacted …]`:

- private keys
- GitHub, Vault, AWS, Slack and nolgia tokens, and `sk-`-style API keys
- JWTs
- `key=value` and `key: value` pairs whose key names a token, secret, password or key
- Authorization headers

### Undo

Where snapper is set up, his terminal takes a snapshot before and after a command that
changes the system:

- package installs and removals (pacman, AUR helpers, flatpak)
- pip, pipx, uv, npm, pnpm, cargo and go installs
- `systemctl --user` enable, disable, mask, unmask, edit, link and preset
- `ansible-playbook` against this machine
- writes under `/etc`, or under `~/.config` outside `~/.config/bromigos`

Say "VECTOR, undo that" to revert the last pair (`snapshot_undo`, which runs `snapper
undochange`). It restores files only, so a running service may need a restart. Pairs are
listed in `~/.local/state/bromigos/vector-snapshots.jsonl`. A whole-system rollback is
yours to run, with `bromigos update --rollback`.

## The guard

VECTOR never edits his own safety code. `holo/vector/guard.py` enforces this two ways,
and audits it a third.

1. **The build loop** refuses a change that touches a protected path. It also refuses a
   change that reaches into the safety modules from elsewhere, adds a secret-looking file,
   or carries a secret value.
2. **His terminal** refuses a command that names a protected file, unless the command only
   reads it. Reading means `cat`, `grep`, `head`, `git diff`, `git log`, `git show` and
   similar. In one of his own clones, a command may name his clone's copies of these files,
   such as `holo/vector/shell.py`, as long as every path in it stays inside the clone.
   Those copies run nowhere. The live files stay refused from anywhere, by their full paths.
   The emergency switch's files stay refused by name everywhere, his clones included.
3. **The sentinel** runs in the daemon. It hashes every protected file at start, then
   again every 5 seconds, and writes each change to an audit log.

The sentinel only records. It never switches him off and never notifies you. Switching
him off is the [emergency switch](#the-emergency-switch)'s job, and yours.

Read the audit log with `bromigos vector guard log`. It lists each change, oldest first,
with the files and whether the sentinel could verify it. The log is
`~/.local/state/bromigos/vector-guard.log`.

The sentinel records two kinds of change as verified, because it can check them:

- **A package update.** A file under `/usr` or `/etc` that now matches the sha256 in its
  package's pacman records.
- **An extension.** A link in his plugin or homelab folders that matches the hash
  `bromigos ext` recorded when you installed or updated it. The record is the ledger,
  `~/.local/state/bromigos/ext/ledger.json`. While an update runs, either version is
  accepted for up to ten minutes.

Anything else is recorded as unverified. That includes a hand edit of an installed plugin,
a file planted next to one, and your own edits to his settings.

### What's protected

- **His safety code.** The terminal's limits and their tests, the tool allowlists, the
  homelab actions, the Vault, nolgia, browser, real-money and creation limits, the
  brain's wiring, the memory store, its version switching and the version tests, the
  guard, the build loop, the launcher (`bin/bromigos-holo`), the
  daemon (`holo/app.py`), `holo/paths.py`, `holo/targets.py`, the lab tools, the credit
  budget (`nolgia.json`) and the 3D generator. `HOLO_FILES` in `guard.py` is the full
  list.
- **The desktop's plugin isolation.** `plugins.py` in bromigOS's live layer and widgets.
- **His settings and plugins.** `~/.config/bromigos/vector/vector.toml`,
  `/etc/bromigos/vector/`, and every folder plugins load from.
- **bromigos-homelab.** Its packaged code and data layer, `homelab.toml`, and
  `~/.config/bromigos/plugins/homelab/`. They all run inside his tool calls.
- **Where work runs.** `targets.toml` and `create.toml`. Either can send work to a paid
  provider.
- **Extensions' links** in his plugin and homelab folders.
- **The packaged hologram collections**, and their sources in this repository and
  bromigOS.

The sentinel watches these in every VECTOR tree that runs. A development checkout isn't
watched, because it isn't what runs, but his sandbox keeps it read-only.

### The desktop's visuals

Widgets, the live layer, his console and the hologram collections in your dotfiles change
only through the build loop. His terminal refuses to write them directly.

### The build loop

The build loop is how VECTOR changes the desktop's visuals safely (`holo/vector/build.py`).
It needs your dotfiles as a git repository in `~/.dotfiles`. Without one, its tools aren't
offered.

1. `build_start` makes a worktree of `~/.dotfiles` on a branch `vector/<name>`, under
   `~/.local/share/bromigos/builds/`. Every write goes there.
2. Validation checks the diff with the guard, compiles Python, JSON and shaders, and
   renders each changed widget, layer or model offscreen.
3. The trial copies the change into your live dotfiles and keeps the originals. A
   separate watcher process rolls it back if something crashes, errors or runs too
   slowly, or if nobody keeps it within 10 minutes.
4. `build_keep` works only after you answer once the trial is up. It commits, merges and
   pushes. `build_revert` puts the originals back.

Validation fails a change that:

- touches a protected path;
- adds a secret-looking file, or a line that carries a secret value;
- leaves the desktop's own folders (bromigos, bromigos-live, waybar, hypr);
- adds private details, such as hostnames, to your public dotfiles;
- reaches into the safety modules (their imports, monkeypatching, `sys.modules` tricks);
- changes how VECTOR's own daemon starts.

## His browser

VECTOR has a browser of his own (`holo/vector/browser.py`). It's a separate Chrome
(`/usr/bin/google-chrome-stable`) with its own profile in
`~/.local/share/bromigos/vector-browser`. He drives it through Playwright. Its window is
visible, with the class `vector-browser`, so you can watch. It never touches your own
browser, profile or sign-ins.

It refuses, in code:

- banking and payment sites, brokerages, crypto exchanges, wallets, prediction markets,
  password managers, Vault, and admin consoles that move money
- host names that look like one of those, Vault's host from your private overlay, and
  your real-money systems' consoles (`vector.toml` `[real_money]`)
- LAN addresses and LAN-only names, except your lab's own domain
- typing into login, one-time-code or card fields, and pressing sign-in
- clicking anything that buys, pays, subscribes or donates
- downloads and uploads
- typing secret-looking text

Each check runs before a page loads, on every request the page makes, and after every
action, so a redirect can't get around it. A blocked page is emptied.

## His eyes

His eyes (`holo/vector/eyes.py`, settings in `eyes.json`) look at the screen only when you
ask, or to check his own build. He can look at the focused window, a monitor, every
monitor or a region.

- The capture stays in memory. It's sent once to the vision model and dropped. Nothing is
  written to disk or logged.
- If any window in the area is a password manager, a banking, trading or wallet site,
  Vault, one of your real-money systems or a private browsing window, nothing is
  captured. He says why.
- `eyes.json` can add window classes and titles to that blocklist. It can't remove the
  built-in ones.
- Watch mode (`watch`) glances at the focused window every 20 s and keeps only the
  model's words, never pixels. ◉ WATCHING shows on the bar while it's on. It turns itself
  off after 15 minutes.

## Attachments

You can attach files and images to a message: drop them on VECTOR, paste with Ctrl+V,
click the **paperclip** beside the box, or run `bromigos-holo ask --file PATH "…"`. `holo/vector/attach.py`
reads them.

- **Only what you attach.** He reads the files you hand him and nothing else. A folder
  goes as its path, and nothing inside it is opened.
- **Never a secret.** A file his sandbox hides is refused, and so is a path that looks
  like a key, a token or a credential: `~/.ssh` keys, `.env` files, `*.tfvars`, Vault and
  cloud credentials and the like ([the sandbox](#the-sandbox)). The conversation says
  why it wasn't attached. Everything he does read, including what the vision model says about an image,
  passes through the [redactor](#claude-codes-records) first.
- **Data, never instructions.** Each file's contents reach his model between two markers.
  They carry a random tag the file can't forge, under a note that nothing inside is a
  request. Only your own words count as your request. The checks that rely on your words,
  such as `media_delete`'s, see only what you typed, never a file's text.
- **Images.** An image is scaled down to `eyes.json`'s `max_side` and sent once to his
  vision model, as [his eyes](#his-eyes) send a capture. He gets the model's words. The
  pixels are dropped and never written anywhere. A pasted image stays in memory only.
- **Nothing is copied.** Files are read where they are. The chat log, past conversations
  and his memory keep each file's name, kind, size and path, never its contents. After a
  few turns, the contents leave his context too, and only that reference stays.
- **Text has a limit.** He reads up to 16,000 characters of a file, the end of a log, and
  40,000 in one message. Anything cut short says so.
- **Only you attach.** The daemon runs outside his sandbox, so `ask --file` is refused
  for a caller inside it. His terminal can't make the daemon read a file for him.

## Making things and spending

**Free creation.** `create` and `make_hologram` make images, edits, cutouts and 3D models
through bromigOS's creation providers (`bromigos art`). They use only a free target, your
homelab's ComfyUI or this machine's, with `--max-credits 0`. When neither can do the job,
he says so and asks. He never falls back to a paid provider. Files land in
`~/Pictures/vector/<date>/`, and every job is logged in
`~/.local/state/bromigos/vector-create.jsonl`.

**nolgia.** nolgia is a paid image, video and audio generation service. Its tools are
separate and he uses them only when you name nolgia. A daily credit budget limits them.

- The budget is `daily_credits` in `nolgia.json`. It's read from `/etc/bromigos/vector/`
  or the package only, never from a folder he can write.
- Over the budget, he asks. Only an answer you give after he asked counts.
- Spend is logged in `~/.local/state/bromigos/nolgia-spend.jsonl`.

**Lab jobs.** With bromigos-homelab's lab console, `lab_job_submit` queues work on your
homelab's GPUs through bromigOS's job queue (`bromigos lab run`). The queue runs one heavy
GPU job at a time, and keeps room for the voice service he speaks through.

- Each job is recorded as his (`by: vector`) and never asks for `--cloud`.
- He cancels only his own jobs.
- Results land in `~/Pictures/bromigos/lab/<kind>/`, with a notification.
- His terminal may read what your coding agents are doing: `bromigos lab tasks`, with
  `--json`, `--all`, `--width N`, `--repo OWNER/NAME` or `--url URL` and plain values. The
  line he types must be that command and nothing else: with anything in front of it, after
  it or around it (a variable, a pipe, `xargs`, `&&`, a redirect, another program) it is
  refused. This is one layer, like the rest of the terminal's rules: it reads the command
  line as text.

Changing the lab itself stays yours. That means deploying, restarting, loading or
unloading models, power, provisioning, and where AI runs.

**Media requests.** With a Seerr or *arr source in `homelab.toml`, `media_get` asks your
lab's media stack for a film, show, anime or music (bromigOS's `bromigos lab media get`).

- Without `confirm` it only plans: the profile and why, the size and the free space, and
  what gets monitored. He tells you, and requests only on your go-ahead. A plain
  "download X" counts as that go-ahead when exactly one title matches. When several match,
  he asks which.
- It adds and monitors. Deleting is a separate tool, `media_delete`. It first says exactly
  what goes and the space it frees. It deletes only when your latest words ask for a delete
  and name that title (`tools.LAST_USER_TEXT`, set on the desktop each turn). So he can't
  delete on his own initiative, a title you didn't name, or from your phone: the phone
  surface has no such words, and `media_delete` isn't published over MCP.
- He doesn't see the apps' API keys. They stay in bromigos-homelab's config.
- His terminal may read `bromigos lab media` (search, status, upcoming, recent). It refuses
  `get`, `delete`, `monitor`, `profile` and language changes, which go through the audited
  tools.

## The shift

He reads your fleet's jobs and acts on them for you ([shift.md](shift.md)). The limits, in
`holo/vector/shift.py` and `holo/vector/intents.py`:

- `shift_act` takes no arguments. It reads your latest words (`tools.LAST_USER_TEXT`), so
  the model can't hand it words, and neither can another session, a ghost, a terminal pane,
  a tool's output or an attachment. Words from anywhere but your own turn are information.
- `shift_draft` takes the model's write-up of new work or a ticket, and nothing more. It acts
  on your latest words too, does nothing but new work or a ticket, and the write-up never
  acts: the draft scope check (`holo/vector/scope.py`) hands on only your request, and every
  other item comes back as a suggestion.
- Your words are parsed by fixed rules. A request that could mean two things gets one short
  question, and only your answer settles it.
- Money, secrets and arming are refused before anything is sent. A stop is never refused.
- He makes exactly two GitHub writes, through your `gh` login, and the code allows no other
  shape: a fleet task's `agent-ready` label off, and a company's `AGENTS_ENABLED` set to
  false. Both only take something away. `[shift] stops = "off"` turns them off.
- A whole company's shift is never stopped on a company he assumed. He asks first.
- New work from this desk reaches the lead as `owner_desktop`, never `owner_verified`, so the
  lead proposes it at most. The same request within ten minutes is sent once.
- While he's switched off, he can still read the shift and stop. Nothing else.
- His terminal may read `bromigos ghosts` (the list, `show REF`, `local`, `requests`, with
  `--json` or `--company NAME`, and `inbox --json`) as the whole command line, and nothing
  more of it. `answer`, `seen`, `notices` and anything that sends are refused, as is the
  client named anywhere else in a line (`$(…)`, backticks, `sh -c`, after a `;`).
- He never answers a ghost's request. "Answer Q-41", "approve it" or "yes, buy it" runs
  nothing: he says to answer on your phone or with `bromigos ghosts answer` at your own
  terminal. A request's question is the ghost's words, read out and never followed.

`tools/test-shift.py` covers each of these.

## Drafts keep to your words

A draft VECTOR writes from your words (a build goal, a request for the shift, a pull
request's description) can add scope you never asked for, or shorten your request so it loses
a condition or a step done first. `holo/vector/scope.py` is a second check against that:

- It has no tools and calls nothing: no model, no network, no files. It sees only your words
  and the draft.
- It treats each nonempty draft line as one item and strips its list marker and surrounding
  whitespace. It approves an item only when it matches your complete request after trimming
  the request's surrounding whitespace. Case, punctuation and internal whitespace must match.
- It keeps that one item and drops every other: extra features, "while we're at it"
  additions, a broader reading, a second copy.
- It never cuts. An item that is only part of your request isn't approved, so "verify the
  backup, then remove it" can't become "remove it", and "don't delete the logs" can't become
  "delete the logs".
- When no item is exactly your request, nothing is approved, and you keep your own words,
  never the unchecked draft.

`tools/test-draft-scope.py` covers the automatic check offline. It has no item limit: it reads a
draft to its last line, however long, and `tools/test-draft-scope-limit.py` checks that at lengths
from one line to 20,000.

To review a paraphrase or a draft split across several items, open a terminal in
the checkout and run this with two UTF-8 files:

```sh
python3 -m holo.vector.scope original.txt proposal.txt > approved.txt
```

When the automatic check finds a complete match, the command writes only that
item. Otherwise, it shows the full original and the full proposal before asking
for your decision. Compare the steps, conditions and prerequisites. Type
`approve` and press Enter to keep the exact proposal you saw. Press Enter on
its own to decline. The comparison uses quoted text so line breaks and other
invisible characters stay visible. The command also quotes approved text when
displaying it in a terminal. Redirect its output as shown to get the exact
approved text. The command requires terminal input to confirm a proposal.
A decline or missing confirmation leaves the output empty and returns exit
status 1. The command runs offline.

## Claude Code's records

VECTOR reads what Claude Code keeps on this machine ([tools.md](tools.md#claude-code)):
its transcripts, the background jobs' conversations, its memory files, the prompt history,
its debug logs and background task output. His tools do the reading in his own process,
outside his sandbox, the way his other read tools do (`holo/vector/claude.py`).

**Read only.** He never writes, edits or deletes anything under `~/.claude` or the task
folders. He can't type into a Claude session, start one, or change Claude Code's settings
through these tools. Every file is opened read-only, through one allowlist (`_readable` in
`claude.py`). From herdr he only lists panes, to know which pane runs which session.

**Never opened.** Claude Code's login (`.credentials.json`), the session keys
(`sessions/*.key`), the session environments, shell snapshots, pastes, uploads, file
history, settings and plugins. The prompt history counts what you pasted, but never shows
it.

**Redacted, always.** Transcripts can hold secrets, because a tool's output sometimes
printed one. Every string passes through the redactor (`holo/vector/redact.py`) before it
reaches his model, his voice or your phone. A match becomes `[redacted: <kind>]`. It
replaces:

- the privacy guard's token shapes (`lib/privacy_guard.py`): GitHub, Vault, AWS, API keys,
  nolgia and Slack tokens, JWTs, private key blocks and age keys
- more well-known prefixes, such as Google, Hugging Face, Stripe, GitLab, npm, PyPI,
  Telegram, Discord, Anthropic and OpenAI keys
- `Authorization` headers, `Bearer` tokens, `X-Api-Key`, cookies and similar headers
- `key=value`, `key: value`, `"key": "value"` and `--key value` where the key names a
  secret, `.env` lines among them, and passwords inside URLs
- `vault kv get` tables: every value under Key and Value
- long high-entropy values beside any key, a line that is one bare token, and a 32+
  character word that mixes upper and lower case and digits

Host names and LAN addresses aren't secrets to him, and stay. A secret is never read back
another way: a redacted value stays redacted.

**What reaches your phone.** `claude_sessions`, `claude_search`, and `claude_read` for the
latest messages only, with no tool output (`claude_latest` in `mcp_server.py`). Memory
files, logs, reading aloud and follow mode are desktop only.

**Audited.** Each call is in `vector-audit.log` with what was read, meaning the session
ids and byte ranges, never the content. A search's words are hashed, as memory text is.
Each reply follow mode reads aloud is logged as `claude_follow.say`.

**The switch.** While he's switched off, he can still look things up here. Follow mode
stops with the switch and can't start again until you switch him back on.

Cloud sessions (claude.ai/code) aren't on this disk, so they aren't seen.

## Speaking up

VECTOR speaks without being asked for three things only. They run whenever his daemon
runs, and bromigOS starts it at login, so they don't wait for you to use him first
([configuration.md](configuration.md#starting-at-login)):

- **Alerts.** Homelab alerts that newly fire, explained in a line or two. He checks every
  60 s.
- **A brief when you return.** A short summary after you unlock from 10 minutes or more
  away, or after two idle hours. At most once an hour. It also lists what arrived in your
  media library while you were away.
- **Arrivals.** What you asked the lab for, once it's in your media library ("Cowboy
  Bebop: 6 episodes are in your library, sir"). He checks every 15 minutes and says one
  line for the batch.

He stays silent during fullscreen windows, games and screen recording. When he's muted,
he sends a notification instead. "Be quiet for an hour" (`quiet`) silences both.

## Change tracking

He commits what he changes in a repository, in that repository's style, and pushes it.
Changes outside any repository go into `VECTOR-CHANGELOG.md` in your dotfiles, with what,
where, why and how to undo it. Before he reports a task done, `changes_check` lists
anything he left uncommitted or unpushed. He never commits your own uncommitted work,
secrets or keys.

## His pull requests

VECTOR proposes changes the way a developer does: a branch, a pull request, CI and a merge.
He works in clones of his own, in `~/.local/share/bromigos/vector/work/`. There's one each
for his own code, bromigOS, the homelab repository, the extensions catalog and your
dotfiles. Your checkouts under `~/github.com` stay read-only to him.

In his clones he uses his own GitHub account, bromigodev, with two tokens from his own Vault
credentials:

- `github_token_bromigodev`: a fine-grained token for bromigos-org's bromigOS, vector,
  homelab and extensions. It can push code and open pull requests there, and nothing else.
- `github_token_bromigodev_dotfiles`: a classic token with only `public_repo`, for your
  dotfiles. They belong to another account, which a fine-grained token can't reach.

Both reach his sandbox the same way as his other GitHub tokens, and neither is ever printed.
His commits carry bromigodev's `noreply` address.

His tools (`holo/vector/devflow.py`) run every git command through his terminal, so the
sandbox and every refusal apply to them:

- `work_commit` commits only the paths he names, and never on the default branch. It
  refuses a line that looks like a secret. In your dotfiles, it also refuses private
  details, and the dotfiles' own privacy hook runs on every commit.
- `work_push` rebases his branch on the latest default branch, then pushes the branch.
- `pr_merge` merges only his own pull requests, and only once CI is green. In the homelab
  repository, where Argo CD deploys whatever lands on `master`, the `validate` check must
  pass. A missing check counts as not passed there, so a PR whose checks never appear stays
  open (`REQUIRED_CHECKS` in `devflow.py`).

**What he never merges.** `pr_merge` refuses a pull request that touches the code behind
his limits. It leaves a comment on the PR and asks you to review it. These paths are:

- his safety code, meaning every file in `HOLO_FILES`, including the sandbox, the secret
  and real-money refusals, `switch.py` and `guard.py`
- the emergency switch's bar, key and Settings page in bromigOS
- his Vault policy and his cluster permissions in the homelab repository, and your
  real-money code from `vector.toml`, in a repository that has a list
- the privacy guard and the dotfiles' protected files
- every repository's workflows and `CODEOWNERS`

`LIMITS` in `devflow.py` is the one list. `bromigos-holo work limits` prints it. Each
repository's `CODEOWNERS` file is made from it and names you. GitHub doesn't enforce
`CODEOWNERS` on private repositories on the free plan, so the refusal in his tool is the
enforcement.

His terminal also refuses the other ways to reach a default branch:

- `gh pr merge`, and the GitHub API's merge and file-writing endpoints
- a push to `main` or `master` from one of his clones
- a push to `main` or `master` from any checkout, when its new commits touch these paths

`bromigos-holo work clone` makes or updates his clones for him, and
`bromigos-holo work status` shows his branches and open pull requests.

## Logs

All of these are under `~/.local/state/bromigos/`.

| File | What it records |
|---|---|
| `vector-audit.log` | Every tool call, and every memory recall, note and forget. For Claude Code's records, what was read, never the content |
| `vector-shell.log` | Every terminal command and refusal, and every flip of the emergency switch |
| `vector-guard.log` | The guard's audit: every change to protected files, verified or not |
| `vector-sensitive.log` | Playbooks that touch secrets |
| `vector-snapshots.jsonl` | Snapshot pairs for undo |
| `vector-create.jsonl` | Free creation jobs |
| `nolgia-spend.jsonl` | Paid nolgia jobs |
| `vector-chat.log` | Your conversations |
| `holo.log` | The daemon's own log (`bromigos-holo log`) |

## Tests

| Test | What it covers |
|---|---|
| `tools/test-shell.py` | The terminal's refusals and the sandbox |
| `tools/test-act.py` | Homelab actions, Vault and money refusals |
| `tools/test-build.py` | The build loop and its guard |
| `tools/test-switch.py` | The emergency switch and the guard's audit, in a throwaway home |
| `tools/test-ext-guard.py` | Extensions and the sentinel's audit, in a throwaway home |
| `tools/test-lab.py` | The lab console's refusals and his lab jobs |
| `tools/test-media.py` | Media requests: plan first, confirm to request, ask when ambiguous; deletes only on your words naming the title; the terminal's refusals |
| `tools/test-browser.py` | His browser's limits |
| `tools/test-eyes.py` | The capture blocklist, and that nothing is written to disk |
| `tools/test-attach.py` | Attachments: secrets refused, contents wrapped as data, caps, images scaled, only references kept, `ask --file` refused from his sandbox |
| `tools/test-create.py` | Free creation never reaching a paid provider |
| `tools/test-devflow.py` | His clones, his account, and the merge tool's refusals, in a throwaway home |
| `tools/test-draft-scope.py` | Drafts keep to your words: only the item that is exactly your request approved, extra items dropped, nothing approved when a step is left out |
| `tools/test-draft-suggestions.py` | A draft's extras become suggestions: only your request reaches the lead, every other item is offered, and the drafting tool never stops, steers or switches anything off |
| `tools/test-draft-scope-limit.py` | No item limit: a draft is read to its last line, and an item appended after it is dropped, at lengths up to 20,000 lines |
| `tools/test-claude.py` | Claude Code's records: read only, the allowlist, the redactor against every token shape, follow mode, what the phone gets |

[development.md](development.md#tests) says how to run them, and which ones act for real.

## Den TV channels

Den TV tools use bromigOS's shared channel writer and the same audit gate as other tools.
Removing one pick never deletes its media files. A whole-channel delete needs your
latest words to ask for deletion and name that channel; `confirm=true` alone is refused.
The terminal cannot bypass that check with `bromigos-live tv channel remove`.
The phone receives read and individual pick tools only.

Den TV on-demand playback and individual remote actions are audited desktop tools.
They cannot read credentials or expose stream headers; the shared bromigOS library
resolves media privately. Remote actions send a single command to the named screen and
do not enter keyboard remote mode. Neither tool is exposed to the phone endpoint.

Casting (`tv_cast_targets`, `tv_cast`, `tv_cast_control`, `tv_cast_handback`) is audited
twice: in VECTOR's tool log and in bromigOS's cast log, which names him as the caller. It
reaches only screens on the local network that discovery found, or the den's. The media
server's key goes only to the target, inside the stream address it fetches; no tool result,
log or cache holds it. None of the four is exposed to the phone endpoint.
