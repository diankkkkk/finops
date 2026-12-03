"""Which of a segment's mandatory requirements the review actually established — deterministic.

Pure predicates over the review's own tool results (AMLR Art. 20 / KYC-013): the screening battery ran,
an identity document was parsed, an address was proved, the entity's ownership resolved, the risk tier is
known. Every one of these is a row or a tool result, so none of them needs a judgement — asking a model
to restate them is how the three paragraphs of anti-drift instruction in ``REQUIRED_EVIDENCE_POLICY``
came to exist ("never invent a requirement", "never manufacture additional concerns").

One requirement in the policy has no column behind it: whether a wealth customer's source of wealth was
established *in depth, with specifics*. That is genuinely qualitative and stays model-assessed, in
``agent.tools.assess_wealth_narrative_depth``. It belongs to the wealth lane, and wealth never
straight-throughs (KYC-012), so no model judgement is a necessary condition on a straight-through path —
the invariant that keeps STP rule-authorised.

No I/O, no model, no Spark: the caller passes the messages, this reads the tool results in them.
"""
from __future__ import annotations

import json
import logging
import re
from typing import Any

logger = logging.getLogger(__name__)

# Line 1 of an ICAO 9303 machine-readable zone: the document code (P for a passport, I/A/C for the
# TD1/TD2 card formats a residence permit or national ID uses), the 3-letter ISSUING STATE, then the name
# field — SURNAME, '<<', given names, padded with '<' filler. Anchored to the start of a line, so this is
# a fixed-offset read of a standard rather than a search for three capitals in prose: unanchored it
# matches the word PASSPORT ('P','A', code 'SSP').
_MRZ_LINE1 = re.compile(r"^([PIAC])[A-Z<]([A-Z<]{3})([A-Z<]{6,})", re.MULTILINE)

# ISO 3166-1 alpha-3 → alpha-2 for every EU/EEA state plus the non-EEA states in
# reference.v_country_risk_current. A code absent here yields no country, which the gate treats as
# unconfirmed and routes to a human — so a gap here does not clear anybody, but it does deny straight-
# through processing to every holder of that passport. The EU/EEA set is therefore complete by
# construction rather than added to as cases appear.
_ALPHA3_TO_ALPHA2 = {
    # EU 27
    "AUT": "AT", "BEL": "BE", "BGR": "BG", "HRV": "HR", "CYP": "CY", "CZE": "CZ", "DNK": "DK",
    "EST": "EE", "FIN": "FI", "FRA": "FR", "DEU": "DE", "GRC": "GR", "HUN": "HU", "IRL": "IE",
    "ITA": "IT", "LVA": "LV", "LTU": "LT", "LUX": "LU", "MLT": "MT", "NLD": "NL", "POL": "PL",
    "PRT": "PT", "ROU": "RO", "SVK": "SK", "SVN": "SI", "ESP": "ES", "SWE": "SE",
    # EEA + Switzerland + UK
    "ISL": "IS", "LIE": "LI", "NOR": "NO", "CHE": "CH", "GBR": "GB",
    # elsewhere
    "USA": "US", "CAN": "CA", "AUS": "AU", "NZL": "NZ", "JPN": "JP", "SGP": "SG", "ARE": "AE",
    "BRA": "BR", "IND": "IN", "MEX": "MX", "ZAF": "ZA", "VNM": "VN", "PHL": "PH", "NGA": "NG",
    "TUR": "TR", "PAN": "PA", "SYR": "SY", "PRK": "KP", "IRN": "IR", "MMR": "MM", "RUS": "RU",
    "BLR": "BY", "UKR": "UA", "CHN": "CN", "HKG": "HK", "PAK": "PK", "AFG": "AF", "IRQ": "IQ",
    "LBN": "LB", "LBY": "LY", "SOM": "SO", "SSD": "SS", "SDN": "SD", "YEM": "YE", "ZWE": "ZW",
}
# Germany prints 'D<<' rather than 'DEU' — the one ICAO issuing-state code that is not the alpha-3.
_MRZ_STATE_ALIASES = {"D<<": "DEU"}

# How each mandatory screen reads in a reviewer's reason line, keyed by the ``list_type`` the check RECORDS
# — the vocabulary of the screens themselves and of ``policy.MANDATORY_SCREEN_TYPES``, so the battery is
# named once and this only supplies wording. A type absent here still blocks, under its own name.
_SCREEN_LABELS = {
    "sanctions": "sanctions",
    "pep": "PEP",
    "adverse_media": "adverse media",
    "watchlist": "fraud",
    "country": "sanctioned-country",
}
# Enhanced checks a lane or a finding makes mandatory (AMLR Arts. 34-41).
_ENHANCED_PEP_TOOL = "enhanced_pep_screening"
_IDENTITY_TOOL = "parse_id_document"
_ADDRESS_TOOL = "extract_proof_of_address"
_REGISTRY_TOOL = "lookup_registry"
_UBO_TOOL = "resolve_ubo"
_RISK_TOOL = "score_risk"
_WEALTH_DEPTH_TOOL = "assess_wealth_narrative_depth"

# An identity parse this good or better establishes identity; anything else is a gap the review reports.
_GOOD_PARSE = "good"


def _short_name(raw: str) -> str:
    return str(raw or "").rsplit("__", 1)[-1]


def _message_kind(m: Any) -> str:
    """The message's role, under either LangChain spelling (``type``, else the class name)."""
    return str(getattr(m, "type", None) or m.__class__.__name__)


# What the review itself produced: the model's own turns, and the results of the tools it called.
_TOOL_MESSAGE_KINDS = ("tool", "ToolMessage")
_AGENT_MESSAGE_KINDS = ("ai", "AIMessage", *_TOOL_MESSAGE_KINDS)


def agent_authored(messages: list[Any]) -> list[Any]:
    """Only the messages the REVIEW produced — the model's own turns and its tool results.

    What a review established has to be read from what the review did, never from what the applicant
    typed. An applicant controls their side of the transcript completely, so a reader that scans every
    message reads the applicant's words as a finding: text shaped like one of the structured blocks the
    model emits gets treated as the model having emitted it. That makes any transcript reader an input
    the subject of the diligence can write.

    Filtering by author is the general defence and belongs to the reading rather than to any one block:
    a reader that can only see the review's own output cannot be fed by the applicant, whatever the
    block looks like and however many blocks are added later. Human turns are dropped, and so is any
    message whose author cannot be established (fail-closed — unattributable is not the review).
    """
    return [m for m in (messages or []) if _message_kind(m) in _AGENT_MESSAGE_KINDS]


def tool_arguments(messages: list[Any]) -> dict[str, dict]:
    """The arguments each tool was CALLED with: ``{short tool name: args}``, last call per tool.

    Every reader beside this one reads what a tool ANSWERED. This reads what it was ASKED — which is the
    only place the subject of a check appears. Without it, "the screen ran" is establishable and "the screen
    ran on this customer" is not, and the two are indistinguishable in the answer: a screen of the wrong name
    returns the same empty result as a screen of a clean one.

    Last call per tool wins, matching how the result readers dedupe, so an argument and the answer read back
    for the same tool describe the same call. Use :func:`tool_argument_calls` where EVERY call matters —
    a tool performed once per beneficial owner has as many subjects as it has calls.
    """
    out: dict[str, dict] = {}
    for name, args in tool_argument_calls(messages):
        out[name] = args
    return out


def tool_argument_calls(messages: list[Any]) -> list[tuple[str, dict]]:
    """Every ``(short tool name, arguments)`` the review called, in order, nothing collapsed.

    A screening tool is performed once per SUBJECT — a corporate file screens the applicant, the company,
    each beneficial owner and each intermediate entity through the same ``sanctions_check``. Keeping only
    the last call would leave every subject but one unexamined, and which one survives is whatever order
    the model happened to emit.
    """
    calls: list[tuple[str, dict]] = []
    for m in messages or []:
        for call in (getattr(m, "tool_calls", None) or []):
            name = _short_name((call or {}).get("name") or "")
            args = (call or {}).get("args")
            if name and isinstance(args, dict):
                calls.append((name, args))
    return calls


def _tool_results(messages: list[Any]) -> dict[str, dict]:
    """The LAST successful result per tool, parsed. A re-run supersedes an earlier attempt.

    A result that is not JSON, or that carries an ``error``, is NOT recorded — the requirement it would
    have satisfied stays unmet (fail-closed: a failed check never reads as a passed one).
    """
    out: dict[str, dict] = {}
    for m in messages:
        if _message_kind(m) not in _TOOL_MESSAGE_KINDS:
            continue
        name = _short_name(getattr(m, "name", "") or "")
        content = getattr(m, "content", "")
        if not name or not isinstance(content, str) or not content.strip():
            continue
        try:
            payload = json.loads(content)
        except (json.JSONDecodeError, ValueError):
            continue
        if isinstance(payload, list):
            payload = {"items": payload}
        if not isinstance(payload, dict) or payload.get("error"):
            continue
        out[name] = payload
    return out


def identity_from_messages(messages: list[Any]) -> tuple[bool, bool, bool]:
    """``(document_present, verified, address_verified)`` from the review's own document parses.

    A GOOD parse of an identity document IS the verification event (AMLR Art. 22 — verified against a
    reliable independent source); a poor or unreadable one establishes nothing. Address is read from its
    OWN tool, so an identity document can never stand in as proof of address — the defect that once made a
    clean verdict structurally impossible.
    """
    results = _tool_results(messages)
    idy, addr = results.get(_IDENTITY_TOOL), results.get(_ADDRESS_TOOL)

    def _good(r: dict | None) -> bool:
        return bool(r) and r.get("extraction_quality") == _GOOD_PARSE and r.get("status") != "no_document"

    # A tool that returned no_document did run, but found nothing on file — which is "no document", not
    # "not looked at". Either way the parse establishes nothing.
    present = bool(idy) and idy.get("status") != "no_document"
    return present, _good(idy), _good(addr)


def ubo_from_messages(messages: list[Any]) -> tuple[bool | None, str | None]:
    """``(ubo_resolved, unresolved_reason)`` from the review's ``resolve_ubo`` result.

    ``None`` when the tool never ran — absent, not clean. The gate treats an unresolved chain on a legal
    entity as a hard blocker, and an absent one as an unmet requirement.
    """
    ubo = _tool_results(messages).get(_UBO_TOOL)
    if not ubo:
        return None, None
    resolved = bool(ubo.get("ubo_resolved"))
    return resolved, (None if resolved else (ubo.get("unresolved_reason")
                                             or "no natural person reachable"))


def country_from_documents(messages: list[Any]) -> str | None:
    """The customer's country as the DOCUMENTS state it — ISO 3166-1 alpha-2, or ``None``.

    The risk tier that gates straight-through processing turns on the country, and the country reaching the
    Risk Engine is an argument the agent fills in from the address it read. That makes a model judgement a
    necessary condition on an automated approval, which is precisely what the invariant forbids: a
    mis-read address produces a low tier for a customer who does not live in a low-risk country, and the
    gate cannot catch it because the gate only ever sees the finished tier.

    Re-derived here from the machine-readable zone, whose issuing-state code sits at a fixed offset of a
    published standard. ``None`` when no zone could be read — the caller treats an unconfirmable country as
    a blocker rather than trusting the value it was handed.
    """
    mrz = _mrz_from_documents(messages)
    return mrz[0] if mrz else None


def name_from_documents(messages: list[Any]) -> str | None:
    """The customer's name as the DOCUMENT states it — ``SURNAME GIVEN NAMES``, or ``None``.

    The name is the SUBJECT of every screen. Sanctions, PEP, adverse-media and fraud all answer "is there
    anything against this name", and the name they answer about is one the review typed in. A name that is
    close but not right returns nothing found, and nothing found is indistinguishable from nothing there —
    so a designated person is cleared by a misspelling, and the gate cannot see it, because the gate only
    ever sees the empty result.

    Read from the same machine-readable zone as the country, for the same reason: the name field sits at a
    fixed offset of a standard, so it is not a re-reading of the same prose the agent read. ``None`` when no
    zone could be read, which the caller treats as unconfirmed.
    """
    mrz = _mrz_from_documents(messages)
    return mrz[1] if mrz else None


def _mrz_from_documents(messages: list[Any]) -> tuple[str, str] | None:
    """``(alpha-2 issuing state, name)`` from the identity parse's machine-readable zone, or ``None``.

    Both facts come from ONE read of one zone, so they cannot describe different documents — reading them
    separately would allow a country from a decoy line and a name from the real one.

    Only a GOOD parse confirms anything. A poor or unreadable scan may still yield characters in the shape
    of a zone, and reading those as a confirmation would let the quality of the parse and the trust placed
    in it come apart. That an unverified identity blocks the case anyway is not a reason to weaken this:
    each check has to hold on its own, or changing another one silently reopens this one.
    """
    idy = _tool_results(messages).get(_IDENTITY_TOOL)
    if not idy or idy.get("extraction_quality") != _GOOD_PARSE or idy.get("status") == "no_document":
        return None
    return _read_mrz(str(idy.get("fields") or ""))


def _read_mrz(text: str) -> tuple[str, str] | None:
    """``(alpha-2, name)`` from an ICAO 9303 zone in ``text``, or ``None`` when it is not unambiguous.

    Every line of the shape is a candidate, and the read succeeds only when exactly ONE resolves to a known
    issuing state. Taking the first match instead would let anything PRINTED on the document decide the
    answer: ``fields`` is a dump of the readable text, so a sticker or an overlay bearing a second zone-like
    line above the real one would supply both the country and the name — the applicant choosing what they
    are checked against, which is the whole defect this exists to close.

    Two resolvable lines therefore yield ``None``, not the first: a document bearing two zones has not
    established which one describes its holder, and an unconfirmable subject blocks. Same for none.
    """
    seen: set[tuple[str, str]] = set()
    for m in _MRZ_LINE1.finditer(re.sub(r"[ \t]", "", text)):
        code = m.group(2).upper()
        alpha2 = _ALPHA3_TO_ALPHA2.get(_MRZ_STATE_ALIASES.get(code, code))
        if alpha2:
            seen.add((alpha2, _name_from_mrz_field(m.group(3))))
    if len(seen) != 1:
        if len(seen) > 1:
            logger.warning("MRZ read found %d different issuing states/names in one document — "
                           "nothing confirmed (fail-closed)", len(seen))
        return None
    return next(iter(seen))


def _name_from_mrz_field(field: str) -> str:
    """The MRZ name field as readable text: ``SURNAME<<GIVEN<NAMES<<<`` → ``SURNAME GIVEN NAMES``."""
    return " ".join(field.replace("<", " ").split())


# Which tools are performed ON a subject, and which of their arguments names it. A tool listed here is one
# whose answer means nothing without knowing who it was about; a tool absent from here answers a question
# with no subject to get wrong (a wealth-narrative assessment reads the conversation it was given).
#
# Adding a subject-bearing tool means adding it here, and forgetting to means its subject goes unconfirmed —
# which the gate reports as an unconfirmed subject rather than passing silently, because the case then
# carries a subject with no confirmation rather than no subject at all.
_SUBJECT_ARGUMENTS: dict[str, tuple[str, str]] = {
    # tool          → (argument naming the subject, which independently-established value confirms it)
    "sanctions_check": ("search_name", "name"),
    "pep_screening": ("search_name", "name"),
    "enhanced_pep_screening": ("search_name", "name"),
    "news_search": ("search_name", "name"),
    "check_fraud": ("search_name", "name"),
    "check_sanctioned_country": ("search_country", "country"),
    "score_risk": ("country_code", "country"),
}

# A tool may be performed on more than one subject; these are the additional ones.
_EXTRA_SUBJECT_ARGUMENTS: dict[str, tuple[tuple[str, str], ...]] = {
    # The lane the risk was SCORED under, beside the lane the applicant asked for. The applicant chooses
    # their product, so a declared lane is legitimate evidence — but the gate applies the lane rules of the
    # DECLARED lane while the Risk Engine weights the SCORED one, and nothing reconciled them. A wealth
    # applicant scored as retail gets a retail tier, and a retail-declared session scored as wealth gets
    # retail's straight-through eligibility on a tier built for wealth. Either way the two halves of the
    # decision describe different customers.
    #
    # How many beneficial owners the tier was scored against, beside how many the review actually
    # established. The Risk Engine weights ownership opacity from this count, so a corporate scored against
    # a smaller structure than the one on file gets a tier calibrated to a simpler company than the
    # applicant declared — and nothing else notices, because the count is a number the model typed and
    # every other reader takes the declared owners from the ownership block.
    "score_risk": (("segment", "segment"), ("beneficial_owner_count", "owner_count")),
}

# How each subject reads in a reviewer's reason line.
_SUBJECT_LABELS = {"name": "the name that was checked", "country": "the country that was checked",
                   "segment": "the segment the risk was scored under",
                   "owner_count": "the number of beneficial owners the risk was scored against"}

# What a tool was performed on when its subject argument was OMITTED — the value the tool itself then used.
# An omitted argument is not an unreadable subject: the call ran on the default, so that is what the check was
# performed on. Only subjects with a meaningful default appear here; a name or a country has none, and their
# omission stays unreadable and blocks. Without this, a retail walk-in — who has no ownership and whose
# ``score_risk`` call carries no count — read as a case with an unconfirmable subject, blocking every
# straight-through approval on an argument that could not apply to them.
_SUBJECT_DEFAULTS = {"owner_count": "0"}


def confirm_subjects(messages: list[Any], *, name: str | None = None, country: str | None = None,
                     segment: str | None = None, owner_count: int | None = None) -> tuple[Any, ...]:
    """What every check was performed ON, beside the same value established independently.

    One :class:`SubjectConfirmation` per (tool, subject kind), carrying EVERY value that tool was called
    with — so the gate can ask the question that actually protects the customer: was the independently
    established subject among those checked? A check performed on a subject nobody can confirm, or a review
    that never checked the customer it claims to have cleared, blocks. This is the general form of the
    invariant: no value the review chose may be a necessary condition on an automated approval, for ANY
    check rather than one field at a time.

    A check is performed once per PARTY, and a corporate file has many: the applicant, the company, each
    beneficial owner, each intermediate entity. Every one of those calls is legitimate diligence, so they
    ride along as ``also_checked`` rather than each having to agree with the applicant — reading them as
    wrong subjects reported a correctly screened beneficial owner as a mismatch, and denied automation to
    the files that examined the most.

    ``name`` / ``country`` override where the confirming value comes from. At a first onboarding there is
    nothing on record, so both default to the identity document's machine-readable zone. At a review of an
    existing customer the record IS the independent source, and the caller passes it — the confirmation is
    the same rule either way, only the thing it confirms against differs by what exists.

    ``segment`` is the lane the applicant ASKED for, which the caller always knows: a customer chooses their
    own product, so a declared lane is legitimate evidence rather than a model judgement. It is confirmed
    because the gate applies the declared lane's rules while the Risk Engine weights whatever lane it was
    handed, and nothing else notices when those differ.

    ``owner_count`` is how many beneficial owners the review ESTABLISHED — the declared block's owners at a
    first onboarding, the ownership on record at a re-review. The Risk Engine weights ownership opacity from
    the count the model typed into ``score_risk``, so scoring a six-owner structure as a five-owner one
    yields a tier calibrated to a simpler company than the file holds. ``0`` for an individual, which is the
    truth about them and matches the argument's own default, so they agree without a special case; ``None``
    means nobody established a count, which blocks like any unconfirmable subject.

    A tool that never ran contributes no subject: there is no check to be wrong about. A tool that ran with
    no readable subject argument contributes one with nothing asserted, which the gate blocks — a check
    whose subject cannot be read is not one anybody can rely on.
    """
    from kyc.core.schemas import SubjectConfirmation

    confirmed_values = {"name": name if name is not None else name_from_documents(messages),
                        "country": country if country is not None else country_from_documents(messages),
                        "segment": segment,
                        "owner_count": None if owner_count is None else str(int(owner_count))}
    calls = tool_argument_calls(messages)
    results = _tool_results(messages)
    pairs = [(t, a, k) for t, (a, k) in _SUBJECT_ARGUMENTS.items()]
    pairs += [(t, a, k) for t, extra in _EXTRA_SUBJECT_ARGUMENTS.items() for a, k in extra]
    subjects = []
    for tool, arg, kind in sorted(pairs):
        called = [args for name_, args in calls if name_ == tool]
        if not called and tool not in results:
            continue                            # the check never ran; nothing was checked wrongly
        # Deduplicated in call order: the same party screened twice is one subject, and repeating it would
        # make a reason line list the same name several times.
        asserted: list[str] = []
        for args in called:
            v = args.get(arg, _SUBJECT_DEFAULTS.get(kind))
            if v is not None and str(v) not in asserted:
                asserted.append(str(v))
        subjects.append(SubjectConfirmation(
            label=_SUBJECT_LABELS[kind],
            asserted=asserted[0] if asserted else None,
            also_checked=tuple(asserted[1:]),
            confirmed=confirmed_values[kind],
            describes=tool.replace("_", " ")))
    return tuple(subjects)


def wealth_depth_from_messages(messages: list[Any]) -> bool | None:
    """Whether the source-of-wealth narrative was judged sufficient, read back from the assessment.

    ``None`` means it was never assessed — distinct from assessed-and-insufficient, because the wealth lane
    treats an unassessed narrative as an unmet requirement rather than a failed one (fail-closed). An
    unparseable result is also None: nothing was established.
    """
    v = _tool_results(messages).get(_WEALTH_DEPTH_TOOL)
    return None if v is None else bool(v.get("sufficient"))


def check_required_evidence(messages: list[Any], *, segment: str, customer_type: str,
                            wealth_narrative_sufficient: bool | None = None,
                            declared_owner_count: int = 0) -> tuple[bool, list[str]]:
    """``(all_present, missing)`` for the segment's mandatory requirements.

    ``missing`` names each unmet requirement in the words a reviewer needs, and is empty exactly when
    ``all_present`` is True. ``wealth_narrative_sufficient`` carries the one model-assessed requirement:
    None means it was not assessed, which on the wealth lane is itself a gap (fail-closed).

    ``declared_owner_count`` is how many beneficial owners the applicant NAMED. A new entity has no
    ownership chain on record for the registry walk to read, so on a first onboarding that count is the only
    way ownership can be established at all — and reporting "ownership was not resolved" for an applicant
    who named every owner tells a reviewer the opposite of what happened. It never clears the case by
    itself: corporate always goes to a human (KYC-012), who sees that the basis was a declaration.
    """
    results = _tool_results(messages)
    missing: list[str] = []

    # ── identity + address (AMLR Arts. 22/23) ─────────────────────────────────
    idy = results.get(_IDENTITY_TOOL)
    if not idy:
        missing.append("identity document not read")
    elif idy.get("extraction_quality") != _GOOD_PARSE or idy.get("status") == "no_document":
        missing.append("identity document did not establish identity "
                       f"(extraction_quality={idy.get('extraction_quality') or idy.get('status')!r})")
    addr = results.get(_ADDRESS_TOOL)
    if not addr:
        missing.append("proof of address not read")
    elif addr.get("extraction_quality") != _GOOD_PARSE or addr.get("status") == "no_document":
        missing.append("proof of address did not establish the address "
                       f"(extraction_quality={addr.get('extraction_quality') or addr.get('status')!r})")

    # ── the mandatory screening battery (AMLR Art. 20) ────────────────────────
    # Read from what each screen ESTABLISHED, not from whether its tool appears in the transcript. A tool
    # that ran and returned a body nobody could parse satisfies "the tool is present" while establishing
    # nothing, and reporting that as "screening did not run" tells a reviewer the opposite of what happened —
    # they go looking for a check that was never attempted instead of a result that could not be read.
    #
    # It is also the same set the gate judges (via ``screens_established``), so the requirement and the
    # verdict cannot disagree about whether a screen happened. The battery itself is named once, in
    # ``policy.MANDATORY_SCREEN_TYPES``; the enhanced PEP screen records the SAME ``pep`` type as the basic
    # one, so a wealth-lane review that screened more thoroughly satisfies it without a special case.
    from kyc.core.policy import MANDATORY_SCREEN_TYPES
    from kyc.extract_screens import extract_screens

    screens = extract_screens(messages)
    established = frozenset(s["list_type"] for s in screens if s.get("list_type"))
    for list_type in sorted(MANDATORY_SCREEN_TYPES - established):
        missing.append(f"{_SCREEN_LABELS.get(list_type, list_type)} screening did not establish a result")

    # ── the risk tier the depth is calibrated against ─────────────────────────
    if _RISK_TOOL not in results:
        missing.append("risk was not scored")

    # ── wealth lane: enhanced PEP + the source-of-wealth judgement ────────────
    if segment == "wealth":
        if _ENHANCED_PEP_TOOL not in results:
            missing.append("enhanced PEP screening did not run (wealth lane)")
        if wealth_narrative_sufficient is None:
            missing.append("source of wealth was not assessed")
        elif not wealth_narrative_sufficient:
            missing.append("source of wealth not established in depth")

    # ── corporate / legal entity: registry + resolved ownership ───────────────
    if segment == "corporate" or customer_type == "legal_entity":
        if _REGISTRY_TOOL not in results:
            missing.append("the entity was not verified in the registry")
        ubo = results.get(_UBO_TOOL)
        if ubo:
            # the registry walk ran, so its own answer settles it
            if not ubo.get("ubo_resolved"):
                missing.append("beneficial ownership unresolved "
                               f"({ubo.get('unresolved_reason') or 'no natural person reachable'})")
        elif not declared_owner_count:
            missing.append("beneficial ownership was not resolved")

    # A PEP hit makes enhanced screening mandatory whatever the lane (AMLR Arts. 34-41).
    #
    # Read from the screens established above, not from the raw tool result. A tool result is the UC envelope
    # (``format``/``value``) — asking it for a ``match_status`` yields None for every case, hit or not, so the
    # rule silently never fired.
    if _ENHANCED_PEP_TOOL not in results and segment != "wealth":
        if any(s["list_type"] == "pep" and s["match_status"] == "hit" for s in screens):
            missing.append("enhanced PEP screening did not run after a PEP hit")

    return (not missing), missing
