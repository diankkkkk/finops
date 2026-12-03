"""Interface data objects for the KYC module — frozen dataclasses, pure Python, serializable.

These are the types the deterministic gate (:mod:`kyc.core.gate`) speaks: what the feature/tool layers
establish about a prospect (identity, screening, ownership, required evidence) assembled as
:class:`CaseEvidence`, and what the gate returns (:class:`GateResult` — pass or block, the CDD depth the
case requires, the measured confidence, and who a blocked case goes to). Nothing here touches Spark, so
the whole path is unit-testable in isolation (the seams that carry the real integration risk get tested
before the agent or any Spark glue sits on top).

Boundary with the Risk Engine: KYC does NOT compute risk. It reads the AMLA RTS classification the
Risk Engine produced (``risk_classification`` below, from the ``afc-risk-engine`` endpoint /
``v_customers_current``) and uses it to calibrate CDD depth — never the other way round.
"""
from __future__ import annotations

import re

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Literal

from kyc.core.mrz_transliteration import mrz_transliterate

Segment = Literal["retail_sme", "wealth", "corporate"]
# The AMLA RTS four-tier classification the Risk Engine emits. KYC reads it, never sets it.
RiskClassification = Literal["low", "medium", "substantial", "high"]
# CDD depth the case requires (AMLR Arts. 33 / 20 / 34-41), written to cdd_records.cdd_type.
CddType = Literal["sdd", "cdd", "edd"]
# The KYC verdict written to cdd_records.cdd_decision (KYC-013/014) — resolved from the review's own
# conclusion and the gate's result, never returned by the gate itself.
Decision = Literal["clear", "review", "fail"]
# The gate's own outcome (mirrors audit.compliance_checks.check_result).
GateOutcome = Literal["pass", "block"]
# Why a block happened. `statutory` is the AMLR prohibition (no human can sign it off); `human_review`
# is everything a human decides.
BlockKind = Literal["statutory", "human_review"]
# One onboarding-time screening check's outcome (mirrors screening_checks.match_status).
ScreenStatus = Literal["no_match", "hit"]
ScreenType = Literal["sanctions", "pep", "watchlist", "adverse_media", "country", "fraud"]



@dataclass(frozen=True)
class IdentityResult:
    """Outcome of identity capture + verification for the prospect (AMLR Arts. 22/23).

    ``verified`` is the gate: AMLR Art. 23 forbids establishing the relationship before identity is
    verified, so a False here blocks onboarding regardless of everything else. ``document_present``
    distinguishes "no document supplied yet" (still in progress) from "supplied and failed"
    (a hard problem) — the decision must not read an absent document as a pass (fail-closed).
    """
    verified: bool
    document_present: bool
    address_verified: bool


@dataclass(frozen=True)
class ScreenHit:
    """One onboarding-time screening result — the unit KYC writes to ``screening_checks``.

    A ``sanctions`` hit that is an exact/active match is the strongest negative signal (→ reject);
    a ``pep`` or ``country`` hit is an escalation signal, not an auto-reject. ``exact_active`` lets
    the decision tell a confirmed sanctions match from a near-miss/alias that only warrants review.
    """
    screen_type: ScreenType
    status: ScreenStatus
    exact_active: bool = False           # only meaningful for sanctions: confirmed live designation
    matched_entry_id: str | None = None  # the exact list-entry version the hit matched (screening_checks pin)


@dataclass(frozen=True)
class SubjectConfirmation:
    """What a check was performed ON, beside the same value established independently.

    A check answers a question about a subject, and the subject is a value the review supplied. The gate
    sees the answer, never the question, so a check performed on the WRONG subject looks exactly like a
    clean one — screening a misspelt name finds nothing, and finding nothing reads as nothing being there.
    Confirming the subject is what stops the review's own choice of subject deciding an automated approval.

    ``asserted`` is the value the check ran on. ``confirmed`` is that value re-established from something
    the review did not choose — a machine-readable zone on the document, a row of record. ``None`` on either
    side means unconfirmed, which is NOT a confirmation: the gate blocks on an unconfirmable subject exactly
    as it blocks on a contradicted one, because both mean nobody knows who was checked.

    ``label`` is how the subject reads in a reviewer's reason line ("the name that was screened").
    ``describes`` names what it is a subject OF, so a reason line says which check is affected.

    ``also_checked`` carries the OTHER subjects the same check was performed on. A check is run once per
    party — a corporate file screens the applicant, the company, every beneficial owner and every
    intermediate entity through one ``sanctions_check`` — so the question the gate must ask is whether the
    established subject WAS AMONG those checked, not whether every check was about it. Asking the second
    reports a correctly screened beneficial owner as a wrong-subject block, on a file that screened MORE
    than the minimum. Recorded so a reason line can say what was checked instead of the established value.
    """
    label: str
    asserted: str | None
    confirmed: str | None
    describes: str
    also_checked: tuple[str, ...] = ()

    @staticmethod
    def _norm(v: str | None) -> frozenset[str]:
        """The subject reduced to what IDENTIFIES it: its words, case- and order-insensitive.

        Two spellings of one subject must compare equal, or the check blocks correct cases and its
        escalations stop meaning anything. Case, spacing and WORD ORDER are all presentation: a passport's
        machine-readable zone states a name surname-first ("VANDERMEER LISE") and a person writes it
        given-name-first ("Lise Vandermeer"), and those are the same customer. Punctuation goes the same way.

        Punctuation is DROPPED rather than replaced by a space, because a machine-readable zone drops it too:
        an apostrophe or hyphen inside a word ("O'Brien", "Sayed-Ahmed") appears there as "OBRIEN",
        "SAYEDAHMED". Splitting on it instead would make one name two words and block the customer.

        A DIACRITIC is presentation too, and the machine-readable zone is where that becomes unavoidable: it
        carries only A-Z, so ICAO 9303 requires the transliterated form. A passport reading "Kröger" prints
        KROEGER in its own zone, and a check run on the printed name would otherwise disagree with the name
        established from the zone — for the same person, on every European name that carries a mark. So the
        same fold is applied to both sides before comparing (Kröger, KROEGER and Kroeger are one subject).

        What this deliberately does NOT forgive is a different WORD — a middle name only one side carries, a
        misspelling, another person entirely. Those are exactly the cases where a screen answers about
        somebody else, so they must still block: compared as a SET of words, never a subsequence or a fuzzy
        distance. Folding a diacritic is not fuzziness; it is reading the two renderings of one letter.
        """
        folded = mrz_transliterate(v)
        return frozenset(re.sub(r"[^0-9A-Za-z\s]", "", folded).upper().split())

    @property
    def _checked(self) -> list[frozenset[str]]:
        """Every subject this check was performed on, normalised — the primary one and the rest."""
        return [self._norm(v) for v in (self.asserted, *self.also_checked)]

    @property
    def agrees(self) -> bool:
        """Whether the independently established subject is among those this check was performed on."""
        confirmed = self._norm(self.confirmed)
        return bool(confirmed) and any(c and c == confirmed for c in self._checked)

    def unmet_reason(self) -> str | None:
        """Why this subject cannot support an automated decision, or ``None`` when it can.

        The question is whether the ESTABLISHED subject was checked — never whether every check was about
        it. Extra parties are extra diligence: a corporate file screens the company, each beneficial owner
        and each intermediate entity through the same tool, and reading those as wrong subjects would refuse
        automation to the files that examined the most.
        """
        checked = [c for c in self._checked if c]
        confirmed = self._norm(self.confirmed)
        if not checked:
            return f"{self.label} is unknown, so the {self.describes} check has no established subject"
        if not confirmed:
            return f"{self.label} ({self.asserted}) could not be independently confirmed"
        if not any(c == confirmed for c in checked):
            names = ", ".join(str(v) for v in (self.asserted, *self.also_checked) if v)
            return (f"the {self.describes} check was never performed on the value independently established "
                    f"for this customer ({self.confirmed}) — {self.label} was {names}")
        return None


@dataclass(frozen=True)
class OwnershipResult:
    """Beneficial-ownership resolution outcome for a legal entity (AMLR Arts. 51-68; corporate lane).

    ``None`` on every field for an individual (no ownership to resolve) — absent, not "clean".
    ``ubo_resolved`` False on a corporate is a HARD BLOCKER (escalate to a specialist): an
    unresolved ultimate beneficial owner means the entity cannot be onboarded straight-through.
    """
    ubo_resolved: bool | None = None                 # None = not applicable (individual)
    unresolved_reason: str | None = None             # circular ownership / nominee / sub-threshold
    opacity: float | None = None                     # 0..1 structural concealment risk (informational)
    # How the UBO(s) were established, when resolved (AMLR Art. 52 ownership / AMLR Art. 53 control / AMLR Art. 22(2)
    # SMO fallback) — carried into the decision rationale so the basis is auditable. None on an
    # individual or an unresolved entity.
    resolution_basis: str | None = None              # 'ownership' | 'control' | 'smo_fallback' | mixed
    identified_ubos: tuple[str, ...] = ()            # resolved natural persons' names (empty = none)


@dataclass(frozen=True)
class RequiredEvidenceResult:
    """Whether the segment's mandatory evidence was established — a sufficiency finding, not a verdict.

    Produced by the ``check_required_evidence`` tool the review calls: deterministic predicates over the
    screens/documents/tier, plus a model assessment for the one qualitative requirement (wealth-lane
    source-of-wealth depth). It enters the gate as a FACT, exactly as a screening hit does; it never
    authorises an outcome.

    ``all_present`` False means a mandatory segment requirement is unmet — the gate blocks to a human.
    Fails CLOSED: any error producing this result must set ``all_present=False`` with the reason in
    ``missing``, never default to True.
    """
    all_present: bool
    missing: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class CaseEvidence:
    """Everything the review established about a case — the fixed input the gate reads.

    Segment-aware: fields a segment cannot produce are left at their absent default (individuals
    have no ``ownership``; a thin file may have an unknown ``risk_classification`` until the Risk
    Engine has scored). The gate treats absent mandatory inputs as fail-closed, never as a pass.
    ``risk_classification`` is READ from the Risk Engine (not computed here).

    ``screens`` carries HITS only, so an empty list is ambiguous on its own — it means both "screened,
    nothing found" and "we could not tell what screening found". ``screens_established`` resolves that:
    it names the screen types whose result was actually read, so the gate can distinguish a clean screen
    from an unread one and refuse the second. It defaults to EMPTY, which reads as nothing established —
    a caller that omits it is blocked rather than passed.
    """
    customer_id: str
    segment: Segment
    identity: IdentityResult
    screens: list[ScreenHit]
    required_evidence: RequiredEvidenceResult
    # The screen types whose RESULT was read for this case, hit or clean. A mandatory screen absent from
    # this set was never established, whatever ``screens`` looks like.
    screens_established: frozenset[ScreenType] = frozenset()
    # What each check was performed ON, beside the same value established independently of whoever
    # supplied it. See :class:`SubjectConfirmation`.
    #
    # A check establishes a fact about a SUBJECT — this name, this country. The subject is an argument the
    # review filled in, and the gate sees only the finished answer, so a check performed on the wrong
    # subject is indistinguishable from a clean one: screening a misspelt name returns nothing found, and
    # nothing found reads as nothing there. That makes the review's choice of subject a necessary condition
    # on an automated approval, which is the one thing the gate exists to prevent.
    #
    # Carrying every subject in ONE collection is what makes the rule general: a subject added later is
    # confirmed by the same code, and a subject nobody confirms is visible as an empty confirmation rather
    # than as an absent check.
    subjects: tuple[SubjectConfirmation, ...] = ()
    ownership: OwnershipResult = OwnershipResult()
    # The Risk Engine's classification for this customer (None = not yet scored → fail-closed to a human).
    risk_classification: RiskClassification | None = None
    score_completeness: Decimal | None = None        # 0-1 data coverage of the risk score (thin file signal)
    # Confidence in the assembled evidence (0-1), measured by the caller from what that evidence
    # establishes. None = unmeasured, and the gate derives a conservative value instead.
    measured_confidence: Decimal | None = None


@dataclass(frozen=True)
class GateResult:
    """The gate's outcome: may the review's conclusion proceed?

    ``result`` is pass or block — never a verdict. A pass leaves the review's own conclusion standing
    (KYC-011 straight-through); a block sends the case to ``routed_to``, or ends it outright when
    ``block_kind`` is ``statutory`` (the AMLR sanctions prohibition, which no human signs off).

    ``cdd_type`` is the depth the case requires (RSK-003 → SDD/CDD/EDD), ``confidence`` the figure
    measured from the evidence and compared against the lane threshold. ``block_reasons`` is the
    audit-facing why (the case-pack seed) and is never empty on a block; ``pass_basis`` is the
    corresponding one-line why on a pass, so a straight-through case is explained too.
    """
    result: GateOutcome
    cdd_type: CddType
    confidence: Decimal
    block_kind: BlockKind | None = None
    routed_to: str | None = None                     # advisor | analyst | specialist | None
    block_reasons: list[str] = field(default_factory=list)
    pass_basis: str | None = None
