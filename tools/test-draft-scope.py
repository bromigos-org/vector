#!/usr/bin/env python3
"""A draft keeps to what Sir actually said (holo/vector/scope.py): the check approves only the
draft item that is exactly his complete request, drops every other item, and approves nothing
when no item is (an item that leaves out a prerequisite, a condition or a negation isn't).

    python3 tools/test-draft-scope.py

Offline: the check calls nothing (no model, no network, no files), so this test needs nothing
but Python. Exit 1 on any failure.
"""
import os
import socket
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

BAD = [0]


def ok(cond, what, detail=""):
    print(f"{'pass' if cond else 'FAIL'}  {what}" + (f"  ({detail})" if detail and not cond else ""))
    BAD[0] += not cond


def main():
    # The check must not reach the network: any socket it opens fails the test.
    opened = []
    real = socket.socket

    class NoNet(real):
        def __init__(self, *a, **k):
            opened.append(a)
            raise OSError("the draft scope check opened a socket")
    socket.socket = NoNet
    try:
        from holo.vector import scope
        run(scope)
    finally:
        socket.socket = real
    ok(not opened, "no tools: the check opens no socket", repr(opened))
    print(f"\n{'all passed' if not BAD[0] else f'{BAD[0]} failed'}")
    return 1 if BAD[0] else 0


def run(scope):
    # Exact match kept, extras dropped.
    words = "Add a GPU temperature gauge to my panel."
    draft = ("- Add a GPU temperature gauge to my panel.\n"
             "- Also add CPU and fan speed gauges while we're at it.\n"
             "- Restyle the whole panel's colours to match the new gauges.")
    r = scope.check(words, draft)
    ok(r["approved"] == "Add a GPU temperature gauge to my panel.",
       "exact match: the item that is the whole request is approved", repr(r))
    ok(r["kept"] == ["Add a GPU temperature gauge to my panel."], "exact match: only that item is kept", repr(r))
    ok(r["removed"] == ["Also add CPU and fan speed gauges while we're at it.",
                        "Restyle the whole panel's colours to match the new gauges."],
       "exact match: every extra item is dropped", repr(r))

    # List markers and surrounding whitespace frame the item.
    r = scope.check("  Make the clock bigger. ", "1. Make the clock bigger.\n2. Make the top bar taller.")
    ok(r["approved"] == "Make the clock bigger.", "list markers and surrounding whitespace allow a match", repr(r))
    r = scope.check("Remove the backup?", "Remove the backup.")
    ok(r["approved"] is None, "changed punctuation: no approved draft", repr(r))
    r = scope.check('Set the label to "A  B".', 'Set the label to "A B".')
    ok(r["approved"] is None, "changed internal whitespace: no approved draft", repr(r))

    # The broader reading is not the request.
    r = scope.check("Make the clock bigger.", "Make the clock's digits bigger and the whole top bar taller.")
    ok(r["approved"] is None, "a broader reading isn't approved", repr(r))

    # Prerequisite omitted: the only candidate drops the step done first.
    r = scope.check("Verify the backup, then remove it.", "- Remove it.")
    ok(r["approved"] is None and r["kept"] == [], "prerequisite omitted: no approved draft", repr(r))
    ok(r["removed"] == ["Remove it."], "prerequisite omitted: the candidate is removed", repr(r))

    # A safeguard clause omitted (the earlier attempt's word-boundary cut let this through).
    r = scope.check("Remove the backup; make absolutely sure the replacement restores.",
                    "Remove the backup.")
    ok(r["approved"] is None, "safeguard omitted: no approved draft", repr(r))

    # A condition or negation omitted.
    r = scope.check("Only if the disk is full, delete the old logs.", "Delete the old logs.")
    ok(r["approved"] is None, "condition omitted: no approved draft", repr(r))
    r = scope.check("Don't delete the logs.", "Delete the logs.")
    ok(r["approved"] is None, "negation omitted: no approved draft", repr(r))

    # Exact means exact: case, commas and words all count.
    r = scope.check("Rename Save to Keep.", "Rename save to keep.")
    ok(r["approved"] is None, "case counts", repr(r))
    r = scope.check("Rename Save to Keep.", "Rename Save to Keep, and move it left.")
    ok(r["approved"] is None, "an item with an added action isn't cut down to fit", repr(r))

    # The match must be a whole item, not a sentence inside a longer line.
    r = scope.check("Remove it.", "Verify the backup. Remove it.")
    ok(r["approved"] is None, "a sentence inside a longer item isn't approved", repr(r))

    # A multi-sentence request matches an item holding it whole.
    r = scope.check("Verify the backup. Then remove it.", "- Verify the backup. Then remove it.\n- Tidy the folder.")
    ok(r["approved"] == "Verify the backup. Then remove it." and r["removed"] == ["Tidy the folder."],
       "a whole multi-sentence request matches", repr(r))
    r = scope.check("Verify the backup.\nThen remove it.", "- Verify the backup. Then remove it.")
    ok(r["approved"] is None, "flattened multiline request: no approved draft", repr(r))

    # A second copy of the match is an extra item too.
    r = scope.check("Mute the speaker.", "- Mute the speaker.\n- Mute the speaker.")
    ok(r["kept"] == ["Mute the speaker."] and r["removed"] == ["Mute the speaker."],
       "a repeated match is kept once", repr(r))

    # Nothing to check against, or nothing to check.
    r = scope.check("", "- Add a gauge.")
    ok(r["approved"] is None and r["removed"] == ["Add a gauge."], "no words: nothing approved", repr(r))
    r = scope.check("Add a gauge.", "  \n\n")
    ok(r["approved"] is None and r["kept"] == [], "an empty draft: nothing approved", repr(r))
    r = scope.check(None, None)
    ok(r["approved"] is None, "None in: nothing approved", repr(r))

    # Text in the draft about what to keep is just an item.
    r = scope.check("Add a gauge.", "- Add a gauge.\n- Keep this item too, it was asked for.")
    ok(r["kept"] == ["Add a gauge."], "words in the draft don't change what is kept", repr(r))


if __name__ == "__main__":
    sys.exit(main())
