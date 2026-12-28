"""A draft keeps to what Sir actually said: a second check, with no tools and no model, that
sees only his words and a draft VECTOR wrote from them, and approves only what is exactly his
complete request.

  check(words, draft)  -> {"approved", "kept", "removed", "note"}

A draft (a build goal, a request for the shift, a pull request's description) can add scope
nobody asked for: an extra feature, a "while I'm at it", the broad reading of words that also
had a narrow one, or a shortened request that drops a condition or a step done first. Cutting
a sentence at a word boundary can't tell whether what it drops qualifies what it keeps, so the
check doesn't cut. It matches exactly:

  * the draft's items are its non-empty lines, each without its bullet ("- ", "* ", "1. ");
  * an item is approved only when it matches Sir's complete request after trimming
    surrounding whitespace. Case, punctuation and internal whitespace all count;
  * that one item is the approved draft, in the draft's own text. Every other item is removed:
    extra items, a second copy of the match, and any item that is only part of the request
    (it may have dropped a prerequisite, a condition or a negation);
  * when no item matches, there is no approved draft ("approved": None). The caller keeps
    Sir's own words, never the unchecked draft. No words, or an empty draft, also approve
    nothing.

It has no tools and calls nothing: no model, no network, no files. It sees only the two
strings it is given. tools/test-draft-scope.py covers it offline.
"""
import re

_BULLET = re.compile(r"^\s*(?:[-*•]|\d{1,3}[.)])\s+")


def items(draft):
    """The draft's items: every non-empty line, without its bullet, stripped."""
    out = []
    for ln in str(draft or "").splitlines():
        m = _BULLET.match(ln)
        text = (ln[m.end():] if m else ln).strip()
        if text:
            out.append(text)
    return out


def check(words, draft):
    """Check `draft` against Sir's complete request `words`; see the module's docstring.
    approved: the one item that is exactly his request, or None. kept: [that item] or [].
    removed: every other item, in the draft's order."""
    want = str(words or "").strip()
    found = items(draft)
    out = {"approved": None, "kept": [], "removed": list(found), "note": ""}
    if not want:
        out["note"] = "no words of Sir's to check against: nothing approved"
        return out
    if not found:
        out["note"] = "an empty draft: nothing approved"
        return out
    match = next((i for i, t in enumerate(found) if t == want), None)
    if match is None:
        out["note"] = "no item is exactly Sir's complete request: nothing approved, keep his own words"
        return out
    out.update(approved=found[match], kept=[found[match]],
               removed=[t for i, t in enumerate(found) if i != match])
    return out


def suggestions(words, draft):
    """What the check took out of `draft`, as suggestions for Sir to choose: every removed item
    in the draft's order, each once, without a repeated copy of his own request (that is no
    extra). Nothing here is done; the caller files only his words and shows these."""
    want = str(words or "").strip()
    out, seen = [], set()
    for t in check(words, draft)["removed"]:
        if t != want and t not in seen:
            seen.add(t)
            out.append(t)
    return out


def main():
    """Review two UTF-8 text files at the terminal and print only the approved text."""
    import argparse
    import json
    from pathlib import Path
    import sys

    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("original", type=Path, help="file containing the complete owner request")
    parser.add_argument("draft", type=Path, help="file containing the proposed draft")
    args = parser.parse_args()
    try:
        original = args.original.read_bytes().decode("utf-8")
        draft = args.draft.read_bytes().decode("utf-8")
    except (OSError, UnicodeError) as exc:
        parser.error(str(exc))

    result = check(original, draft)
    approved = result["approved"]
    if approved is None:
        if not original.strip() or not result["removed"]:
            print(result["note"], file=sys.stderr)
            return 1
        if not sys.stdin.isatty():
            print("Draft confirmation requires terminal input.", file=sys.stderr)
            return 1
        # Escape embedded control characters so the draft cannot modify the review display.
        print(f"Original request: {json.dumps(original)}", file=sys.stderr)
        print(f"Proposed draft: {json.dumps(draft)}", file=sys.stderr)
        print("Type approve to keep this exact draft, or press Enter to decline.",
              file=sys.stderr, flush=True)
        if sys.stdin.readline() != "approve\n":
            return 1
        approved = draft

    if sys.stdout.isatty():
        print(json.dumps(approved))
    else:
        sys.stdout.buffer.write(approved.encode("utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
