"""The deterministic CDD gate — may what the review concluded proceed?

No I/O, no Spark, **no model**: given assembled :class:`CaseEvidence`, return a :class:`GateResult`
(pass or block, why, and who a blocked case goes to). This is the module's testable core, unit-tested
across all three lanes and every risk tier before any agent, Spark glue, or persistence sits on top.

**A gate blocks; it does not decide.** The review that examined the case reaches its own conclusion;
this asks only whether that conclusion may stand. On a retail/SME case that is fully verified, screened
clean and scored ``low``, the gate passes and the review's ``onboard`` proceeds untouched — KYC-011's
zero manual touch. Everything else blocks to a human. The gate never makes an outcome less
conservative: a review that escalated is never pulled back to straight-through.

That one-directional shape is what makes straight-through processing lawful. STP has no human in it, so
it is an automated decision with legal effect (GDPR Art. 22; EU AI Act Art. 14) — defensible only where
deterministic logic authorised it. Hence no model call anywhere in this file. A model may *assess* a
qualitative requirement (source-of-wealth depth) and its judgement enters here as a fact on
:class:`RequiredEvidenceResult`, exactly as a fuzzy matcher's screening hit does; it never authorises.
No model judgement may be a necessary condition on a straight-through path.

:func:`measure_evidence_confidence` lives here too: it derives the confidence figure the gate then
compares against the lane threshold, so the measurement and the threshold it is judged by stay together.

The gate is LIFECYCLE-AGNOSTIC — the same outcomes mean the same thing at onboarding as at a
periodic/event-driven review of an existing customer. The human-facing action (onboard vs retain, reject
vs exit) is derived downstream from (verdict x cdd_trigger_type), never here.

Blocks follow the Risk Engine's AMLA RTS tiers:
  * STATUTORY — a confirmed active sanctions match (exact + active). The one hard block; AMLR forbids
                the relationship outright, so no review conclusion can carry it.
  * REVIEW    — anything that needs a human: required evidence missing, identity/address not verified,
                unresolved UBO (corporate hard blocker), any PEP/adverse-media/country hit, confidence
                below the lane threshold, a thin-file risk score, OR the lane is wealth/corporate
                (which ALWAYS route to a human, even when clean — KYC-012).
  * PASS      — only a retail_sme case that is fully verified, screened clean, has its required
                evidence, and is scored ``low`` by the Risk Engine, with confidence at/above the lane
                threshold. (AMLR Art. 33 SDD.)

Fail-closed throughout: an absent mandatory input (unverified identity, no risk score, unevaluated
evidence check) never passes. When in doubt, block — never pass on missing evidence.
"""
from __future__ import annotations

from decimal import Decimal

from kyc.core.schemas import CaseEvidence, GateResult
from kyc.core.policy import (AUTO_ONBOARD_TIERS, CDD_TYPE_BY_TIER, CONFIDENCE_DEDUCTIONS,
                             CONFIDENCE_FLOOR, MANDATORY_SCREEN_TYPES,
                             UNMEASURED_CONFIDENCE_SHORTFALL, lane)

# Ordered depths, so "the deeper of two" is a comparison rather than a nest of conditionals.
_CDD_DEPTH = {"sdd": 0, "cdd": 1, "edd": 2}
# Screening outcomes that carry their own enhanced-diligence floor regardless of the aggregate tier: a
# designation or a PEP relationship is an AMLR Arts. 34-41 trigger in its own right.
_EDD_SCREEN_TYPES = frozenset({"sanctions", "pep"})



def measure_evidence_confidence(findings: dict, *, screen_hit_count: int,
                                evidence_checked: bool) -> Decimal:
    """Confidence in the assembled evidence, 0.000-1.000.

    Derived from what the evidence actually establishes — an absent identity document, an unscored risk
    tier, an unresolved ownership chain and each screening hit all leave a question open, and a
    required-evidence check that could not run leaves the biggest one. A fully evidenced, clean file
    scores 1.000.

    Lands on ``cdd_records.decision_confidence`` via ``CaseEvidence.measured_confidence``, where a value
    below the segment threshold blocks to a human.
    """
    confidence = Decimal("1.000")
    if not findings.get("id_present"):
        confidence -= CONFIDENCE_DEDUCTIONS["no_identity_document"]
    elif not findings.get("id_verified"):
        confidence -= CONFIDENCE_DEDUCTIONS["identity_unverified"]
    if not findings.get("risk_classification"):
        confidence -= CONFIDENCE_DEDUCTIONS["no_risk_tier"]
    if findings.get("ubo_unresolved"):
        confidence -= CONFIDENCE_DEDUCTIONS["ubo_unresolved"]
    confidence -= CONFIDENCE_DEDUCTIONS["per_screening_hit"] * screen_hit_count
    if not evidence_checked:
        confidence -= CONFIDENCE_DEDUCTIONS["evidence_unchecked"]
    return max(CONFIDENCE_FLOOR, min(Decimal("1.000"), confidence)).quantize(Decimal("0.001"))


def required_cdd_depth(ev: CaseEvidence) -> str:
    """The CDD depth this case requires (SDD/CDD/EDD) — the Risk Engine tier, floored by screening.

    A classification, not an outcome: it says how deep the diligence must be, never whether the case may
    proceed. The review never sets it — a self-reported depth would let a thin file label itself simple.

    The tier is a weighted composite, so one binary flag can be diluted by everything else scoring clean —
    a sanctioned customer really does come back ``low`` when nothing else about them is unusual. Depth is
    not a composite though: a confirmed designation or a PEP relationship carries its own statutory floor
    (AMLR Arts. 34-41 enhanced due diligence), whatever the aggregate says. Taking the deeper of the two
    keeps the label honest — a rejected party is never recorded as simple due diligence.

    Unknown tier → EDD (fail-closed: an unscored customer needs the deepest diligence, never the lightest).
    """
    return depth_for(ev.risk_classification,
                     hit_screen_types={s.screen_type for s in ev.screens if s.status == "hit"})


def depth_for(risk_classification: str | None, *, hit_screen_types: set[str]) -> str:
    """:func:`required_cdd_depth` over loose values, for a caller that has no assembled evidence.

    The live path reads its screens back as dicts, and the depth rule must be the SAME one the headless
    path applies — a second mapping is how a sanctioned walk-in ends up labelled simple due diligence.
    """
    tier_type = "edd" if risk_classification is None else CDD_TYPE_BY_TIER.get(risk_classification, "edd")
    floor = "edd" if hit_screen_types & _EDD_SCREEN_TYPES else "sdd"
    return max(tier_type, floor, key=_CDD_DEPTH.__getitem__)


def statutory_block(ev: CaseEvidence) -> str | None:
    """The reason law forbids this relationship outright, or ``None``.

    One case today: a confirmed active sanctions match (exact + active). AMLR prohibits the relationship,
    so no review conclusion can carry it and no human can sign it off — this is the only block that ends
    in ``fail`` rather than a human review. Everything else that is "bad" escalates.
    """
    if any(s.screen_type == "sanctions" and s.status == "hit" and s.exact_active for s in ev.screens):
        return "confirmed active sanctions match"
    return None


def human_review_required(ev: CaseEvidence, *, confidence: Decimal) -> list[str]:
    """Every reason a human must decide this case. Empty = none, so the review's conclusion may stand.

    Each entry is audit-facing prose (the case-pack seed), so a blocked case always says why. ``confidence``
    is passed in rather than measured here: :func:`apply_gate` resolves it once — from the caller's
    measurement where there is one — and both the threshold comparison and the persisted value must be the
    same number.
    """
    lane_cfg = lane(ev.segment)
    reasons: list[str] = []

    if not ev.required_evidence.all_present:
        reasons.extend(ev.required_evidence.missing or ["required evidence not established"])

    if not ev.identity.document_present:
        reasons.append("identity document not yet provided")
    elif not ev.identity.verified:
        reasons.append("identity verification did not pass (AMLR Art. 23)")
    if not ev.identity.address_verified:
        reasons.append("address not verified")

    if ev.risk_classification is None:
        reasons.append("risk not yet scored by the Risk Engine (thin file / pending)")

    # Corporate: an unresolved UBO is a hard blocker for a specialist (AMLR Arts. 51-68).
    if ev.ownership.ubo_resolved is False:
        reasons.append(
            "ultimate beneficial ownership unresolved"
            + (f" ({ev.ownership.unresolved_reason})" if ev.ownership.unresolved_reason else "")
        )

    # A screen whose result nobody could read is not a clean screen (AMLR Art. 20). ``screens`` carries
    # hits only, so its emptiness alone cannot tell "screened, nothing found" from "we never saw what
    # screening found" — and reading the second as the first is how a designated customer passes a gate
    # that never saw the designation. Requiring each mandatory screen to have been ESTABLISHED closes that
    # regardless of how the caller assembled the evidence.
    for t in sorted(MANDATORY_SCREEN_TYPES - ev.screens_established):
        reasons.append(f"{t} screening result not established")

    # Every check was performed on a SUBJECT the review chose, and the gate sees only the answer. A check
    # run on the wrong subject is therefore indistinguishable from a clean one: screening a misspelt name
    # returns nothing found, and nothing found reads as nothing there. So each subject must agree with the
    # same value established independently of the review, and an unconfirmable subject blocks exactly as a
    # contradicted one does — both mean nobody knows who was checked.
    #
    # Iterating the collection rather than naming each subject is what keeps this general: a subject added
    # later is confirmed by this same code, with no rule to remember to extend.
    # Deduplicated: one wrong name is one problem however many checks were performed on it, and repeating the
    # same sentence per tool buries the other reasons a reviewer needs to read.
    for unmet in sorted({r for r in (s.unmet_reason() for s in ev.subjects) if r}):
        reasons.append(unmet)
    # A case carrying no subjects has had nothing confirmed, which reads as confirmation only if absence is
    # mistaken for agreement. Refused (fail-closed) — the same reading applied to an unread screen.
    if not ev.subjects:
        reasons.append("no check subject was confirmed for this case")

    # Any non-sanctions screening hit (pep / adverse_media / country / fraud / watchlist) is a
    # human-review signal, not an auto-reject.
    for t in sorted({s.screen_type for s in ev.screens if s.status == "hit"}):
        reasons.append(f"{t} screening hit")

    if confidence < Decimal(str(lane_cfg["confidence_threshold"])):
        reasons.append("decision confidence below segment threshold")

    # Lane rule — wealth & corporate ALWAYS go to a human, even when clean (KYC-012).
    if not lane_cfg["auto_onboard_eligible"] and not reasons:
        reason = f"{lane_cfg['label']} case requires mandatory human sign-off"
        # Surface HOW the UBO was established (AMLR Art. 52 ownership / AMLR Art. 53 control / AMLR Art. 22(2) SMO
        # fallback) so the reviewer sees the basis, not just "resolved". Basis rides the rationale only —
        # it never itself triggers review (an SMO-fallback / control resolution is still ubo_resolved).
        if ev.ownership.ubo_resolved and ev.ownership.resolution_basis:
            reason += f" (UBO resolved by {ev.ownership.resolution_basis})"
        reasons.append(reason)

    # Retail, clean, but not an auto-onboard tier — deeper diligence, human sign-off.
    if (not reasons and lane_cfg["auto_onboard_eligible"]
            and ev.risk_classification not in AUTO_ONBOARD_TIERS):
        reasons.append(f"risk tier '{ev.risk_classification}' exceeds straight-through threshold")

    return reasons


def _resolved_confidence(ev: CaseEvidence, *, has_review_signals: bool) -> Decimal:
    """The confidence figure the gate judges and persists.

    The caller's MEASURED value where one exists — derived from what the assembled evidence establishes.
    Absent a measurement, derive a value BELOW the lane threshold, so an unmeasured case blocks: the
    threshold comparison is "below blocks", so landing exactly ON it would let "nobody measured this"
    read as "measured, and good enough" (fail-closed — an absent measurement is not a passing one).
    """
    if ev.measured_confidence is not None:
        return Decimal(str(ev.measured_confidence))
    threshold = Decimal(str(lane(ev.segment)["confidence_threshold"]))
    return threshold / 2 if has_review_signals else threshold - UNMEASURED_CONFIDENCE_SHORTFALL


def apply_gate(ev: CaseEvidence) -> GateResult:
    """Apply the gate to a case: may the review's conclusion proceed? Pure; deterministic.

    Composes the predicates above — a statutory block ends it outright; otherwise any human-review reason
    blocks to the lane's reviewer; an empty reason set passes and the review's own conclusion stands.
    """
    depth = required_cdd_depth(ev)

    statutory = statutory_block(ev)
    if statutory is not None:
        return GateResult(result="block", block_kind="statutory", cdd_type=depth,
                          confidence=Decimal("1.000"), routed_to=None, block_reasons=[statutory])

    # Two passes: the confidence threshold is itself one of the review signals, so resolve confidence
    # against whether anything ELSE already needs a human before comparing it.
    provisional = human_review_required(ev, confidence=Decimal("1.000"))
    confidence = _resolved_confidence(ev, has_review_signals=bool(provisional))
    reasons = human_review_required(ev, confidence=confidence)

    if reasons:
        return GateResult(result="block", block_kind="human_review", cdd_type=depth,
                          confidence=confidence, routed_to=lane(ev.segment)["routed_to"] or "reviewer",
                          block_reasons=reasons)

    return GateResult(
        result="pass", block_kind=None, cdd_type=depth, confidence=confidence, routed_to=None,
        block_reasons=[],
        pass_basis="identity + address verified, screening clear, required evidence present, "
                   "low residual risk")


def resolve_verdict(proposal: str | None, gate: GateResult) -> tuple[str, bool]:
    """The verdict to persist, and whether the gate refused what the review concluded.

    Bounded agency: the review reaches its own conclusion and this decides whether it stands. The two
    directions are NOT symmetric, because the customer's exposure is not:

    * ``onboard`` is the review's to make on a case the gate passes — a clean, fully-evidenced
      retail/SME low-risk file straight-throughs on the review's own judgement (KYC-011 zero manual
      touch). Where the gate blocks, the onboard is refused and the refusal recorded;
    * ``escalate`` always stands. Nothing overrides caution, so a review uneasy about a case no rule
      flagged always has somewhere to go;
    * ``reject`` does NOT stand on its own. Refusing a customer is an adverse action against them, not a
      cautious one — an automated decision with legal effect (GDPR Art. 22), and AMLR Art. 21 makes
      inability-to-complete-CDD a human judgement rather than an auto-refusal. A review that wants to
      reject makes the case to a human, who decides. Only ``statutory_block`` ends a case at ``fail``,
      because a confirmed designation leaves no discretion to exercise;
    * a conclusion that was reached but cannot be read goes to a human. Fail-closed: an unrecognised
      string never straight-throughs.

    ``proposal=None`` means this caller supplies no conclusion, and the gate's own outcome is the verdict
    (pass → clear). That is distinct from an unreadable conclusion: a path that reads the review's
    conclusion and finds it unusable has learned something and must escalate, whereas a path that never
    consults one has not.

    ``blocked_by_gate`` marks a conclusion the gate would not carry — an onboard it could not support, or
    a reject only a human may make. It never marks refused caution.
    """
    if gate.block_kind == "statutory":
        # AMLR forbids the relationship: nothing for a human to weigh, and no conclusion can carry it.
        return "fail", proposal in ("onboard", "escalate")

    if proposal is None:
        return ("review" if gate.result == "block" else "clear"), False

    proposal = proposal.strip()
    if proposal == "escalate":
        return "review", False
    if proposal == "reject":
        # The review's adverse case is put to a human rather than executed. Recorded as refused, so the
        # reviewer sees that the review wanted to reject and reads its reasons.
        return "review", True
    if proposal == "onboard":
        return ("clear", False) if gate.result == "pass" else ("review", True)
    # An unreadable conclusion cannot straight-through, and that is the gate's doing.
    return "review", True


def verdict_after_re_review(verdict: str, *, is_re_review: bool) -> str:
    """The verdict that stands once a human has already sent this case back for more evidence.

    A reviewer who asks for more evidence has said, in words the machine cannot fully read, that the file is
    not yet good enough to onboard. The agent then runs again — but whether it did the SPECIFIC thing the
    reviewer doubted is not a machine-checkable fact: the reviewer's request is free text. So the second pass
    passing the deterministic gate does not prove the doubt was answered.

    The rule, therefore: a re-review may make a case MORE cautious, never less. A ``clear`` on a case a human
    sent back is turned into a ``review`` and returned to that person, who decides. ``review`` and ``fail``
    are already at-least-as-cautious, so they stand. This costs one more human click on a re-review that
    genuinely resolved everything — a small price for never auto-clearing on the strength of a request nobody
    confirmed was met. It only ever applies AFTER a human is already in the loop, so it removes no
    straight-through processing.
    """
    if is_re_review and verdict == "clear":
        return "review"
    return verdict
