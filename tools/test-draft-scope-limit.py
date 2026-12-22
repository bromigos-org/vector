#!/usr/bin/env python3
"""The draft scope check (holo/vector/scope.py) has no item limit: it reads every line of a
draft, however long, and never stops at a cutoff of its own. This test puts the boundary at
the draft's last line: a long multiline draft whose items are all in scope is approved with
nothing removed, and the same draft with one item appended after its last line has exactly
that item removed. A check that read only the first N items would approve the first draft
wrongly or miss the appended item, and fail here.

    python3 tools/test-draft-scope-limit.py

Offline: the check calls nothing (no model, no network, no files), so this test needs nothing
but Python. Exit 1 on any failure.
"""
import os
import socket
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

BAD = [0]

REQUEST = "Add a GPU temperature gauge to my panel."
EXTRA = "Also restyle the whole panel's colours to match the new gauge."
# Longer than any cutoff a reader might guess at (100, 256, 1000, 4096 lines).
LENGTHS = (1, 2, 100, 101, 1000, 1001, 4096, 4097, 20000)


def ok(cond, what, detail=""):
    print(f"{'pass' if cond else 'FAIL'}  {what}" + (f"  ({detail})" if detail and not cond else ""))
    BAD[0] += not cond


def main():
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


def blank_padded(n):
    """A draft of n lines whose only item is the request, on its last line: every line before
    it is blank or whitespace, so it is no item and every item in it is allowed."""
    return "\n" * (n - 1) + f"- {REQUEST}"


def summary(r):
    return {"approved": r["approved"], "kept": r["kept"], "removed": len(r["removed"]),
            "last_removed": r["removed"][-1:] if r["removed"] else []}


def run(scope):
    for n in LENGTHS:
        # Allowed: the request is the draft's only item, on line n. Nothing to remove.
        draft = blank_padded(n)
        r = scope.check(REQUEST, draft)
        ok(r["approved"] == REQUEST and r["kept"] == [REQUEST] and r["removed"] == [],
           f"{n}-line draft of allowed items: the request on its last line is approved, nothing removed",
           repr(summary(r)))

        # The same draft with a disallowed item appended after its last line.
        r = scope.check(REQUEST, draft + "\n- " + EXTRA)
        ok(r["approved"] == REQUEST and r["removed"] == [EXTRA],
           f"{n}-line draft plus a disallowed item at line {n + 1}: that item is removed",
           repr(summary(r)))

        # The request only after n other items: the match is found past them, and every one
        # of them is removed, the last as well as the first.
        others = [f"Also add gauge number {i}." for i in range(1, n + 1)]
        draft = "\n".join(f"- {t}" for t in others + [REQUEST])
        r = scope.check(REQUEST, draft)
        ok(r["approved"] == REQUEST and r["removed"] == others,
           f"request after {n} extra items: approved, and all {n} extras removed",
           repr(summary(r)))

        # A draft of n extra items and no request: nothing approved, all n removed.
        r = scope.check(REQUEST, "\n".join(f"- {t}" for t in others))
        ok(r["approved"] is None and r["kept"] == [] and r["removed"] == others,
           f"{n} extra items and no request: nothing approved, all {n} removed",
           repr(summary(r)))

    # items() itself returns every item, not the first N.
    n = LENGTHS[-1]
    got = scope.items("\n".join(f"- item {i}" for i in range(n)))
    ok(len(got) == n and got[-1] == f"item {n - 1}", f"items() returns all {n} items, the last included",
       f"{len(got)} items, last {got[-1:]!r}")


if __name__ == "__main__":
    sys.exit(main())
