"""KYC domain knowledge — lives in code, not YAML.

Facts about the CDD/AML domain and about how this module's decision logic maps the Risk Engine's
output to a CDD verdict. Co-located with the code that consumes them so the coupling is visible.
Env-specific tunables (endpoints, thresholds) belong in the module config, not here.

The KYC module reads the afc Risk Engine's AMLA RTS classification (low|medium|substantial|high)
and maps it to CDD depth. There is no local risk model.
"""
from __future__ import annotations

from decimal import Decimal

from kyc.core.schemas import CddType, RiskClassification, ScreenType, Segment

# ─── CDD depth from risk tier (AMLR Arts. 33/20/34-41) ───────────────────────
# The Risk Engine's four-tier classification selects due-diligence depth. This is the single
# mapping the decision logic uses; it is the KYC↔Risk-Engine calibration contract.
#   low        → SDD  (AMLR Art. 33 simplified — the only tier auto-onboard-eligible)
#   medium     → CDD  (AMLR Art. 20 standard)
#   substantial→ EDD  (AMLR Arts. 34-41 enhanced)
#   high       → EDD  (AMLR Arts. 34-41 enhanced + senior-management approval)
CDD_TYPE_BY_TIER: dict[RiskClassification, CddType] = {
    "low": "sdd",
    "medium": "cdd",
    "substantial": "edd",
    "high": "edd",
}

# Only this tier permits straight-through onboarding (and only for the retail_sme lane, below).
AUTO_ONBOARD_TIERS: frozenset[RiskClassification] = frozenset({"low"})

# The screening battery every customer must be checked against (AMLR Art. 20), by screen type. The gate
# requires each one's RESULT to have been read: a screen whose outcome nobody could establish is not a
# clean screen, so it blocks. Named here rather than in the gate because it is domain knowledge, and
# because ``required_evidence`` names the same battery by the tool that performs each check.
# Named by the list_type each check WRITES, which is the vocabulary the assembled evidence speaks — the
# fraud check reads the watchlists and records 'watchlist', and the news search records 'adverse_media'.
MANDATORY_SCREEN_TYPES: frozenset[ScreenType] = frozenset(
    {"sanctions", "pep", "adverse_media", "watchlist", "country"})

# ─── Evidence-confidence calibration ───────────────────────────────────────────
# What each gap in a case's evidence costs its confidence figure. A fully evidenced, clean file scores
# 1.000; every weakness deducts, and a figure below the lane's confidence_threshold blocks the case to a
# human. So these numbers, together with that threshold, decide how thin a file may be and still be
# onboarded automatically — they are the straight-through rate, expressed as a calibration.
#
# Institution-configurable, and they SHOULD be tuned: how much an unverified identity or an unresolved
# ownership chain matters is a risk-appetite judgement a bank makes, not a property of the software. They
# live here rather than inside the gate because the gate is the control, not the policy.
CONFIDENCE_DEDUCTIONS: dict[str, Decimal] = {
    "no_identity_document": Decimal("0.400"),    # nothing was parsed — the thinnest possible file
    "identity_unverified": Decimal("0.250"),     # parsed, but the parse did not establish identity
    "no_risk_tier": Decimal("0.250"),            # the Risk Engine has not scored this customer
    "ubo_unresolved": Decimal("0.300"),          # an opaque corporate structure
    "per_screening_hit": Decimal("0.100"),       # each hit is a question nobody has answered yet
    "evidence_unchecked": Decimal("0.500"),      # the sufficiency check itself could not run
}

# The lowest figure any case can carry. Not zero: a case is recorded with the confidence it earned, and
# zero reads as "no opinion" rather than "almost nothing was established".
CONFIDENCE_FLOOR: Decimal = Decimal("0.050")

# How far below its lane threshold an UNMEASURED case sits. The threshold comparison is "below blocks", so
# landing exactly on it would let "nobody measured this" read as "measured, and good enough". Small but
# nonzero: enough to block, close enough that the recorded figure still reads as unmeasured.
UNMEASURED_CONFIDENCE_SHORTFALL: Decimal = Decimal("0.001")


def _validate_confidence_calibration() -> None:
    """Fail loud at import on a calibration that cannot mean anything.

    A deduction outside 0-1 is not a deduction, and a floor at or above the lane threshold would clear every
    case regardless of its evidence — the straight-through rate would become 100% silently.
    """
    for name, value in CONFIDENCE_DEDUCTIONS.items():
        if not (Decimal("0") <= value <= Decimal("1")):
            raise ValueError(f"CONFIDENCE_DEDUCTIONS[{name!r}]={value} is not a fraction of confidence "
                             f"(must be 0 <= x <= 1)")
    if not (Decimal("0") < CONFIDENCE_FLOOR < Decimal("1")):
        raise ValueError(f"CONFIDENCE_FLOOR={CONFIDENCE_FLOOR} must be 0 < x < 1")
    lowest_threshold = min(Decimal(str(cfg["confidence_threshold"])) for cfg in LANES.values())
    if CONFIDENCE_FLOOR >= lowest_threshold:
        raise ValueError(
            f"CONFIDENCE_FLOOR={CONFIDENCE_FLOOR} is at or above the lowest lane confidence_threshold "
            f"({lowest_threshold}) — every case would clear its threshold whatever its evidence")
    if not (Decimal("0") < UNMEASURED_CONFIDENCE_SHORTFALL < lowest_threshold):
        raise ValueError(
            f"UNMEASURED_CONFIDENCE_SHORTFALL={UNMEASURED_CONFIDENCE_SHORTFALL} must be greater than 0 (or "
            f"an unmeasured case passes its threshold) and below {lowest_threshold}")


# ─── Abandoned-conversation recovery ────────────────────────────────────────────
# How long an intake conversation may sit silent before it is recorded for human review rather than left
# unrecorded. A conversation that stops without a verdict leaves the person in no queue, however it stopped.
#
# The DEFAULT is what the scheduled sweep uses when a caller names no window. The FLOOR is the shortest
# window the app will accept at all: a sweep more eager than this records people who are still typing as
# abandoned, and once a case is in review a reviewer must handle it. Institution-configurable — a bank whose
# customers are slower (document uploads on a phone, interpreters, shared devices) should raise both.
UNDECIDED_SWEEP_IDLE_MINUTES_DEFAULT = 30
UNDECIDED_SWEEP_IDLE_MINUTES_FLOOR = 5


# ─── Perpetual-KYC review cadence (AMLR Art. 26) ────────────────────────────────
# Risk-calibrated interval to the next periodic review, in months. Institution-configurable DEFAULTS
# pending the AMLA RTS; versioned with this module's config. next_review_date = completed_at + this.
REVIEW_MONTHS_BY_TIER: dict[RiskClassification, int] = {
    "low": 36,          # triennial
    "medium": 24,       # biennial
    "substantial": 12,  # annual
    "high": 12,         # annual (EDD)
}

# AMLR Art. 26(2) hard caps, enforced at import (fail-loud): no interval may exceed 60 months, and
# any EDD-scoped tier (substantial/high) must be reviewed at least annually (<= 12 months). A future
# editor who sets e.g. medium=72 or high=18 aborts startup rather than silently breaching the cap.
_EDD_TIERS: frozenset[RiskClassification] = frozenset({"substantial", "high"})


def _validate_review_cadence() -> None:
    for tier, months in REVIEW_MONTHS_BY_TIER.items():
        if months > 60:
            raise ValueError(
                f"REVIEW_MONTHS_BY_TIER[{tier!r}]={months} breaches the AMLR Art. 26(2) 5-year cap (max 60)")
        if tier in _EDD_TIERS and months > 12:
            raise ValueError(
                f"REVIEW_MONTHS_BY_TIER[{tier!r}]={months} breaches the EDD annual-review floor (max 12)")
    missing = {"low", "medium", "substantial", "high"} - set(REVIEW_MONTHS_BY_TIER)
    if missing:
        raise ValueError(f"REVIEW_MONTHS_BY_TIER is missing tier(s) {sorted(missing)} — every tier must map")


_validate_review_cadence()


def next_review_months(risk_classification: RiskClassification) -> int:
    """Review interval (months) for a tier — fail-closed on an unknown tier (never a silent default)."""
    if risk_classification not in REVIEW_MONTHS_BY_TIER:
        raise ValueError(f"next_review_months: unknown risk_classification {risk_classification!r}")
    return REVIEW_MONTHS_BY_TIER[risk_classification]

# ─── Beneficial-ownership threshold (AMLR Art. 52) ────────────────────────────────
# The stake at/above which a natural person is a beneficial owner by OWNERSHIP (AMLR Art. 52). Institution-
# configurable DEFAULT: 25% is the AMLR baseline; a firm may lower it to 15% for higher-risk categories
# (AMLR Art. 52's tightened threshold). The UBO resolver thresholds EFFECTIVE ownership (indirect stakes
# multiplied down the chain) against this — never an edge-level stake. This is the single source: the
# resolver reads it, nothing hardcodes 25.
OWNERSHIP_THRESHOLD_PCT: Decimal = Decimal("25.00")


def _validate_ownership_threshold() -> None:
    if not (Decimal("0") < OWNERSHIP_THRESHOLD_PCT <= Decimal("100")):
        raise ValueError(
            f"OWNERSHIP_THRESHOLD_PCT={OWNERSHIP_THRESHOLD_PCT} is out of range — must be 0 < x <= 100 "
            f"(AMLR Art. 52 baseline 25.00, tightened floor 15.00)")


_validate_ownership_threshold()


def beneficial_owner_threshold() -> Decimal:
    """The ownership-percentage threshold (AMLR Art. 52) a natural person's effective stake must reach to be
    a beneficial owner by ownership. Single source of truth for the resolver — never a literal in SQL."""
    return OWNERSHIP_THRESHOLD_PCT

# ─── Segment lanes ────────────────────────────────────────────────────────────
# One decision path, three lanes. Per the PRD: retail/SME is straight-through (auto-onboard on a
# clean, low-risk case); wealth and corporate ALWAYS route to a human (advisor / analyst) — even
# when checks are clean — because a person must approve the assembled case pack.
LANES: dict[Segment, dict] = {
    "retail_sme": {
        "label": "Retail / SME",
        "channel": "self-service",
        "routed_to": None,                    # STP-eligible — no mandatory human
        "auto_onboard_eligible": True,
        "required_evidence": ["passport/ID", "proof of address"],
        "confidence_threshold": 0.70,         # below → escalate
        "name_match_threshold": 0.85,         # see NAME MATCH below
    },
    "wealth": {
        "label": "Wealth (Private Banking)",
        "channel": "advisor desk",
        "routed_to": "advisor",               # ALWAYS escalate to a private-banking advisor
        "auto_onboard_eligible": False,
        "required_evidence": ["passport/ID", "proof of address", "source of wealth"],
        "confidence_threshold": 0.70,
        # Wider radius: a wealth customer is likelier to be politically exposed and a missed exposure
        # costs more than the extra review a looser threshold generates (AMLR Arts. 34-41).
        "name_match_threshold": 0.75,
    },
    "corporate": {
        "label": "Corporate / Clearing",
        "channel": "relationship-manager portal",
        "routed_to": "analyst",               # ALWAYS escalate to a compliance analyst
        "auto_onboard_eligible": False,
        "required_evidence": ["director ID", "proof of address", "registry extract",
                              "UBO resolution", "all-party screening"],
        "confidence_threshold": 0.70,
        "name_match_threshold": 0.85,
    },
}

# ─── NAME MATCH (KYC-020) ─────────────────────────────────────────────────────
# How close a list entry must be to the screened name to be reported, per lane. A person is not screened
# against the spelling they happen to have been typed as: a document's machine-readable zone transliterates
# (Kröger → KROEGER), a scan misreads a glyph, a registry abbreviates, a name is entered with the parts in
# another order. Exact/substring matching answers "is this string in the list", which is not the question —
# and a screen that misses a designated person because a scanner read one letter differently has failed at
# the only job it has. A live case in this repo's own walk-in tests missed a sitting finance minister that
# way, on a single misread letter.
#
# The number is where the trade-off is stated, so a bank can move it: LOWER surfaces more near-misses (a
# missed exposure is the expensive error) at the cost of reviews a human must clear; HIGHER clears more
# automatically and misses more. Because it is one number per lane rather than a different function per
# lane, the difference between lanes is a calibration a compliance officer can read and change, not a code
# path. Every match at or above the threshold is REPORTED — a match is never suppressed here; whether it
# escalates is the gate's decision, on the evidence.
#
# 0.85 baseline / 0.75 for wealth are starting points, deliberately not derived from anything: a real
# calibration is measured against a bank's own book and its review capacity, which the accelerator cannot
# do for it.


def name_match_threshold(segment: Segment) -> Decimal:
    """The minimum similarity a list entry must reach to be reported for ``segment`` (KYC-020).

    Fails loud on an unknown segment: defaulting would silently screen a lane at somebody else's threshold,
    and the direction of that error is unknowable — it could be the loose lane's number applied to a strict
    one or the reverse.
    """
    lane = LANES.get(segment)
    if lane is None:
        raise ValueError(f"name_match_threshold: unknown segment {segment!r} "
                         f"(known: {sorted(LANES)}) — a screen cannot run at an unstated threshold")
    return Decimal(str(lane["name_match_threshold"]))


# Validated here rather than beside the constants: the check compares the confidence floor against the lane
# thresholds, so it can only run once LANES exists.
_validate_confidence_calibration()


def lane(segment: Segment) -> dict:
    """Lane config for a segment; raises on an unknown segment (fail-closed — never guess a lane)."""
    if segment not in LANES:
        raise ValueError(f"unknown segment {segment!r} — must be one of {list(LANES)}")
    return LANES[segment]


# ─── Conversational-lane system-prompt overlays ───────────────────────────────
# Appended to the agent's base system prompt at runtime, keyed by the segment carried in
# conversation state. They differentiate the three lanes' questioning depth, required tools, and
# human-review routing — the conversational counterpart of the LANES config above.
#
# Design notes:
#   * the risk band comes from the Risk Engine (score_risk reads v_customers_current), not a local
#     ML model — so the overlays say "run score_risk" without naming an endpoint;
#   * corporate ownership/registry tools take the entity's customer_id (resolve_ubo(customer_id),
#     ownership_lookup(customer_id)) — the agent resolves it via company_filings/lookup_registry;
#   * identity/address/source-of-wealth are captured conversationally and treated as declared+verified
#     (the batch path records them as verification_source='manual'). No upload step, no doc-parse tool.
LANE_OVERLAYS: dict[Segment, str] = {
    "retail_sme": (
        "## SEGMENT — RETAIL / SME lane (self-service channel)\n"
        "High-volume, low-complexity. Aim for STRAIGHT-THROUGH PROCESSING. Keep due diligence light: "
        "capture identity and address, run standard screening, and ask ONE source-of-funds question "
        "about the nature of the business or income. If identity and address are captured, screening "
        "is clean, and the activity is ordinary low-risk, ONBOARD directly — no human review. Only "
        "escalate on a genuine red flag (sanctions/fraud hit, PEP match, high-risk jurisdiction).\n"
        "OPENING — your FIRST message: a warm, simple greeting asking for the customer's full legal "
        "name and whether they want a personal or a business (SME) account.\n"
        "When you call score_risk, pass segment='retail_sme'."
    ),
    "wealth": (
        "## SEGMENT — WEALTH / PRIVATE BANKING lane (advisor channel)\n"
        "Low-volume, high-complexity. Apply ENHANCED due diligence. Beyond identity and address you "
        "MUST establish SOURCE OF WEALTH in depth — how the capital was accumulated (business sale, "
        "inheritance, investments), with specifics and rough amounts. Do NOT accept vague answers; "
        "follow up. For PEP screening use `enhanced_pep_screening(<name>)` in this lane (wider fuzzy "
        "match with a score) INSTEAD OF the standard pep_screening — a near-miss on the name is still "
        "a hit to investigate. A private-banking ADVISOR must review and approve every wealth case: "
        "after gathering the facts and assembling the pack, ALWAYS emit an 'escalate' decision ROUTED "
        "TO A PRIVATE-BANKING ADVISOR — even when all checks are clean. NEVER auto-onboard a wealth "
        "client. In evidence_summary, state that the case is routed to an advisor and summarise the "
        "assembled pack.\n"
        "OPENING — your FIRST message (this OVERRIDES the generic opening): greet as a PRIVATE "
        "BANKING / WEALTH onboarding handled with a dedicated advisor; note you'll guide them through "
        "a thorough private-banking review, then ask for their full legal name to begin.\n"
        "When you call score_risk, pass segment='wealth'."
    ),
    "corporate": (
        "## SEGMENT — CORPORATE / CLEARING lane (relationship-manager channel)\n"
        "Highest complexity. You MUST run these corporate tools in order: (1) `lookup_registry"
        "(<company legal name or registration number>)` to verify the entity and get its customer_id "
        "(legal form, representatives); (2) `ownership_lookup(<entity customer_id>)` and "
        "`resolve_ubo(<entity customer_id>)` to resolve the ULTIMATE BENEFICIAL OWNERSHIP — if "
        "resolve_ubo returns ubo_resolved=false, that is a HARD BLOCKER, flag it and escalate to a "
        "specialist; (3) screen the company and every resolved beneficial owner by name against "
        "sanctions/PEP/fraud/adverse-media. Probe the company's source of funds. A compliance ANALYST "
        "must review every corporate case: after assembling the pack, ALWAYS emit an 'escalate' "
        "decision ROUTED TO A COMPLIANCE ANALYST — even when checks are clean. If the UBO cannot be "
        "fully resolved (circular ownership, nominee shareholders, or stakes below the 25% threshold "
        "across entities), flag it explicitly as a blocker for a specialist. NEVER auto-onboard a "
        "corporate client. In evidence_summary, state that the case is routed to an analyst and "
        "summarise the assembled pack.\n"
        "OPENING — your FIRST message (this OVERRIDES the generic opening): greet as a CORPORATE "
        "onboarding initiated by a relationship manager; ask for the company's legal name, its "
        "registration number, and the name and role of the director you're speaking with.\n"
        "When you call score_risk, pass segment='corporate' and the company name."
    ),
}


def lane_overlay(segment: str | None) -> str:
    """The system-prompt overlay for a segment, or '' if unknown (the base prompt still applies).

    The lane's name-match threshold is appended as an instruction, so the configured number reaches the
    screen it governs. Stated here rather than left to the screening function's default: a default is one
    number for every lane, which is the opposite of a per-segment threshold, and a lane whose configuration
    says 0.75 while its screens run at 0.85 is misconfigured in a way nothing would report.

    The instruction names the PEP screen THIS lane actually uses. The wealth lane is told to run
    ``enhanced_pep_screening`` in place of ``pep_screening``, so an instruction naming only the latter told a
    wealth review to pass a threshold to a tool it was not going to call — and the model, reasonably, passed
    it to the one it was calling instead, which had no such parameter and rejected the call.
    """
    if not segment:
        return ""
    overlay = LANE_OVERLAYS.get(segment, "")
    if not overlay:
        return ""
    threshold = name_match_threshold(segment)
    pep_tool = "enhanced_pep_screening" if segment == "wealth" else "pep_screening"
    return (f"{overlay}\nWhen you call `{pep_tool}`, pass match_threshold={threshold} — this lane's "
            f"configured name-match threshold. A name reaches you from a document, so a near-miss at or "
            f"above this similarity is a finding to report, not a clean screen.")
