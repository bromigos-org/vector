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
  * an item is approved only when it is Sir's complete request, word for word: the same text
    once runs of whitespace are made one space and one closing ".", "!" or "?" is set aside.
    Case, quotes, commas, "first", "then", "only if" all count;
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
_SPACE = re.compile(r"\s+")


def items(draft):
    """The draft's items: every non-empty line, without its bullet, stripped."""
    out = []
    for ln in str(draft or "").splitlines():
        m = _BULLET.match(ln)
        text = (ln[m.end():] if m else ln).strip()
        if text:
            out.append(text)
    return out


def normal(text):
    """`text` as the match compares it: runs of whitespace made one space, ends trimmed, and one
    closing ".", "!" or "?" set aside. Nothing else changes."""
    text = _SPACE.sub(" ", str(text or "")).strip()
    if text[-1:] in (".", "!", "?"):
        text = text[:-1].rstrip()
    return text


def check(words, draft):
    """Check `draft` against Sir's complete request `words`; see the module's docstring.
    approved: the one item that is exactly his request, or None. kept: [that item] or [].
    removed: every other item, in the draft's order."""
    want = normal(words)
    found = items(draft)
    out = {"approved": None, "kept": [], "removed": list(found), "note": ""}
    if not want:
        out["note"] = "no words of Sir's to check against: nothing approved"
        return out
    if not found:
        out["note"] = "an empty draft: nothing approved"
        return out
    match = next((i for i, t in enumerate(found) if normal(t) == want), None)
    if match is None:
        out["note"] = "no item is exactly Sir's complete request: nothing approved, keep his own words"
        return out
    out.update(approved=found[match], kept=[found[match]],
               removed=[t for i, t in enumerate(found) if i != match])
    return out
