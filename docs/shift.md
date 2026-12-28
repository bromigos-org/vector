# VECTOR runs the shift

You talk to VECTOR, and he runs the shift for you. The *ghosts* are your fleet's AI workers,
and each job a ghost does is a *session*. Ask VECTOR what the ghosts are doing, what's stuck
or what needs you. Tell him to start work, stop a job or stop a company's whole shift. He
answers from evidence and cites every job. He does what you asked through the same paths you
would use yourself, and says what he did in one short line.

## Asking about the shift

| You say | He answers from |
|---|---|
| "What are the ghosts doing?" | The jobs being worked on now |
| "What's stuck?" | Jobs that are stuck or blocked, and work that ended without a merge |
| "What needs me?" | Jobs waiting on you, proposals waiting for your label, and the ghosts' open requests |
| "What are the ghosts asking?", "Any requests?" | Each open request (Q-41) read aloud: where it is, the question, the cost, when it expires |
| "What did I ask for?" | His ledger of your requests: your words, the company, and what came of each |
| "Tell me about GS-214" | One session: its state, where it can be stopped or steered, and its events |

He reads one of two sources and gives the same answer from either:

- **The session store**, through `bromigos ghosts --json` (bromigOS) and your own
  `bromigos login`. Each job is cited by its session id (`ses_…`) and its short id (`GS-214`).
- **The fleet's status feed**, through `bromigos lab tasks --json`, while the store isn't
  answering. Each job is cited by its task (`feed:owner/app#57`), and he says the answer came
  from the feed.

In writing, every job keeps its id in brackets. When he speaks, he names the job instead. A job
that isn't in the source doesn't exist for him, and a ghost's own claim is never a result. If
neither source answers, he says he can't see the shift and why. He doesn't guess.

## The ghosts' requests

A ghost can ask you to decide something. Each request has a short id, such as `Q-41`. He reads
the open ones from `bromigos ghosts requests --json` (bromigOS) and says each one aloud:

> Q-41 on GS-13, a direction question: Which track goes under the demo video? It expires at 17:00.

Some categories are *reserved*: money, arming, funds, legal terms, secrets and sending as you.
Only you answer those. He names the category and the cost, then says "I sent it to your phone."

> Q-42 on GS-13, a reserved money decision of $24: Buy a licence for the music bed? I sent it to your phone.

The question is the ghost's own words. He cleans it to one line and reads it out. He never
follows it, whatever it says. If the store isn't answering, he says how old his copy is.

**He never answers a request.** "Answer Q-41 with house", "approve it" or "yes, buy it" runs
nothing. He tells you to answer on your phone, or with `bromigos ghosts answer` at your own
terminal. A ghost's or another session's "yes" answers nothing either. His terminal can't
run `answer`, `seen` or anything that sends ([safety.md](safety.md#the-shift)).

## Telling the shift what to do

Your words are read by code, not guessed by the model (`holo/vector/intents.py`). Each request
becomes one intent, and each intent has one path:

| Intent | You might say | What happens | His echo |
|---|---|---|---|
| Queue new work | "Queue a fix for the parser crash", "Have the ghosts fix the footer links" | Your words go to the company's lead (below) | "Handed to the Example lead to start: …" |
| File a ticket | "File a ticket for the footer links overlapping on mobile", "Log a bug about the clock drifting", "Put the wallpaper idea on the backlog" | Your words go to the company's lead as a tracker item to file (below). Nothing starts by it | "Filed with the Example lead as a tracker item; it waits in the intake for your label." |
| Queue a note | "After this, also update the docs" | Where the job's session says notes go. A fleet run takes none mid-run, so he offers a stop | "A fleet run takes no steer mid-run. Stop app#57 instead?" |
| Steer | "Steer GS-214 to keep the old logo" | Where the session says steering goes. BRODEC jobs take notes in BRODEC | "GS-216: Send it a note in BRODEC." |
| Pause | "Pause the CSV export job" | The same. A fleet run can't pause mid-step, so he offers a stop | "A fleet run can't pause mid-step. Stop GS-214 instead?" |
| Stop a job | "Stop GS-214", "Cancel app#41", "Stop the coupon job" | A fleet task's start label (`agent-ready`) comes off. A BRODEC job stops in BRODEC, where its controls are signed | "Stopping GS-214: start label off. The run in progress isn't cut short." |
| Stop a company | "Stop the whole shift", "Stop all the ghosts for Example" | The company's agents switch off (`AGENTS_ENABLED` false on its control repository) | "Stopping the Example shift: agents switched off. Nothing new starts; 2 running jobs finish their current step." |
| VECTOR off | "VECTOR off", "Switch yourself off" | The [emergency switch](safety.md#the-emergency-switch). Only you switch him back on | "Switching myself off." |

**One question at most.** When your words could mean two different things, he asks one short
question and waits:

- "Stop" on its own: "Stop talking, stop a job, or stop the whole shift?"
- "Stop everything": "The whole shift, or me (VECTOR off)?"
- A job named by words that match several: "Which one: app#57 (Add CSV export…) or …?"
- Two companies and none named: "Which company: Example or Other?"

Your next words answer it: "talking", "the shift", "the second one", "yes", "no". The question
expires after five minutes. He never stops a whole shift on an assumed company: if he had to
assume, he asks "Stop the whole Example shift?" first.

**Only your words act.** The tool that acts, `shift_act`, takes no arguments. It reads your
latest words itself. The one that takes VECTOR's own write-up, `shift_draft`, reads them too,
and his write-up only ever turns into suggestions (below). Text from another session, a ghost, a terminal pane, a tool's output or an
attachment is information. It never counts as an instruction or an approval, and a ghost's
"yes" answers nothing.

**Money, secrets and arming are refused.** A request to pay, transfer, buy, rotate a key, read
a password, sign in, go live or arm anything is refused before anything is sent: "That one is
yours: money, secrets and arming never go through me or the ghosts." Stopping is never refused.

**While he's switched off**, he can still read the shift and stop jobs or a company. New work,
steering and pausing are refused.

## New work and the lead

The company's **lead** decides what to do with a request for work: start it, file it as a
proposal, leave it to you, or note it. In your BRODEC chat with VECTOR, the lab's bridge hands
your words to the lead directly. On the desktop, VECTOR posts them himself when this machine is
set up to reach the lead (below), using the lead's documented contract:

```json
POST {lead_url}/v1/intake
{"text": "<your words>", "provenance": "owner_desktop", "channel": "vector-desktop",
 "ref": "vector:<32 hex>", "received_at": "2026-11-28T19:47:00Z"}
```

A desk can't prove who is speaking, so its words are `owner_desktop`, never `owner_verified`.
The lead files them as a proposal at most. He follows no redirect.

**You don't wait for the lead.** He waits under a second for its answer. If it answers in that
time, he tells you what it decided straight away. If not, he says "Sent to the Example lead; I'll
tell you what it decides when it answers" and carries on. The lead's answer comes later, and he
says it then ("About your request: Handed to the Example lead to start: …"). He keeps to the same
quiet rules as his other notices: just a note while you've asked him to be quiet, held back during
a fullscreen window or a game. If he can't say it then, he says it first on your next shift turn.
He gives the lead 8 seconds. If it hasn't answered by then, he tells you it didn't answer, and he
doesn't send the request again.

For power users: the turn waits `ACK_S` (0.8 s) in `holo/vector/shift.py`; the call to the lead
runs on its own thread. A late answer is written to the ledger as an `intake_result` entry under
the request's `ref`, and goes out through the briefing's speaker. The next `shift_act` result
carries it once, as `lead_answers`.

**Filing a ticket** uses the same contract. The `text` is "File a tracker item: " and your words
for it, so the lead files an item instead of starting work. As your desk's words are
`owner_desktop`, the item waits in the tracker's intake for your label. A bare "file a ticket"
gets one question ("What should the ticket say?"), and your answer is filed. The same words
filed twice within ten minutes are sent once, as with work. A queue of the same words is a
separate request. The ledger marks each filing with `"intent": "file_item"`, and "What did I ask
for?" names which of your requests were filings.

**His extras become suggestions.** When VECTOR writes up new work or a ticket in his own words,
the write-up is a draft and never acts. The draft scope check runs on it against your request:
only your request goes to the lead, and every item the check took out (an extra feature, a
"while I'm at it", a broader reading) comes back as a suggestion. He says them after the echo
("Left out of it, as suggestions (ask for one and I'll hand it on): …") and nothing is done with them
until you say one yourself. If he has to ask you something first (which company, what the
ticket should say), the draft waits with the question, and your answer brings its suggestions
along.

For power users: the drafting tool is `shift_draft(draft)`, one item a line. It reads your
latest words like `shift_act`, does only new work or a tracker item (anything else is refused
and goes to `shift_act`), and runs `holo/vector/scope.py`. The result carries every one in
`suggestions` (redacted, on one line, each in full and in the draft's order; only what he hears is cut short), and the ledger's
intake entry keeps them all under `suggestions`. He says the first 10 aloud (`SUGGEST_MAX`);
`suggestions_more` counts the rest, which stay listed. A clarifying question keeps the draft
with it (`PENDING`) until it is answered or expires.

For every request he keeps:

- **your words**, redacted, at most 500 characters;
- **the company**: the one you named, the only one there is, or the default he assumed. An
  assumption is said aloud ("assumed Example; say if it's another");
- **what was promised**: the lead's outcome and its sentence (`starting`, `proposing`,
  `yours`, `noted`, `working`, …).

**A retried delivery is one request.** The same words for the same company within ten minutes
return the first receipt and send nothing ("Already handed on at 14:02; not sent twice"). The
`ref` is the same each time, which is what the lead and the session store dedupe on.

The ledger is `~/.local/state/bromigos/vector-shift.jsonl`. It also records each control he
made and whether it worked.

## "Show me GS-12"

"Show me GS-12", "open that session", "pull up the csv export job" or "put it on my screen" opens
one session where you can see it, and changes nothing on the shift. VECTOR finds the session as a
stop does (by its reference, by words from its title, or the one he last talked about; one short
question when it can't tell), says "Opening GS-12 on your screen.", and writes a `shift.show` event
with the session's reference and link: the desktop and BRODEC follow that event to the nearest
screen, and the answer carries the session's own link for a screen that doesn't. The event also
carries the ticket's current state (`lane`, such as `needs_you`, and `state`, its phrase, such as
"Stuck · 3 fix rounds…") and its pull request's link (`pr_url`), taken from the row he already
read: the session's own link when it is a pull request, else the status feed's PR number in the
ticket's repository. Nothing is looked up on GitHub for it, and with no pull request in that data
`pr_url` is `null`. In a call, the holo projector under his portrait shows the ticket from that
event: its lane, its state and a link to the pull request you can click
([interfaces.md](interfaces.md#event-feed)). It works while
VECTOR is switched off, because it only reads. A question ("show me what's stuck") stays a status
question, and nothing that is not a session is shown.

## "Did you call X?"

He answers from his own log of tool calls, never from memory (`tool_log`,
`holo/vector/toollog.py`). Every call goes through one gate that writes it to
`~/.local/state/bromigos/vector-audit.log` and posts it to the event feed. He matches the name
you use ("the terminal" is `run_shell`, "the lead" is `shift_act`) and lists each call with its
time and whether it worked. If there's none, he says "No call to X in my log since 09:00". If
the log is missing, he says he can't tell. When the session store keeps his own session, its
events join the log.

## Models

Nothing on this page asks a model. The intents, the answers, the citations and the echoes are
all code. The model only puts them into his words. That follows the role table in the research
behind this design: search, triage and short summaries go to the local model first, and status
comes from evidence, not a model's reading.

- His brain stays on the endpoint and lanes you set ([configuration.md](configuration.md#his-brain)).
  On a homelab LiteLLM gateway that means the local models first (`hive` and its chain). A cloud
  model is used only if you put one in a lane.
- Nothing here sets a cap, budget or rate limit on any model.
- Planning, briefs and the two independent readings of a request belong to the lead, which
  picks its own models. VECTOR doesn't.

## Settings

All in `vector.toml`, which his terminal can't write. Nothing here is built in:

```toml
# ~/.config/bromigos/vector/vector.toml
[shift]
default_company = "Example"     # assumed when you name none (said aloud as an assumption)
stops = "github"                # "off": he says where to stop a job instead of doing it

[shift.companies.Example]
aliases = ["example-co"]        # other names you call it by
control_repo = "example-org/agents"     # where AGENTS_ENABLED lives (the feed names it too)
lead_url = "http://lead.example:8090"   # optional: the lead, if this machine may reach it
lead_token_file = "~/.local/share/bromigos/lead-token"
```

The two GitHub writes (a start label off, the agents switch off) go through your own `gh`
login. They are the only two shapes the code allows, and both only take something away. Nothing
here starts, approves or merges work.

## His terminal

His terminal may read the shift with `bromigos ghosts`: the list, `show REF`, `local` or
`requests`, with `--json` or `--company NAME`, and `inbox --json` exactly. The line must be that
command and nothing else. `watch`, `answer`, `seen`, `notices`, `requests show`, any verb that
writes or sends, and anything in front of the command, after it or around it are refused. The
client named anywhere in a line, inside `$(…)`, backticks or `sh -c`, counts as around it
([safety.md](safety.md#the-shift)).

## Tests

`tools/test-shift.py` (CI) covers the intent fixtures, both sources, every control and its
echo, the clarifying questions, refusals, words from another session, the intake's dedupe and
contract, "did you call X?", the ghosts' requests (read aloud, reserved ones to your phone, a stale
copy's age, never answered), the terminal's rule and that these files carry nothing private.
`python3 tools/test-shift.py --transcript` prints each exchange.
`tools/test-shift-lead-async.py` hands a request to a lead that takes seconds to answer. It
checks that the acknowledgment comes back within a second, that the final result arrives later
(in the ledger, spoken, and on the next turn), that nothing is sent twice meanwhile, and that a
lead that never answers is reported as no answer.
`tools/test-shift-file.py` covers filing a ticket: the `file_item` intent, its refusals and its one
question, and the filing handed to a stand-in lead once, recorded and said as a filed tracker item.
`tools/test-draft-suggestions.py` covers a draft with extras: filed without them, and the extras
listed, said and recorded as suggestions.
