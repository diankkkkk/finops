"""The tagged blocks the agent emits, and the one rule for reading them back.

The agent's output is a mix of things with different audiences: `<say>` is the only text a customer may
read, `<decision>` carries the verdict that becomes a governed row, `<ownership>` carries the beneficial
owners that become the audit trail. Reading a tag out of the model's text is therefore not a formatting
convenience — it decides what a customer sees and what the record says.

Two properties every reader here has:

**A tag's body may not contain that tag's opening delimiter.** The model is *told about* these tags in its
own prompt, so it echoes them while planning ("Emit the ``<decision>`` block with recommendation…"). A plain
non-greedy ``<tag>(.*?)</tag>`` starts at that MENTION and closes at the real block, capturing prose. Two
different failures follow from one bug: the verdict becomes unparseable and nothing is recorded, while the
customer-facing extraction happily displays the agent's private checklist. Requiring the body to be free of
the opening tag forces the match to begin at the LAST opening before the close, so a mention can never
swallow a real block — however it is decorated (backticks, quotes, markdown), because the rule does not care
why the tag was mentioned.

**One definition, every reader.** These delimiters were previously defined separately in the parser and in
the scrubber, which is exactly how one of them can be hardened and the other left behind. A tag added later
inherits the rule by construction rather than by somebody remembering.
"""
from __future__ import annotations

import re

# The tags the agent emits. `say` is customer-facing; the rest are structured blocks the record reads.
SAY = "say"
DECISION = "decision"
OWNERSHIP = "ownership"


def tag_pattern(tag: str) -> re.Pattern[str]:
    """A compiled pattern matching ``<tag>body</tag>`` where the body contains no further ``<tag>``.

    Case-insensitive and dot-matches-newline, because a model's casing and line breaks are presentation.
    """
    return re.compile(rf"<{tag}>((?:(?!<{tag}>).)*?)</{tag}>", re.IGNORECASE | re.DOTALL)


# Precompiled for the three tags in use; a caller wanting another tag uses tag_pattern directly.
SAY_RE = tag_pattern(SAY)
DECISION_RE = tag_pattern(DECISION)
OWNERSHIP_RE = tag_pattern(OWNERSHIP)


def find_all(tag: str, text: str) -> list[str]:
    """Every body of ``tag`` in ``text``, stripped, in order. Empty list when the tag is absent."""
    return [b.strip() for b in tag_pattern(tag).findall(text or "")]


def find_last(tag: str, text: str) -> str | None:
    """The LAST body of ``tag``, or ``None`` when the tag is absent.

    Last rather than first: a turn that emits the block twice is a model that corrected itself, and the
    correction is the one that stands — the same reason a re-run tool result supersedes its earlier attempt.
    """
    bodies = find_all(tag, text)
    return bodies[-1] if bodies else None
