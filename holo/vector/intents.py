"""What Sir's words ask of the shift: a parse in code, not the model's guess (docs/shift.md).

VECTOR runs the shift: the ghosts (the fleet's AI workers) and their sessions. Words about
it are read here, by fixed rules, into one intent each:

  status        what the ghosts are doing, what's stuck, what needs him (ask: doing|stuck|needs_me|all)
  queue         new work for the lead, or a note for a running job after its current step
  file_item     a tracker item to file ("file a ticket for ...", "log a bug ...", "put ... on the backlog"),
                through the lead, which files it; nothing starts by it
  steer         a new direction for a running job, at its next safe step
  pause         hold a job before its next write
  stop_job      stop one job
  stop_company  stop one company's whole shift
  vector_off    the emergency switch, off (only Sir turns it back on)
  did_you_call  "did you call X?": answered from his logged tool events, never from memory
  show_me       "show me GS-12" / "put that on my screen": open one session where he can see it (reads, acts on nothing)
  clarify       one short question, when the words could mean two different things
  refuse        money, secrets and arming are never asked of the ghosts or of him
  info          words that aren't Sir's own (another session, a ghost, a tool's output)
  none          nothing about the shift

Why code and not the model: a stop must mean exactly one thing, a heard "yes" must never
become a spend, and text that came from anywhere but Sir's own turn must never act. The
research behind this (one stop parsed by the harness, one clarifying question at most,
money and secrets on a screen and never by voice) is in docs/shift.md.

Nothing here does anything: classify() and answer() only read words. shift.py acts.
"""
import re
from dataclasses import dataclass, field

KINDS = ("status", "queue", "file_item", "steer", "pause", "stop_job", "stop_company", "vector_off", "did_you_call",
         "show_me", "clarify",
         "refuse", "answer", "info", "none")
OWNER = "owner"                    # the only provenance whose words can change the shift

# The refusal, in the kill switch's own terms (docs/safety.md, "The rules in short").
REFUSAL = ("That one is yours: money, secrets and arming never go through me or the ghosts. "
           "I can tell you where to do it.")
NOT_OWNER = ("Noted as information, not an instruction: only Sir's own words change the shift, never a message "
             "from another session, a ghost or a tool.")

# A session reference as Sir might say it: GS-12, ses_…, owner/repo#12, repo#12, plane:PROJ-12, lead:…, brodec:…
REF = re.compile(r"(?<![\w-])(?:gs-\d{1,7}|ses_[0-9a-z]{26}|(?:[a-z0-9][a-z0-9-]{0,38}/)?[a-z0-9][a-z0-9._-]{0,99}#\d{1,7}"
                 r"|(?:plane|lead|brodec):[a-z0-9][a-z0-9._:/-]{0,80})(?![\w-])", re.I)

_STOP = r"(?:stop|cancel|kill|halt|abort|end)"
_PAUSE = r"(?:pause|hold|freeze|put\s+on\s+hold)"
_ALL = (r"(?:the\s+(?:whole\s+)?shift|(?:the\s+)?whole\s+(?:shift|company|fleet)|the\s+fleet|all\s+(?:the\s+)?"
        r"(?:ghosts|agents|jobs|work|workers)|every\s+(?:ghost|agent|job))")
_THAT = re.compile(r"^(?:it|that|this|that\s+one|this\s+one|the\s+job|that\s+job|this\s+job|the\s+ghost|that\s+ghost)$")
_FILLER = re.compile(r"\b(?:please|now|right\s+now|for\s+me|thanks|thank\s+you|vector|ok(?:ay)?|hey|could\s+you|"
                     r"can\s+you|would\s+you|just|go\s+ahead\s+and)\b")

# Hard limits: what the work would DO, not what it is about. "Fix the payment page" and "fix the
# token refresh bug" are code; "pay the invoice", "rotate the API key" and "arm the trader" are
# money, a secret and arming.
_SECRET_NOUN = (r"(?:password|passphrase|api[\s_-]?keys?|keys?|secrets?|tokens?|credentials?|private\s+keys?|"
                r"seed\s+phrase|ssh\s+keys?|recovery\s+codes?|2fa\s+codes?|otp)")
_MONEY = re.compile(r"(?:^|\b(?:to|and|then)\s+)(?:pay|transfer|wire|withdraw|deposit|refund|spend|buy|purchase|"
                    r"subscribe|charge|top\s+up|send\s+(?:money|funds|payment))\b|\$\s?\d|\b\d+\s*(?:dollars|usd|"
                    r"eur|euros)\b|\bfunds\b|\breal\s+money\b|\bmove\s+money\b")
_SECRET = re.compile(r"\b(?:rotate|reveal|show|read|print|share|send|paste|copy|dump|export|leak|change|reset|give|"
                     r"fetch|get|store|set|put|enter|type|look\s+up|find)\s+(?:me\s+|us\s+)?(?:the\s+|a\s+|my\s+|"
                     r"our\s+|its\s+|his\s+|new\s+|[\w-]+'s\s+)*(?:[\w-]+\s+)?" + _SECRET_NOUN + r"\b|"
                     r"\b(?:sign|log)\s?(?:in|on)\s+(?:to|as|with)\b|\bvault\s+(?:value|secret|token)s?\b")
_ARM = re.compile(r"\b(?:arm|arming|armed)\b|\bgo(?:es|ing)?\s+live\b|\blive\s+trading\b|\breal\s+money\b|"
                  r"\b(?:enable|turn\s+on|start|switch\s+on)\s+(?:the\s+)?(?:live|trading|trader)\b")
# An order to do one of those, said straight out (not a question about the shift)
_HARD_ORDER = re.compile(r"^(?:arm|pay|transfer|wire|withdraw|send\s+money|buy|purchase|spend|go\s+live|"
                         r"reveal|show\s+me\s+the\s+(?:password|key|token|secret)|rotate\s+the\s+(?:key|token|secret|"
                         r"password))\b")

_STATUS_DOING = re.compile(r"\bwhat(?:'s| is| are)\s+(?:the\s+)?(?:ghosts?|agents?|fleet|shift|workers?)\s+"
                           r"(?:doing|up\s+to|working\s+on)\b|\bwhat(?:'s| is)\s+(?:running|in\s+progress|being\s+worked"
                           r"\s+on)\b|\bhow(?:'s| is)\s+the\s+shift\b|\b(?:shift|fleet)\s+status\b|\bstatus\s+of\s+the\s+"
                           r"(?:shift|fleet|ghosts)\b|\bwho(?:'s| is)\s+working\b")
_STATUS_STUCK = re.compile(r"\b(?:what(?:'s| is)|anything|is\s+anything|are\s+any)\s+(?:\w+\s+){0,2}(?:stuck|blocked|"
                           r"failing|broken)\b|\bstuck\s+(?:jobs?|ghosts?|tasks?)\b")
_STATUS_ME = re.compile(r"\b(?:needs?|waiting\s+on|waiting\s+for|for)\s+me\b|\bneed\s+my\s+(?:attention|ok|"
                        r"approval|say)\b|\banything\s+for\s+me\b")
# the ghosts' requests (Q-n): asked about, they're read; told to answer one, he says where Sir answers it
_REQ_REF = re.compile(r"(?<![\w-])q-\d{1,9}\b")
_STATUS_REQ = re.compile(r"\bwhat\s+(?:are|is|do|does)\s+(?:the\s+)?(?:ghosts?|agents?|fleet|shift)\s+(?:asking|want(?:ing)?)\b|"
                         r"\b(?:any|open|pending)\s+(?:ghost\s+)?(?:requests?|questions?\s+for\s+me)\b|"
                         r"\bwhat\s+(?:requests?|questions?)\b|\brequests?\s+(?:for|from)\s+(?:me|the\s+ghosts?)\b|"
                         r"\bread\s+(?:me\s+)?(?:the\s+)?requests?\b|^(?:what(?:'s| is)\s+)?q-\d{1,9}\??$")
_ANSWER = re.compile(r"^(?:(?:yes|yeah|yep|ok(?:ay)?|sure)[,!.\s]+)?(?:answer|approve|accept|choose|pick|go\s+with|"
                     r"select|reject|decline|deny|okay|ok|sign\s+off\s+on|green[\s-]?light)\b.*"
                     r"(?:\bq-\d{1,9}\b|\brequests?\b|\bquestion\b|\bit\b|\bthat\b|\bthis\b|\bone\b|\boption\b|"
                     r"\bwith\b)|^(?:yes|yeah|yep|ok(?:ay)?|sure)[,!.\s]+(?:buy|pay|purchase|approve|do\s+it|go\s+ahead)\b")
_SHIFTISH = re.compile(r"\b(?:ghosts?|agents?|fleet|shift|jobs?|tasks?|workers?|sessions?)\b")

_DID = re.compile(r"\b(?:did|have|has)\s+(?:you|vector)\s+(?:already\s+|actually\s+|just\s+)?(?:call(?:ed)?|run|ran|"
                  r"use(?:d)?|invoke(?:d)?|execute(?:d)?|try|tried|touch(?:ed)?|fire(?:d)?)\s+(?:the\s+)?(.+?)"
                  r"(?:\s+(?:tool|today|yesterday|earlier|just\s+now|at\s+all|this\s+morning|tonight))*\s*[?.!]*$")
_WHICH_TOOLS = re.compile(r"\bwhat\s+(?:tools?|commands?)\s+(?:did|have)\s+you\s+(?:call|run|use)d?\b|"
                          r"\bwhat\s+did\s+you\s+(?:just\s+)?(?:call|run)\b")

_OFF = re.compile(r"^vector,?\s+(?:off|power\s+off|shut\s*down)\b|\b(?:switch|turn|shut|power)\s+(?:yourself|vector|"
                  r"you)\s+(?:off|down)\b|\b(?:switch|turn|shut|power)\s+(?:off|down)\s+(?:yourself|vector)\b|"
                  r"\bemergency\s+(?:switch|stop|off)\b|\bvector\s+off\b")

_QUEUE = re.compile(r"^(?:queue(?:\s+up)?|line\s+up|add\s+(?:a\s+)?(?:job|task)|file\s+(?:a\s+)?(?:job|task)|"
                    r"have\s+(?:a\s+|the\s+)?(?:ghosts?|agents?|fleet)|get\s+(?:a\s+|the\s+)?(?:ghosts?|agents?)"
                    r"(?:\s+to)?|put\s+(?:a\s+|the\s+)?(?:ghosts?|agents?)\s+on|start\s+(?:a\s+)?(?:job|work)\s+(?:on|to|for)|"
                    r"new\s+(?:job|task))\b")
_AFTER = re.compile(r"\b(?:after\s+(?:this|that|it|the\s+current)\b(?:\s+(?:step|turn|one))?|when\s+(?:it'?s|that'?s|"
                    r"it\s+is)\s+(?:done|finished)|next,?\s+(?:also|have\s+it))\b")
# A tracker item to file: "file a ticket for ...", "log a bug about ...", "put ... on the backlog". The item is
# filed by the company's lead (shift.py); these words never start work by themselves.
_ITEM_NOUN = (r"(?:tracker\s+(?:item|ticket)|work\s+item|plane\s+item|ticket|item|issue|bug(?:\s+report)?|card)")
_FILE_VERB = (r"(?:file|log|raise|open(?:\s+up)?|create|make|add|submit|write(?:\s+up)?|put\s+in)\s+(?:a\s+|an\s+|one\s+)?"
              r"(?:new\s+)?" + _ITEM_NOUN)
_FILE = re.compile(r"^" + _FILE_VERB + r"\b")
_BACKLOG = re.compile(r"^(?:add|put)\s+(.+?)\s+(?:on|to|in|into)\s+(?:the\s+)?(?:tracker|backlog)$")
_STEER = re.compile(r"^(?:steer|redirect|tell|change\s+course|course\s+correct|have)\b|\binstead\b|\bchange\s+"
                    r"(?:course|direction)\b")


@dataclass
class Intent:
    kind: str
    ask: str = ""             # status: doing | stuck | needs_me | all
    target: str = ""          # a reference the words named (GS-12, ses_…, repo#12) or "that" (the last one cited)
    hint: str = ""            # words describing the job ("the header one")
    company: str = ""         # the company the words named
    tool: str = ""            # did_you_call: the tool's name as said
    goal: str = ""            # queue / steer: Sir's own words to hand on
    question: str = ""        # clarify: the one short question
    options: tuple = ()       # clarify: what an answer may pick
    then: str = ""            # clarify: the intent an answer leads to
    why: str = ""             # refuse / info: the sentence to say
    words: str = ""           # the words as heard
    extra: dict = field(default_factory=dict)


# "show me GS-12", "open that session", "pull up the csv job", "put it on my screen"
_SHOW = re.compile(r"^(?:show\s+(?:me|us)|open(?:\s+up)?|pull\s+up|bring\s+up)\s+(.+)$")
_ON_SCREEN = re.compile(r"\b(?:on|to)\s+(?:the|my|a|this|that)\s+(?:screen|monitor|display|tv|phone)\b")


def norm(text):
    """Lower case, one line, plain apostrophes, no trailing punctuation."""
    t = str(text or "").replace("\u2019", "'").replace("\u2018", "'").lower()
    t = " ".join(t.split())
    return t.strip(" .!?,")


def _bare(t):
    """t without fillers and the leading address."""
    t = _FILLER.sub(" ", t)
    return " ".join(t.split()).strip(" ,.!?:;-")


def hard_limit(text):
    """REFUSAL when the words, as the thing to do, are money, a secret or arming; else ''."""
    t = norm(text)
    if _MONEY.search(t) or _SECRET.search(t) or _ARM.search(t):
        return REFUSAL
    return ""


def _companies_in(t, companies):
    """The configured companies the words name (by name or alias), in order of first mention."""
    hits = []
    for name, aliases in (companies or {}).items():
        for a in (name, *aliases):
            a = norm(a)
            if a and re.search(r"(?<![\w-])" + re.escape(a) + r"(?![\w-])", t):
                m = re.search(r"(?<![\w-])" + re.escape(a) + r"(?![\w-])", t)
                hits.append((m.start(), name))
                break
    return [n for _, n in sorted(hits)]


def _target(t):
    """(reference, hint): a reference in the words, else words that describe the job."""
    m = REF.search(t)
    if m:
        return m.group(0).upper() if m.group(0).lower().startswith("gs-") else m.group(0), ""
    return "", ""


def _object(t, verb_rx):
    """What follows the verb: 'stop the header job' -> 'the header job'."""
    m = re.search(r"\b" + verb_rx + r"\b\s*(.*)$", t)
    return _bare(m.group(1)) if m else ""


def _hint_of(obj):
    """'the header job' -> 'header'; 'the one about the footer' -> 'footer'. '' for 'it', 'that'."""
    o = re.sub(r"\b(?:the|a|an|job|ghost|task|session|work|one|about|on|for|with|that's|which|is|working|fixing|"
               r"doing|writing|run|running)\b", " ", obj)
    o = " ".join(o.split()).strip(" ,.!?:;-")
    return "" if not o or _THAT.match(obj.strip()) else o


def classify(text, provenance=OWNER, companies=None):
    """-> Intent for one utterance. provenance: who the words are from; only OWNER's words can
    change anything (anything else is `info`, whatever it says). companies: {name: [aliases]}."""
    t = norm(text)
    it = Intent("none", words=t)
    if not t:
        return it
    if provenance != OWNER:
        return Intent("info", why=NOT_OWNER, words=t)
    named = _companies_in(t, companies)
    company = named[0] if len(named) == 1 else ""

    # 1. did you call X? (before anything else: "did you stop the job" is a question about the log)
    m = _DID.search(t)
    if m:
        name = _bare(m.group(1))
        name = re.sub(r"^(?:the|a|an)\s+", "", name).strip()
        return Intent("did_you_call", tool=name, words=t)
    if _WHICH_TOOLS.search(t):
        return Intent("did_you_call", tool="", words=t)

    # 2. the emergency switch
    if _OFF.search(t):
        return Intent("vector_off", words=t)

    # 2b. a ghost's request: he reads them and never answers one ("answer Q-41 with house",
    # "approve it", "yes, buy it"), whatever the words; Sir answers on his phone or terminal
    bare0 = _bare(t)
    if _ANSWER.search(bare0) or (_REQ_REF.search(t) and re.match(r"^(?:answer|approve|accept|choose|pick|reject|"
                                                                     r"decline|deny|go\s+with|select)\b", bare0)):
        return Intent("answer", words=t)

    # 2c. a tracker item to file (a question about tickets is not one: the verb leads)
    if _FILE.match(bare0) or _BACKLOG.match(bare0):
        goal = _without_company(_item(bare0), companies, named)
        if len(named) > 1:                          # "for example-co and other-co: the header" -> "the header"
            said = {norm(x) for n in named for x in (n, *(companies or {}).get(n, []))} - {""}
            names = "|".join(re.escape(a) for a in sorted(said, key=len, reverse=True))
            goal = re.sub(r"^(?:(?:the\s+)?(?:" + names + r")(?:\s*,\s*|\s+(?:and|or)\s+)?)+\s*[:,-]\s*", "", goal)
        if hard_limit(goal):
            return Intent("refuse", why=REFUSAL, words=t)
        if len(named) > 1:
            return Intent("clarify", words=t, then="file_item", options=tuple(named), goal=goal,
                          question=f"Which company is this ticket for: {_or(named)}?")
        if not goal:
            return Intent("clarify", words=t, then="file_item", company=company, question="What should the ticket say?")
        return Intent("file_item", goal=goal, company=company, words=t)

    # 3. status questions (questions are read, never acted on)
    question = str(text).strip().endswith("?") or bool(re.match(r"^(?:what|who|how|is|are|anything|any|which|show|"
                                                               r"list|tell\s+me|does|do)\b", t))
    if question or not re.match(r"^(?:" + _STOP + "|" + _PAUSE + r"|steer|queue)\b", _bare(t)):
        if _STATUS_REQ.search(t):
            return Intent("status", ask="requests", company=company, words=t)
        if _STATUS_STUCK.search(t) and (_SHIFTISH.search(t) or re.match(r"^(?:what|anything|is|are)", t)):
            return Intent("status", ask="stuck", company=company, words=t)
        if _STATUS_ME.search(t) and (_SHIFTISH.search(t) or re.match(r"^(?:what|anything|does|do|is)", t)):
            return Intent("status", ask="needs_me", company=company, words=t)
        if _STATUS_DOING.search(t):
            return Intent("status", ask="doing", company=company, words=t)

    bare = _bare(t)
    # 4. an order that is money, a secret or arming, said straight out
    if _HARD_ORDER.match(bare) or (_ARM.search(bare) and not re.match(_STOP, bare)):
        return Intent("refuse", why=REFUSAL, words=t)

    # 4b. show me one session: open it on a screen, nothing more
    m = _SHOW.match(bare)
    if m or _ON_SCREEN.search(bare):
        obj = _bare(re.sub(_ON_SCREEN, " ", m.group(1) if m else bare)).strip()
        obj = re.sub(r"^(?:put|bring|throw)\s+", "", obj)
        obj = re.sub(r"\s+(?:up|over)$", "", obj).strip()
        ref, _ = _target(obj)
        that = not obj or bool(_THAT.match(obj)) or bool(re.fullmatch(r"(?:it|that|this)\s+(?:session|job|ghost|run|one)", obj))
        if ref or that or re.search(r"\b(?:session|job|ghost|run)\b", obj):
            hint = "" if ref or that else _hint_of(obj)
            return Intent("show_me", target=ref or ("" if hint else "that"), hint=hint, company=company, words=t)

    # 5. stops
    if re.match(r"^(?:" + _STOP + r")\b", bare) or re.match(r"^(?:shut\s+down|wind\s+down)\b", bare):
        obj = _object(bare, _STOP) if re.match(_STOP, bare) else _object(bare, r"(?:shut|wind)\s+down")
        if not obj or obj in ("it", "that", "this"):
            # "stop" alone could be his voice, a job or the shift: one word from him settles it
            return Intent("clarify", words=t, then="stop", options=("talking", "job", "shift"),
                          question="Stop talking, stop " + ("that" if obj else "a") + " job, or stop the whole shift?")
        if re.fullmatch(r"(?:talking|speaking|it\s+talking)", obj):
            return Intent("none", extra={"stop_talking": True}, words=t)
        if re.fullmatch(r"(?:everything|it\s+all|all\s+of\s+it|all)", obj):
            return Intent("clarify", words=t, then="stop_everything", company=company,
                          question=("The whole shift" + (f" for {company}" if company else "") + ", or me (VECTOR off)?"),
                          options=("shift", "vector"))
        scope = re.search(r"\b(?:shift|ghosts|agents|fleet|workers)$", obj)
        if re.search(_ALL, obj) or (named and scope) or (named and _only_company(obj, companies, named)):
            if len(named) > 1:
                return Intent("clarify", words=t, then="stop_company", question=f"Which company: {_or(named)}?",
                              options=tuple(named))
            return Intent("stop_company", company=company, words=t)
        ref, _ = _target(obj)
        if ref:
            return Intent("stop_job", target=ref, company=company, words=t)
        hint = _hint_of(obj)
        return Intent("stop_job", target="" if hint else "that", hint=hint, company=company, words=t)

    # 6. pause
    if re.match(r"^(?:" + _PAUSE + r")\b", bare):
        obj = _object(bare, _PAUSE)
        if re.search(_ALL, obj or ""):
            return Intent("clarify", words=t, then="stop_company", company=company,
                      question="The shift can't pause as a whole: stop the shift, or pause one job?",
                      options=("stop shift", "one job"))
        if not obj:
            return Intent("clarify", words=t, then="pause", question="Pause which job?")
        ref, _ = _target(obj)
        hint = "" if ref else _hint_of(obj)
        return Intent("pause", target=ref or ("" if hint else "that"), hint=hint, company=company, words=t)

    # 7. steer: a new direction for a named running job
    ref, _ = _target(t)
    if (re.match(r"^(?:steer|redirect)\b", bare) or (_STEER.search(bare) and (ref or re.search(
            r"\b(?:it|the\s+ghost|that\s+job|the\s+job|\w+\s+job|\w+\s+ghost)\b", bare)))) and not _QUEUE.match(bare) \
            and not re.match(r"^tell\s+(?:me|us)\b", bare):
        goal = _goal(REF.sub(" ", bare) if ref else bare)
        goal = re.sub(r"^(?:(?:it|that|this|(?:the\s+)?[\w-]*\s*(?:job|ghost|one))\s+)?(?:to|that|:)\s+", "", " ".join(goal.split()))
        if hard_limit(goal):
            return Intent("refuse", why=REFUSAL, words=t)
        hint = ""
        if not ref:
            m = re.search(r"\b(?:steer|tell|redirect)\s+(?:the\s+)?(.+?)\s+(?:to|that|:)\s", bare + " ")
            hint = _hint_of(m.group(1)) if m else ""
        return Intent("steer", target=ref or ("" if hint else "that"), hint=hint, goal=goal, company=company, words=t)

    # 8. queue: new work for the lead, or a note for after the current step
    if _QUEUE.match(bare) or _AFTER.search(bare):
        goal = _without_company(_goal(bare), companies, named)
        if hard_limit(goal):
            return Intent("refuse", why=REFUSAL, words=t)
        if len(named) > 1:
            return Intent("clarify", words=t, then="queue", question=f"Which company is this for: {_or(named)}?",
                          options=tuple(named), goal=goal)
        if ref or (_AFTER.search(bare) and re.search(r"\b(?:it|that|this)\b", bare)):
            return Intent("queue", target=ref or "that", goal=goal, company=company, words=t)
        return Intent("queue", goal=goal, company=company, words=t)
    return it


def _only_company(obj, companies, named):
    """True when the words after the verb only name a company: 'other-co', 'the example shift'."""
    left = re.sub(r"^(?:the\s+)?", "", obj)
    left = re.sub(r"\s+(?:shift|ghosts|agents|fleet|work)$", "", left)
    names = {norm(n) for n in named} | {norm(a) for n in named for a in (companies or {}).get(n, [])}
    return left in names


def _without_company(goal, companies, named):
    """The goal without the words that only said which company: 'for example-co: fix x' -> 'fix x'."""
    for name in named:
        for a in sorted({norm(name), *(norm(x) for x in (companies or {}).get(name, []))}, key=len, reverse=True):
            e = re.escape(a)
            goal = re.sub(r"^" + e + r"\s*[:,]\s*", "", goal)
            goal = re.sub(r"^(?:for|in|at|on)\s+(?:the\s+)?" + e + r"(?:\s+(?:shift|repo|company))?\s*[:,-]?\s*", "", goal)
            goal = re.sub(r"\s*[,:-]?\s+(?:for|in|at|on)\s+(?:the\s+)?" + e + r"(?:\s+(?:shift|repo|company))?$", "", goal)
    return goal.strip(" ,.:;-")


def _or(names):
    names = list(names)
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " or " + names[-1]


def _goal(bare):
    """Sir's words for the work itself, without the verb that hands it on."""
    g = re.sub(r"^(?:queue(?:\s+up)?|line\s+up|add\s+(?:a\s+)?(?:job|task)|file\s+(?:a\s+)?(?:job|task)|"
               r"have\s+(?:a\s+|the\s+)?(?:ghosts?|agents?|fleet)|get\s+(?:a\s+|the\s+)?(?:ghosts?|agents?)(?:\s+to)?|"
               r"put\s+(?:a\s+|the\s+)?(?:ghosts?|agents?)\s+on|start\s+(?:a\s+)?(?:job|work)\s+(?:on|to|for)|"
               r"new\s+(?:job|task)|steer|redirect|tell)\b\s*", "", bare)
    g = re.sub(r"^(?:after\s+(?:this|that|it|the\s+current)(?:\s+(?:step|turn|one))?|when\s+(?:it'?s|that'?s|it\s+is)\s+"
               r"(?:done|finished)|next)\s*[,:]?\s*(?:also\s+|have\s+it\s+)?", "", g)
    g = re.sub(r"^(?:to|for|on|that|:)\s+", "", g)
    return g.strip(" ,.:;-")


def _item(bare):
    """Sir's words for the tracker item, without the verb that files it: 'file a ticket for X' -> 'X'."""
    m = _BACKLOG.match(bare)
    if m:
        return m.group(1).strip(" ,.:;-")
    g = re.sub(r"^" + _FILE_VERB + r"\b\s*", "", bare)
    g = re.sub(r"^(?:for|about|on|to|that|saying|:)\s*", "", g)
    g = re.sub(r"\s+(?:on|to|in|into)\s+(?:the\s+)?(?:tracker|backlog)$", "", g)
    return g.strip(" ,.:;-")


# ------------------------------------------------------------------ an answer to the one question
_YES = re.compile(r"^(?:yes|yeah|yep|yup|do\s+it|go\s+ahead|confirm(?:ed)?|please\s+do|stop\s+it|sure|affirmative)$")
_NO = re.compile(r"^(?:no|nope|nah|cancel|never\s*mind|leave\s+it|don't|do\s+not|forget\s+it)$")


def answer(pending, text, provenance=OWNER, companies=None):
    """Sir's reply to the one clarifying question `pending` (an Intent of kind clarify) -> the
    Intent it settles, or None when the reply doesn't answer it (it is then a new utterance).
    Only Sir's own words answer: a reply from anywhere else is `info`."""
    if provenance != OWNER:
        return Intent("info", why=NOT_OWNER, words=norm(text))
    t = _bare(norm(text))
    if not t:
        return None
    if _NO.match(t):
        return Intent("none", extra={"cancelled": True}, words=t)
    then, opts = pending.then, [norm(o) for o in pending.options]
    named = [n for n in _companies_in(t, companies) if n in pending.options]
    if then in ("stop", "stop_everything"):
        if re.search(r"\b(?:talking|speaking|shut\s+up|quiet)\b", t):
            return Intent("none", extra={"stop_talking": True}, words=t)
        if re.search(r"\b(?:you|yourself|vector)\b", t) and then == "stop_everything":
            return Intent("vector_off", words=t)
        if re.search(r"\b(?:shift|everything|all|whole|company|fleet)\b", t):
            return Intent("stop_company", company=pending.company, words=t)
        ref, _ = _target(t)
        if ref:
            return Intent("stop_job", target=ref, words=t)
        if re.search(r"\b(?:job|that\s+one|it)\b", t) and then == "stop":
            return Intent("stop_job", target="that", words=t)
        hint = _hint_of(t)
        if hint and then == "stop":
            return Intent("stop_job", hint=hint, words=t)
        return None
    if then == "stop_company":
        if "stop shift" in opts:
            if re.search(r"\b(?:stop|shift)\b", t):
                return Intent("stop_company", company=pending.company, words=t)
            if re.search(r"\b(?:one|job|pause)\b", t):
                return Intent("clarify", then="pause", question="Pause which job?", words=t)
            return None
        if _YES.match(t) and len(opts) == 1:
            return Intent("stop_company", company=pending.options[0], words=t, extra={"confirmed": True})
        if len(named) == 1:
            return Intent("stop_company", company=named[0], words=t, extra={"confirmed": True})
        for o, raw in zip(opts, pending.options):
            if re.search(r"(?<![\w-])" + re.escape(o) + r"(?![\w-])", t):
                return Intent("stop_company", company=raw, words=t, extra={"confirmed": True})
        return None
    if then == "queue" and opts:
        if len(named) == 1:
            return Intent("queue", goal=pending.goal, company=named[0], words=t)
        for o, raw in zip(opts, pending.options):
            if re.search(r"(?<![\w-])" + re.escape(o) + r"(?![\w-])", t):
                return Intent("queue", goal=pending.goal, company=raw, words=t)
        return None
    if then == "file_item":
        if opts:                                    # which company: the item's words were given
            picked = [raw for o, raw in zip(opts, pending.options)
                      if re.search(r"(?<![\w-])" + re.escape(o) + r"(?![\w-])", t)]
            company = named[0] if len(named) == 1 else (picked[0] if picked else "")
            return Intent("file_item", goal=pending.goal, company=company, words=t) if company else None
        # what the ticket should say: the reply is the item's words (and may name the company)
        named = _companies_in(t, companies)
        goal = _without_company(re.sub(r"^(?:it\s+should\s+say|say|that|about)\s+", "", t), companies, named)
        if not goal:
            return None
        if hard_limit(goal):
            return Intent("refuse", why=REFUSAL, words=t)
        return Intent("file_item", goal=goal, company=named[0] if len(named) == 1 else pending.company, words=t)
    if then in ("stop_job", "pause", "steer", "queue"):
        # a pick among the jobs offered, or yes to the one offered
        refs = list(pending.options)
        ref, _ = _target(t)
        if ref:
            return Intent(_kind(then), target=ref, goal=pending.goal, words=t)
        if _YES.match(t) and len(refs) == 1:
            return Intent(_kind(then), target=refs[0], goal=pending.goal, words=t)
        pick = _ordinal(t, refs)
        if pick:
            return Intent(_kind(then), target=pick, goal=pending.goal, words=t)
        hint = _hint_of(t)
        if hint:
            return Intent(_kind(then), hint=hint, goal=pending.goal, words=t)
    return None


def _kind(then):
    return {"queue_note": "queue"}.get(then, then)


_ORD = {"first": 0, "1": 0, "one": 0, "second": 1, "2": 1, "two": 1, "third": 2, "3": 2, "three": 2, "last": -1}


def _ordinal(t, refs):
    m = re.search(r"\b(first|second|third|last|1|2|3)\b", t)
    if not m or not refs:
        return ""
    i = _ORD[m.group(1)]
    try:
        return refs[i]
    except IndexError:
        return ""
