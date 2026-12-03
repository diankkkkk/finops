"""What a human may conclude about a machine verdict, and what that conclusion means — pure, no I/O.

A review produces a verdict; a person then disposes of it. Those are two events by two actors at two
times, recorded in two tables (CLAUDE.md rule 7), and this module holds the rules governing the second
one so they can be unit-tested without a warehouse and applied identically by every caller.

The rules are deliberately narrow. A disposition may:

  * CONCUR — agree with the machine, leaving the verdict standing;
  * OVERRIDE — replace it with a different verdict, which must be stated;
  * REROUTE — send the case to a different reviewer without concluding it;
  * REQUEST_INFO — send the case BACK for more evidence, without concluding it;
  * SENIOR_APPROVAL — a second signature on a verdict that requires one (high risk, AMLR Art. 39
    correspondent banking), recorded as its own event rather than as a flag on the first.

REROUTE and REQUEST_INFO both leave the review open, and they are separate outcomes because they ask for
different things: a reroute changes WHO decides on the evidence in hand, while a request for information
says the evidence itself is not enough and more diligence must be done before anybody can decide. Collapsing
them would lose the distinction an auditor needs — whether a case waited because it was queued to the wrong
person or because the file was thin.

What it may NOT do is undo a statutory prohibition. AMLR forbids a relationship with a confirmed
sanctioned party, so a ``fail`` carrying that block is not a matter of judgement and no signature can
authorise it — the ladder of who-may-decide-what stops there. This is the same one-directional property
the compliance gate has: a human may be more conservative than the machine freely, and less conservative
only where the law leaves discretion.
"""
from __future__ import annotations

# The outcomes the contract allows (01_customers.yaml, cdd_dispositions.disposition_outcome). Named here
# so the writer and the tests share one definition and a contract change surfaces as a failing test rather
# than as a rejected INSERT at runtime.
CONCUR = "concur"
OVERRIDE = "override"
REROUTE = "reroute"
REQUEST_INFO = "request_info"
SENIOR_APPROVAL = "senior_approval"

DISPOSITION_OUTCOMES = frozenset({CONCUR, OVERRIDE, REROUTE, REQUEST_INFO, SENIOR_APPROVAL})

# The verdicts a human may set. The same vocabulary the machine writes (cdd_records.cdd_decision), because
# a disposition replaces a verdict rather than speaking a second language about it — a reviewer's "approve"
# and the machine's "clear" being different strings is how two readers reach different conclusions from one
# case.
VERDICTS = frozenset({"clear", "review", "fail"})

# Which outcomes CONCLUDE the review, and which leave it open. A reroute hands the case to somebody else and
# a request for information sends it back for more diligence: in neither is the file any more decided than
# before, so the lifecycle must not read as complete or the case leaves every queue. Senior approval is a
# second signature on a verdict already reached — the review it signs off is concluded, which is exactly why
# the signature was required.
_CONCLUDING_OUTCOMES = frozenset({CONCUR, OVERRIDE, SENIOR_APPROVAL})

# The FIRST-LINE conclusions — the ones a case may carry exactly one of. A senior signature is deliberately
# absent: it is the SECOND signature the four-eyes control asks for, so it must be allowed to follow one of
# these rather than be refused as a duplicate.
_FIRST_LINE_CONCLUSIONS = frozenset({CONCUR, OVERRIDE})

# The concluding set as a SQL literal, for the writer's "what is already concluded on this verdict?" read.
# Derived rather than typed a second time: a hand-written list that drifted from the set above would read the
# wrong prior conclusion, or none. Sorted so the emitted SQL is stable.
CONCLUDING_OUTCOMES_SQL = ", ".join(f"'{o}'" for o in sorted(_CONCLUDING_OUTCOMES))


class AlreadyDisposed(Exception):
    """A case somebody has already concluded cannot be concluded again.

    Its own type rather than a ValueError, because the caller must answer it differently: a ValueError here
    means the submission was malformed and the reviewer should correct it (422), while this means the case was
    decided by somebody else while they were looking at it (409) — nothing about their input is wrong.
    """


class MandatoryDiligenceMissing(Exception):
    """A case cannot be cleared because part of the CDD minimum was never performed.

    Its own type, like the others here, because it asks the reviewer for something specific: not to correct
    their input and not to accept that somebody else decided, but to obtain the missing evidence — or to
    reject. The endpoint answers 422, since the submission genuinely cannot be recorded as made.
    """


class FourEyesRefusal(Exception):
    """A second signature the same person cannot supply.

    Distinct from :class:`AlreadyDisposed`, which says the case is settled. This says the case is NOT yet
    settled — it needs a second pair of eyes, and the eyes offered are the first pair again. The person is
    told to fetch a colleague, not that they are too late.
    """


def duplicate_conclusion_refusal(*, outcome: str, prior_outcome: str | None,
                                 prior_reviewer: str | None, reviewer: str) -> str | None:
    """Why this conclusion may NOT be recorded on top of an existing one, or ``None`` when it may.

    Two rules, and they are opposites, which is why one function holds both — a guard that could only refuse
    would kill the very control the second signature exists to satisfy.

    A REPEAT of a first-line conclusion is refused. Two reviewers reading the same case both find it
    undecided and both sign it, leaving contradictory conclusions on one verdict with nothing to say which
    stands. Which of two disagreeing humans is right is not a question code can answer, so the second is
    refused rather than merged.

    A SENIOR SIGNATURE on top of a first-line conclusion is ALLOWED — that is the four-eyes control (AMLR
    Art. 42 for PEP/EDD, Art. 39 for correspondent banking), and refusing it would mean no case could ever
    be escalated for the second signature it legally requires. But it must come from a DIFFERENT person: a
    control two people are meant to satisfy, that one person can satisfy twice, is not a control at all.
    Identity is compared case-insensitively on the trimmed string, because ``MLRO@bank.example`` and
    ``mlro@bank.example`` are one person and treating them as two is how the control is defeated by a
    keystroke.

    A senior signature following ANOTHER senior signature is refused as a repeat: the control asks for a
    second pair of eyes, not an unbounded queue of them.
    """
    if outcome not in DISPOSITION_OUTCOMES:
        raise ValueError(f"unknown disposition outcome {outcome!r}")
    if prior_outcome is None:
        return None
    # An outcome that concludes nothing cannot duplicate a conclusion. A reroute or a request for more
    # evidence is a step in a review, and several may follow one another — including after a conclusion,
    # which is how a closed case is re-opened for more work.
    if outcome not in _CONCLUDING_OUTCOMES:
        return None
    if prior_outcome not in DISPOSITION_OUTCOMES:
        raise ValueError(
            f"the conclusion already on this verdict ({prior_outcome!r}) is not in the disposition "
            f"vocabulary — the record cannot be judged against a rule it does not fit")

    if outcome == SENIOR_APPROVAL and prior_outcome in _FIRST_LINE_CONCLUSIONS:
        if (prior_reviewer or "").strip().casefold() == (reviewer or "").strip().casefold():
            return (f"this verdict was already concluded as {prior_outcome!r} by {prior_reviewer!r}, and a "
                    f"senior signature must come from a second person — {reviewer!r} signing their own "
                    f"conclusion satisfies the form of four-eyes review (AMLR Art. 42) without its "
                    f"substance")
        return None

    return (f"this verdict was already concluded as {prior_outcome!r} by {prior_reviewer!r} — a second "
            f"{outcome!r} would leave two decisions on one verdict with nothing to say which stands. "
            f"Re-open the case if the decision needs to change.")


# The outcomes that ask the AGENT for more work rather than moving the case between people. Named separately
# from "does not conclude" because the two questions have different answers: a reroute leaves the review open
# and asks nothing of the agent, while this reopens the diligence itself.
_REOPENING_OUTCOMES = frozenset({REQUEST_INFO})


def resulting_verdict(*, outcome: str, system_decision: str,
                      human_decision: str | None) -> str:
    """The verdict that stands after this disposition.

    ``concur`` and ``senior_approval`` leave the machine's verdict in place — agreeing with a decision does
    not restate it, and requiring a reviewer to retype it invites a transcription error on the one value
    that matters. ``override`` demands an explicit verdict: an override that does not say what it overrides
    TO is not a decision, and defaulting it (to reject, say) would let an unstated intention silently
    reject a customer.

    ``reroute`` and ``request_info`` keep the machine's verdict, because nobody has yet concluded anything —
    and in the request_info case the verdict that eventually stands will come from the agent's NEXT review,
    written as its own record rather than by editing this one.
    """
    if outcome not in DISPOSITION_OUTCOMES:
        raise ValueError(
            f"disposition outcome must be one of {', '.join(sorted(DISPOSITION_OUTCOMES))} — "
            f"got {outcome!r}")
    if system_decision not in VERDICTS:
        raise ValueError(
            f"the machine verdict being disposed of must be one of {', '.join(sorted(VERDICTS))} — "
            f"got {system_decision!r}")

    if outcome != OVERRIDE:
        return system_decision

    if human_decision not in VERDICTS:
        raise ValueError(
            "an override must state the verdict it replaces the machine's with, one of "
            f"{', '.join(sorted(VERDICTS))} — got {human_decision!r}. Defaulting it would let an "
            "unstated intention decide a customer's outcome")
    return human_decision


def concludes_review(outcome: str) -> bool:
    """Whether this disposition ENDS the review (so the case may leave the queue).

    A reroute does not: the case has changed hands, not been decided, and marking it complete would drop
    it out of every queue with nobody having concluded anything — the failure mode is silent, because a
    completed case looks handled. Nor does a request for information, for the same reason and more sharply:
    the reviewer has said the file is not yet decidable.
    """
    if outcome not in DISPOSITION_OUTCOMES:
        raise ValueError(f"unknown disposition outcome {outcome!r}")
    return outcome in _CONCLUDING_OUTCOMES


def reopens_diligence(outcome: str) -> bool:
    """Whether this disposition sends the case back to the AGENT for more work.

    Only ``request_info`` does. The distinction from a reroute matters because it decides whether the
    suspended graph resumes into another review pass or simply ends: a reroute moves the case between
    people, so there is nothing more for the agent to do; a request for information is a statement that the
    evidence is insufficient, which only more diligence can answer.
    """
    if outcome not in DISPOSITION_OUTCOMES:
        raise ValueError(f"unknown disposition outcome {outcome!r}")
    return outcome in _REOPENING_OUTCOMES


def override_refusal(*, system_decision: str, human_decision: str | None,
                     statutory_block: str | None) -> str | None:
    """Why this disposition may NOT be recorded, or ``None`` when it may.

    One rule, and it is the whole point of the function: a verdict a STATUTE produced is not open to
    judgement. AMLR prohibits the relationship outright for a confirmed sanctioned party, so no reviewer
    and no senior signature may turn that ``fail`` into an onboarding — the person is not exercising
    discretion the law grants them, they are overruling the law.

    Everything else IS discretion: a reviewer may reject a customer the machine cleared (more
    conservative, always allowed), and may clear a customer the machine sent to review (the reason it
    escalated was uncertainty, which is precisely what the human resolves).

    ``statutory_block`` is the gate's own reason string, passed in rather than re-derived here — one
    authority for "the law forbids this", so a second implementation cannot disagree with the first.
    """
    if not statutory_block:
        return None
    if system_decision != "fail":
        # A statutory block that did not produce a fail is a contradiction in the caller's inputs, not a
        # disposition to police. Fail loud rather than quietly allowing it.
        raise ValueError(
            f"inconsistent case: a statutory block ({statutory_block}) with a "
            f"{system_decision!r} verdict — the block must have produced a fail")
    if human_decision in (None, "fail"):
        return None
    return (f"this verdict rests on a statutory prohibition ({statutory_block}); it cannot be overridden "
            f"to {human_decision!r} — AMLR forbids the relationship, so no reviewer or senior approval "
            f"may authorise it")


def unevidenced_clear_refusal(*, human_decision: str | None, missing_diligence: list[str]) -> str | None:
    """Why this case may NOT be cleared, or ``None`` when it may — the CDD MINIMUM, not a judgement.

    A reviewer's discretion is over what the evidence MEANS: a name that resembles a designation, a PEP
    relationship, an adverse-media article, a source of wealth that reads thin. That is what an escalation
    exists for, and code must not second-guess any of it.

    What discretion does not extend to is whether the diligence was DONE. AMLR Arts. 20-24 set a minimum
    every customer must meet before a relationship may begin — identity verified, address verified, the
    mandatory screens actually run, risk scored, and for a legal entity its beneficial ownership resolved.
    Those are facts, not readings of facts, and a case where one is absent is not a case a person may judge
    to be fine: there is nothing to judge. Clearing it records a diligence that never happened, which is
    exactly the finding an audit is looking for.

    So this refuses ``clear`` — and only ``clear`` — while a minimum is unmet. Every other conclusion stays
    open: a reviewer may reject, may keep the case in review, may reroute it, and may send it back for the
    missing work. The way past this refusal is to obtain the evidence, which is the point.

    ``missing_diligence`` is read from the FACT TABLES at disposition time rather than from the gate's
    stored prose, because prose cannot be tested and because the gap may have been closed since: a reviewer
    who chased down the missing document should be able to clear the case, and re-reading the facts is what
    lets them.
    """
    if human_decision != "clear":
        return None
    gaps = [g for g in (missing_diligence or []) if str(g).strip()]
    if not gaps:
        return None
    return ("this case cannot be cleared while mandatory customer due diligence is missing (AMLR Arts. "
            "20-24): " + "; ".join(sorted(gaps)) + ". A reviewer's discretion covers what the evidence "
            "means, not whether it exists — obtain the missing evidence (request_info) or reject, but "
            "clearing it would record diligence that was never performed")
