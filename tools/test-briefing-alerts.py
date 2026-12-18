#!/usr/bin/env python3
"""Tests for the explained alerts (holo/vector/briefing.py): a burst of new alerts gets one
explanation, at most one every ALERT_CALL_GAP, and an alert explained once is not explained
again within EXPLAINED_FOR, however often it flaps. Until 2026-12-17 every new alert of every
minute was a call of the lab's model. Nothing here reaches the lab: Prometheus, the model, the
live layer and the state file are stand-ins. Run in the brain venv:
    ~/.local/share/bromigos/venv-brain/bin/python tools/test-briefing-alerts.py"""
import os
import sys
import tempfile

HOLO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HOLO)
from holo.vector import briefing  # noqa: E402

FAILS = []


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f": {detail}"))
    if not ok:
        FAILS.append(name)


def alert(name, where="lab"):
    return f"{name}|{where}", {"name": name, "where": where, "severity": "warning", "summary": f"{name} fired"}


def main():
    state = {}
    now = [1_000_000.0]
    firing = {}
    asked, said = [], []
    briefing.STATE = os.path.join(tempfile.mkdtemp(), "briefing.json")
    briefing._load = lambda: dict(state)
    briefing._save = lambda st: state.update(st)
    briefing.firing = lambda: dict(firing)
    briefing.busy_reason = lambda: None
    # The prompt's own words come from the user's profile (persona), which a clean machine has none of: not what is tested here.
    briefing.alert_style = lambda p=None: "the alert style"
    briefing._compose = lambda system, facts, max_tokens=180, caller="": asked.append((sorted(a["name"] for a in facts["new"]), caller)) or "said"
    b = briefing.Briefing.__new__(briefing.Briefing)
    b.speak, b.note = (lambda text, voice: said.append(text)), (lambda text: None)
    b._deliver_alert = lambda text: said.append(text)
    b.seen, b.pending, b.explained = None, {}, {}
    b.clock = lambda: now[0]

    def look(minutes=1):
        b._alerts_once()
        now[0] += 60 * minutes

    look()                                                   # what fires at start is no news
    firing.update(dict([alert("NodeDown"), alert("DiskFull")]))
    look()
    firing.update(dict([alert("PodCrash")]))
    look()
    check("a burst is one explanation", asked == [(["DiskFull", "NodeDown"], "vector-alerts")], asked)
    for _ in range(3):
        look()
    check("the next waits out the gap", len(asked) == 1, asked)
    look(1)
    check("then one for what came since", len(asked) == 2 and asked[1][0] == ["PodCrash"], asked)

    for _ in range(12):                                      # NodeDown flaps for an hour
        firing.pop("NodeDown|lab", None)
        look(3)
        firing.update(dict([alert("NodeDown")]))
        look(3)
    check("a flapping alert is not explained again", len(asked) == 2, asked)
    now[0] += briefing.EXPLAINED_FOR
    firing.pop("NodeDown|lab", None)
    look()
    firing.update(dict([alert("NodeDown")]))
    look()
    check("after EXPLAINED_FOR it is news again", len(asked) == 3 and asked[2][0] == ["NodeDown"], asked)

    firing.update(dict([alert("Blip")]))
    look(0)
    firing.pop("Blip|lab")
    now[0] += briefing.ALERT_CALL_GAP
    look()
    check("one resolved before its turn is not explained", len(asked) == 3, asked)
    check("every call names its caller", all(c == "vector-alerts" for _, c in asked), asked)

    if FAILS:
        print(f"\n{len(FAILS)} failed")
        sys.exit(1)
    print("\nall passed")


if __name__ == "__main__":
    main()
