"""Customer-facing output scrubbing — keep internal reasoning off the customer's screen.

The agent marks what the customer may read by wrapping it in ``<say>...</say>``. That tag is the whole
control: text inside it was chosen to be read, and everything else the turn produced — reasoning,
planning, checklists, self-talk — is dropped by construction rather than by being recognised.

An untagged turn is therefore a turn that marked nothing as customer-facing, and it is treated as such:
nothing is shown for it. The alternative — showing the raw turn once patterns of internal reasoning have
been removed from it — cannot work, because it presumes the shapes reasoning takes are known in advance.
They are not: the register a model narrates in shifts freely, so each new phrasing shows in full and gets
recognised only after somebody has read it. A blocklist of them grows one leak at a time and is always one
behind. Defaulting to silence removes the guess: the customer sees a turn only when the agent said what
they may see, and the cost of a missed tag is a turn that says nothing rather than one that says too much.

``strip_thought`` remains as a second pass over the tagged content, for reasoning that ends up inside the
tag despite the instruction not to put it there.
"""
from __future__ import annotations

import re

from kyc.agent_tags import SAY, find_all, tag_pattern

# The closing <decision>{...}</decision> block — stripped from the customer-visible text (the caller
# parses it separately for the decision event).
DECISION_RE = tag_pattern("decision")

# The customer-facing text the agent wraps in <say>...</say>. This is the STRUCTURAL guardrail: the
# model is instructed to put ONLY what the customer should read inside <say>, and everything else
# (reasoning, checklists, self-narration) outside it. When present, we take the say-content verbatim —
# so leaked reasoning can't reach the customer by construction, not by pattern-matching. Absence of the
# tag falls back to the regex net below (older turns / a turn that forgot the tag).
#
# "By construction" only holds if the extraction cannot be fooled about WHERE the tag starts. The model is
# told about `<say>` in its own prompt and echoes it while planning, and a reader that begins at the first
# mention returns the planning text as though the model had addressed it to the customer — the guardrail
# then hands over precisely what it exists to withhold. The shared rule in :mod:`kyc.agent_tags` (a tag body
# carries no further opening tag) is what makes the structural claim true.


def extract_say(text: str) -> str | None:
    """Return the concatenated <say>…</say> content if the model used the tag, else None.

    Multiple <say> blocks (rare) are joined. This is the primary customer-facing extraction; when it
    returns a value the caller should use it directly (still passed through strip_thought as a belt-
    and-suspenders net). None means the model didn't tag this turn — fall back to strip_thought."""
    blocks = find_all(SAY, text)
    if not blocks:
        return None
    return " ".join(b for b in blocks if b).strip()

# A leading/standalone "Thought:" block through the next blank line (internal reasoning).
_THOUGHT_RE = re.compile(r"(?ms)^\s*Thought:.*?(?:\n\s*\n|\Z)")

# An INLINE "Thought:" the model appends mid-message (e.g. "…take a moment. Thought: running the
# screening tools…"). Everything from the first "Thought:" onward is internal reasoning, so cut it to
# the end. Matches "Thought:" not at line start (the leading case is handled above) — the word must be
# a token boundary so it never eats a legitimate "thought" inside a sentence.
_INLINE_THOUGHT_RE = re.compile(r"(?is)\bThought:\s.*\Z")

# Internal briefing blocks the model sometimes leaks (header + list/paragraph to the next blank line).
_INTERNAL_BLOCK_RE = re.compile(
    r"(?ms)^\s*(?:Summary of findings|Findings|Internal (?:summary|note|notes)|"
    r"Compliance summary|Risk summary|Screening summary)\s*:.*?(?:\n\s*\n|\Z)")

# Any Markdown code fence — a customer onboarding message has no legitimate use for one, and the
# biggest offender is the compliance verdict echoed in a fenced block.
_FENCE_RE = re.compile(r"(?ms)```.*?```")

# An UNFENCED compliance verdict echoed inline ({... "compliant" ... "block_reasons": [...]}).
_VERDICT_JSON_RE = re.compile(
    r'(?s)`{0,3}(?:json)?\s*\{.*?"compliant".*?"block_reasons"\s*:\s*\[.*?\]\s*\}\s*`{0,3}')

# A single line naming a compliance/screening artifact we never want the customer to see.
_COMPLIANCE_LINE_RE = re.compile(
    r"(?im)^.*\b(sanctions?(?:\s+matches?| screening| hits?)?|pep(?:\s+exposure|\s+screening|\s+match)?|"
    r"adverse media|screening check|corporate filings?|ownership lookup|ubo(?:s)?|"
    r"source of funds verification)\b.*$\n?")

# Unmistakable internal-reasoning tokens — tool names, decision mechanics, compliance/risk verdict
# wording, lane/segment mechanics. None appear in legitimate customer copy, so dropping any sentence
# containing one is a near-zero-false-positive safety net.
_INTERNAL_SENTENCE_RE = re.compile(
    r"(?i)("
    r"\b(?:compliance_check|score_risk|evidence_summary|sanctions_check|pep_screening|"
    r"enhanced_pep_screening|check_fraud|news_search|check_sanctioned_country|ownership_lookup|"
    r"ownership_analysis|resolve_ubo|lookup_registry|company_filings)\b"
    r"|\brisk band\b|\brisk tier\b|\bblock_reasons?\b|\bcompliant\s*(?:[=:]|is\s+(?:true|false))"
    r"|\bmust not onboard\b|\bi must escalate\b|\bescalat(?:e|ion) decision\b|\blane rules?\b|\bcompliance gate\b"
    r"|\bhandoff note\b|\bsummary of red flags\b|\bred[- ]flag pattern\b|\bred flags\b"
    r"|\bcannot onboard\b|\bfor the compliance (?:analyst|officer)\b"
    r"|\bnow i have\b|\bhere'?s what i(?:'ve| have)\b|\bi (?:still )?need to\b|\bi should ask\b"
    r"|\bi (?:need|have) to continue\b|\b(?:continue|proceed) with (?:corporate |the )?due[- ]diligence\b"
    r"|\bsubstantive due[- ]diligence\b|\bdue[- ]diligence (?:question|conversation)\b"
    r"|\bscreening (?:is )?(?:complete|clear|clean|done)\b|\bclean screening\b"
    r"|\blooking back at (?:the|my) (?:rules?|instructions?|guidance|guidelines?)\b"
    r"|\bthe rules (?:state|say|require|are|describe|mention|specify)\b"
    r"|\baccording to (?:the|my) (?:rules?|instructions?|guidance|policy|guidelines?)\b"
    r"|\b(?:wealth|corporate|retail(?:[_ ]sme)?)\s+lane\b|\bretail_sme\b"
    r"|\benhanced due[- ]diligence\b|\bprivate[- ]banking (?:case|lane|segment)\b"
    r"|\bi should have (?:identified|caught|flagged|classified|realiz|realis|recogni|spotted|noticed)"
    r"|\bcourse[- ]correct|\bmust review and approve\b|\b(?:advisor|analyst|specialist) must (?:review|approve)\b"
    r"|\brouted? to (?:a|an|the)\b"
    # ── third-person self-narration about the conversation (a customer message is 2nd-person "you";
    #    the agent talking ABOUT the customer in the 3rd person, or narrating what it still needs /
    #    what they did/didn't do, is internal reasoning that leaked — observed live in the corporate
    #    lane). ──
    r"|\b(?:he|she|they) (?:hasn'?t|haven'?t|didn'?t|has not|have not|still hasn'?t)\b"
    r"|\bi asked (?:him|her|them)\b|\bi (?:still )?need (?:him|her|them)\b"
    r"|\bneed\b[^.?!]*\bto answer my question\b|\binstead of answering\b"
    r"|\b(?:he|she|they) (?:uploaded|provided|answered|responded|mentioned|told me)\b"
    r"|\blet me ask (?:him|her|them|again)\b|\blet me run (?:the )?screen(?:ing)?\b|\brun(?:ning)? screening on\b"
    # ── instruction / meta-prompt quoting and out-of-character framing ──
    r"|\b(?:the|my) instructions?\b|\bmy (?:system )?prompt\b|\bthe prompt (?:say|state)"
    r"|\breal[- ]world scenario\b|\b(?:customer|client) master\b|\bmaster data\b"
    r"|\bnot (?:yet )?in the (?:customer|client) (?:master|database|records)\b"
    r")")


def _scrub_internal_sentences(text: str) -> str:
    """Drop whole sentences leaking internal reasoning / tool mechanics; keep the warm ones."""
    if not text:
        return text
    parts = re.split(r"(?<=[.!?])\s+", text)
    kept = [p for p in parts if not _INTERNAL_SENTENCE_RE.search(p)]
    out = " ".join(kept).strip()
    out = re.sub(r"^\s*\d+\.\s+", "", out)  # tidy an orphaned list enumerator
    return out


def customer_visible(content: str) -> str:
    """What the customer may read from one agent turn — ``""`` when the turn marked nothing.

    The single entry point for rendering a turn. Nothing is shown for a turn that carried no ``<say>`` tag
    (see the module docstring). Tagged content is stripped of MACHINE ARTIFACTS only — a leaked tool name, a
    verdict JSON, a code fence, a ``Thought:`` block. Those are unambiguous: no customer message contains
    them, so removing them cannot remove customer copy.

    What it deliberately does NOT do inside the tag is guess at prose. The phrase list exists because
    untagged turns used to be shown, and its entries are patterns of ordinary English — "I need to", "Now I
    have", "let me ask". Applied to text the model explicitly marked as the customer's message, they delete
    the message: "I need to ask you to upload a clearer photo" is the mandatory re-upload request, and
    removing it leaves the applicant staring at a blank turn with nothing to respond to. Guessing which
    sentences are reasoning is only worth its false positives where the alternative is showing reasoning
    verbatim — and inside the tag the alternative is showing what the agent meant to say.
    """
    said = extract_say(content or "")
    return "" if said is None else _strip_machine_artifacts(said.strip())


def _strip_machine_artifacts(text: str) -> str:
    """Remove what is unmistakably machine output: a ``Thought:`` block, a code fence, a verdict JSON, an
    internal briefing header, a line naming a screening artifact.

    Every pattern here identifies a SHAPE rather than a turn of phrase, so none of them can match ordinary
    customer copy — which is what makes them safe to apply to text the agent marked as the customer's.
    """
    if not text:
        return text
    cleaned = _THOUGHT_RE.sub("", text, count=1)
    cleaned = _INLINE_THOUGHT_RE.sub("", cleaned)   # an appended mid-message "Thought: …" → end
    cleaned = _FENCE_RE.sub("", cleaned)
    cleaned = _VERDICT_JSON_RE.sub("", cleaned)
    cleaned = _INTERNAL_BLOCK_RE.sub("", cleaned)
    cleaned = _COMPLIANCE_LINE_RE.sub("", cleaned)
    return cleaned.strip()


def strip_thought(text: str) -> str:
    """Machine artifacts removed, PLUS whole sentences matching the internal-reasoning phrase list.

    The phrase list is a set of guesses at how reasoning is worded, so it has false positives on ordinary
    customer copy — it is applied only where the alternative is worse. That is untagged text, which nothing
    marked as customer-facing and which would otherwise be shown verbatim.
    """
    if not text:
        return text
    return _scrub_internal_sentences(_strip_machine_artifacts(text)).strip()
