"""The conversational agent's tool registry — UC functions + the few non-UC agent tools.

Two kinds of tool sit behind the chat agent:

* **UC functions** (screening + enrichment) — the KYC-owned tools registered by
  ``notebooks/setup.py`` into ``{catalog}.{kyc_schema}``, bound here via ``UCFunctionToolkit``. They
  read the effective-dated list/reference tables and the module's own gold ownership tables. They are
  KYC's screening and enrichment tools.
* **Non-UC agent tools** (this module) — the ones that don't fit a pure SQL function:
  - ``score_risk`` — calls the ``afc-risk-engine`` endpoint with a feature vector assembled from the
    conversation (KYC reads the tier, never computes it), NO master-data lookup so a brand-new walk-in is scorable;
  - ``assess_wealth_narrative_depth`` — the one model-judged requirement, wealth lane (fail-closed);
  - ``ownership_analysis`` — pure structural analysis of an ownership chain (no I/O);
  - ``parse_id_document`` / ``extract_proof_of_address`` / ``extract_source_of_wealth`` — read the
    ``gold.documents`` row for the document the customer UPLOADED this session (via
    ``POST /api/kyc/documents``); a clean identity parse records a real
    ``customer_identity_verifications`` row (``verification_source='document_ai'``, score from the
    parse confidence) — this is identity verification against an independent source (AMLR Art. 22).

UC is required: a silent fallback to local-only tools would mean the agent runs without
sanctions_check etc. and the user sees broken behaviour with no error. Fail loudly instead.
"""
from __future__ import annotations

import json
import logging
import os
from typing import Annotated

from langchain_core.tools import tool
from langgraph.prebuilt import InjectedState

from agent_framework.schema import fq, physical_table
from agent_framework.warehouses import get_configured_warehouse_id
from kyc.core.ownership_analysis import analyse_ownership_chain
from kyc.risk_engine_client import assemble_risk_features_live, score_via_endpoint

logger = logging.getLogger(__name__)

# A judging call makes its own call to the model, so it needs its own retry budget — a cohort of
# concurrent reviews throttles the endpoint, and a throttled gate escalates a customer for a reason no
# reviewer can act on.
_GATE_MAX_RETRIES = 8


def reviewing_endpoint() -> str:
    """The model endpoint a review runs on — fail-loud, never empty.

    Each headless caller used to resolve this itself as ``COMPLIANCE or MODEL``, which yields ``None`` when
    neither is set and then hands ``ChatDatabricks(endpoint=None)`` to the agent. Every review in the cohort
    fails, and because every path fails CLOSED the run finishes SUCCESSFULLY reporting a book full of escalated
    customers with stated reasons — an infrastructure outage wearing the costume of diligence findings, which
    is the one failure shape these paths take deliberate trouble to avoid.

    Named once, and refuses to be empty: an unconfigured deployment stops before it reviews anybody.
    """
    endpoint = (os.environ.get("KYC_COMPLIANCE_ENDPOINT")
                or os.environ.get("KYC_MODEL_ENDPOINT") or "").strip()
    if not endpoint:
        raise RuntimeError(
            "no model endpoint is configured for the review — set KYC_COMPLIANCE_ENDPOINT (or "
            "KYC_MODEL_ENDPOINT). Continuing would review every case against no endpoint, and each one would "
            "escalate for an infrastructure reason that reads like a finding about the customer.")
    return endpoint

# The KYC UC functions the agent binds (registered by notebooks/setup.py). Names must match the
# CREATE FUNCTION statements in modules/kyc/functions/. score_risk/resolve_ubo/ownership_analysis
# are NOT here — they are the local tools below.
UC_FUNCTION_NAMES: list[str] = [
    "sanctions_check", "pep_screening", "enhanced_pep_screening", "check_fraud", "news_search",
    "check_sanctioned_country", "company_filings", "lookup_registry", "ownership_lookup",
]
# resolve_ubo is a local tool below (kyc.core.ubo_resolution), not a UC function — the agent and the
# batch share one resolution implementation. It consumes the edge set ownership_lookup returns.

@tool
def score_risk(country_code: str, state: Annotated[dict, InjectedState],
               segment: str = "retail_sme", pep_hit: bool = False,
               sanctions_hit: bool = False, adverse_media_count: int = 0,
               entity_name: str = "", is_company: bool = False,
               has_nominees: bool = False, has_indirect_control: bool = False,
               beneficial_owner_count: int = 0) -> dict:
    """Get the customer's AMLA risk tier from the AFC Risk Engine and return it as the risk_rating.

    KYC does NOT compute risk. Call this ONCE as the final step before deciding, AFTER you have run
    screening. Build the arguments from what THIS conversation established — do not look the customer
    up in any database (a new customer is not in the master data yet):
      - ``country_code``: the customer's residence country as an ISO 3166-1 alpha-2 code (e.g. NL, FR,
        DE) — infer it from the address/nationality they gave;
      - ``segment``: retail_sme | wealth | corporate;
      - ``pep_hit`` / ``sanctions_hit``: True if YOUR pep_screening / sanctions_check returned a match
        this conversation, else False;
      - ``adverse_media_count``: how many adverse-media articles news_search returned (0 if none);
      - ``entity_name``: the company name for a corporate customer, else "".
    For a CORPORATE customer, ALSO pass the ownership facts you resolved (these feed the Risk Engine's
    ownership-opacity factors — send the RAW facts, the engine does the weighting):
      - ``is_company``: True for a business/corporate account;
      - ``has_nominees``: True if any owner is a nominee/proxy/front;
      - ``has_indirect_control``: True if any owner controls through an intermediate company/layer;
      - ``beneficial_owner_count``: how many beneficial owners you identified.

    Returns the risk ``band`` (low | medium | substantial | high) AND the numeric residual score the
    band derives from — ``{"risk_band", "risk_score", "residual_risk", "inherent_risk",
    "controls_quality", "source"}``. The band drives the CDD decision; the number + decomposition are
    carried for audit/explainability (the Agent Ledger records this tool result). If the country can't
    be resolved to a risk tier or the endpoint errors, returns ``risk_band="unknown"`` — fail-closed,
    treat as needing escalation, never a silent low.
    """
    from databricks.sdk import WorkspaceClient

    catalog = os.environ.get("CATALOG", "")
    endpoint = os.environ.get("KYC_RISK_ENDPOINT", "afc-risk-engine")
    warehouse_id = get_configured_warehouse_id()
    ws = WorkspaceClient()
    # the id minted for this session (a passthrough label for the endpoint, never a scoring feature).
    customer_id = (state.get("customer_id", "") or "").strip() if isinstance(state, dict) else ""

    # Assemble the vector from CONVERSATION facts — country → reference tier (works for anyone),
    # plus the screening outcomes the agent already gathered. NO silver.customers read. Ownership
    # facts are sent RAW (entity-only) — the Risk Engine weights them; KYC never does risk math.
    vector = assemble_risk_features_live(
        segment=segment, country_code=country_code, catalog=catalog, warehouse_id=warehouse_id,
        customer_id=customer_id, pep_hit=bool(pep_hit), sanctions_hit=bool(sanctions_hit),
        adverse_media_count=int(adverse_media_count or 0),
        is_legal_entity=bool(is_company), has_nominees=bool(has_nominees),
        has_indirect_control=bool(has_indirect_control), bo_count=int(beneficial_owner_count or 0),
        workspace_client=ws)
    attempted = (country_code or "").strip().upper()
    if vector is None:
        logger.info("score_risk: country %r did not resolve to a risk tier — unknown", country_code)
        return {"risk_band": "unknown", "scored_country_code": attempted,
                "note": "country risk tier unresolved — escalate, do not onboard"}

    pred = score_via_endpoint(vector, endpoint=endpoint, workspace_client=ws)
    if pred is None:
        logger.warning("score_risk: endpoint '%s' returned no prediction — unknown", endpoint)
        return {"risk_band": "unknown", "scored_country_code": attempted,
                "error": "risk endpoint returned no classification"}
    tier = pred.get("risk_classification")
    # Echo the country the tier was actually scored against. The tier turns on it, so it is part of the
    # evidence for the tier rather than an input that can be forgotten — and the gate confirms it against
    # the country the customer's own documents state before letting the tier authorise anything.
    out = {"risk_band": tier, "source": endpoint,
           "scored_country_code": (country_code or "").strip().upper()}
    # Carry the numeric residual score + AMLA decomposition alongside the band:
    # the band decides, the number is the auditable evidence. Omit any the endpoint didn't return.
    for key in ("risk_score", "residual_risk", "inherent_risk", "controls_quality", "score_completeness"):
        if pred.get(key) is not None:
            out[key] = pred[key]
    logger.info("score_risk(%s/%s) -> tier=%s score=%s (endpoint)",
                country_code, segment, tier, out.get("risk_score"))
    return out


def _judge_text(content) -> str:
    """Plain text from a judge response. Extended-thinking models (Sonnet/Opus) return a JSON array
    of blocks (reasoning + a text block carrying the verdict), possibly with text after the ']'. Keep
    the text blocks and any trailing text (dropping reasoning) so the verdict JSON is parseable."""
    def _from_blocks(blocks) -> str:
        return " ".join(
            b.get("text", "") for b in blocks
            if isinstance(b, dict)
            and b.get("type") not in ("reasoning", "thinking", "redacted_thinking")
            and b.get("text"))

    if isinstance(content, list):
        return _from_blocks(content).strip()
    if isinstance(content, str):
        s = content.lstrip()
        if s.startswith("[") and ('"summary_text"' in s or '"reasoning"' in s or '"thinking"' in s):
            try:
                blocks, end = json.JSONDecoder().raw_decode(s)
            except (json.JSONDecodeError, ValueError):
                return content
            trailing = s[end:].strip()
            block_text = _from_blocks(blocks) if isinstance(blocks, list) else ""
            return f"{block_text} {trailing}".strip()
        return content
    return str(content)


def _transcript(state) -> str:
    """The conversation so far, as the judging prompts read it — the last 40 turns, clipped per message."""
    msgs = state.get("messages", []) if isinstance(state, dict) else []
    lines = []
    for m in msgs:
        role = getattr(m, "type", "") or ""
        content = getattr(m, "content", None)
        if role in ("human", "ai", "tool") and isinstance(content, str) and content.strip():
            lines.append(f"{role}: {content[:600]}")
    return "\n".join(lines[-40:])


def _judge(policy: str, transcript: str, *, required_field: str) -> dict:
    """One judging call, returning the parsed JSON verdict. Raises on anything unusable.

    Retries a throttled endpoint: a judgement is its own call to the model, so without retries a busy
    endpoint would escalate a customer for an infrastructure reason — an escalation a reviewer can do
    nothing with. The CALLER decides what an exception means, and every caller here fails closed.
    """
    from databricks_langchain import ChatDatabricks
    from langchain_core.messages import HumanMessage, SystemMessage

    llm = ChatDatabricks(endpoint=reviewing_endpoint(), max_retries=_GATE_MAX_RETRIES)
    resp = llm.invoke([
        SystemMessage(content=policy),
        HumanMessage(content=(f"CONVERSATION:\n{transcript}\n\n"
                              "Return the judgement as a single JSON object only.")),
    ])
    import re as _re
    match = _re.search(r"\{.*\}", _judge_text(resp.content), _re.DOTALL)
    if not match:
        raise ValueError("the judge returned no parseable verdict")
    verdict = json.loads(match.group(0))
    if not isinstance(verdict, dict) or required_field not in verdict:
        raise ValueError(f"the verdict is missing the {required_field!r} field")
    return verdict


_WEALTH_DEPTH_POLICY = """\
You judge ONE question about a wealth-lane customer file: was the SOURCE OF WEALTH established in depth?

In depth means the file explains HOW the capital was accumulated, with specifics a reviewer could check —
the activity or event that produced it, over what period, and figures or named counterparties where the
customer gave them. "Business income", "savings", "an inheritance" alone are labels, not explanations.

Judge ONLY this. Identity, screening, the risk tier and ownership are checked separately and are none of
your concern here; never mention them. Return ONLY a JSON object:
{"sufficient": true|false, "reason": "<one sentence naming what the file does or does not explain>"}
"""


@tool
def assess_wealth_narrative_depth(state: Annotated[dict, InjectedState]) -> str:
    """Judge whether this WEALTH customer's source of wealth is established in depth (AMLR Arts. 34-41).

    Wealth lane only — do not call it for retail/SME or corporate. Everything else the lane requires
    (identity, address, the screening battery, the risk tier) is checked from your tool results and needs
    no call. Returns ``{"sufficient": bool, "reason": str}``. Call it after you have asked about source of
    wealth and read any source-of-wealth document.
    """
    # Fail CLOSED: an unassessable narrative is NOT a sufficient one. The requirement stays unmet and the
    # case escalates, which is the only safe reading of "we could not tell".
    try:
        verdict = _judge(_WEALTH_DEPTH_POLICY, _transcript(state), required_field="sufficient")
        verdict["sufficient"] = bool(verdict["sufficient"])
    except Exception as exc:  # fail CLOSED and LOUD
        logger.error("assess_wealth_narrative_depth failed — FAILING CLOSED (escalate): %s",
                     exc, exc_info=True)
        verdict = {"sufficient": False,
                   "reason": "the source-of-wealth narrative could not be assessed — escalated for a "
                             "human to judge",
                   "error": str(exc)[:200]}

    logger.info("assess_wealth_narrative_depth -> sufficient=%s (%s)",
                verdict.get("sufficient"), verdict.get("reason"))
    return json.dumps(verdict)


@tool
def ownership_analysis(findings: str) -> dict:
    """Analyse an ownership chain for structural risk (depth, opacity, UBO status, nominee/trust
    layers, high-risk jurisdictions). Accepts a JSON string (list of ownership-layer dicts) and
    returns per-layer assessments plus aggregated risk flags, an opacity score, and a complexity
    score. Pure — no data access; feed it what ownership_lookup / resolve_ubo returned."""
    return analyse_ownership_chain(findings)


@tool
def resolve_ubo(ownership_chain: str) -> dict:
    """Resolve the ULTIMATE beneficial owner(s) of a legal entity from its ownership chain — the
    natural persons who own or control it (AMLR Arts. 22(2), 51-53). Pure, no data access: feed it the
    JSON edge list `ownership_lookup` returned for the entity.

    Feed it the rows `ownership_lookup` returned, unchanged — either that tool's own field names
    (parent_party_name / parent_party_type / child_party_name) or the equivalent
    owner_name / owner_type / owns_name are accepted. Each edge also carries ownership_percentage and,
    where they apply, control_via_other_means (AMLR Art. 53) and is_nominee. The owned side of a direct
    edge is the entity itself.

    Walks the chain, multiplying stakes down each path, and returns natural-person UBOs by ownership
    (effective stake >= the configured threshold), by control (AMLR Art. 53), or — when the chain resolves
    to people but none qualify — the senior managing official (AMLR Art. 22(2) fallback). ubo_resolved=false
    (circular / nominee — no natural person reachable) is a HARD BLOCKER: escalate to a specialist."""
    from decimal import Decimal
    from kyc.core.policy import beneficial_owner_threshold
    from kyc.core.ubo_resolution import OwnershipEdge, resolve_beneficial_ownership

    try:
        rows = json.loads(ownership_chain) if isinstance(ownership_chain, str) else ownership_chain
    except (json.JSONDecodeError, TypeError):
        rows = []
    if isinstance(rows, dict):
        rows = [rows]
    rows = [r for r in (rows or []) if isinstance(r, dict)]

    # The edges arrive from ownership_lookup, which names the two ends of an edge after the REGISTRY
    # (parent/child party) while resolution names them after the RELATION (owner/owned). Both spellings
    # are read here so the chain survives the hop: a party read under a name this tool does not know is a
    # party with no name, and a nameless party on both ends of an edge is a self-loop — which resolution
    # correctly reports as circular ownership, inventing a finding about a chain that has no cycle.
    def field(row, *names):
        for n in names:
            v = row.get(n)
            if v is not None and str(v).strip():
                return str(v).strip()
        return None

    # An edge whose owning party cannot be named establishes nothing, and dropping it silently would make
    # a partially-read chain look complete. Fail loud instead: the caller sees the chain was unreadable.
    unnamed = [i for i, r in enumerate(rows) if not field(r, "owner_name", "parent_party_name")]
    if unnamed:
        return {"ubo_resolved": False, "identified_ubos": [], "resolution_basis": None, "ubos": [],
                "unresolved_reason": f"{len(unnamed)} ownership edge(s) name no owning party, so the "
                                     f"chain cannot be walked — the ownership data is unreadable, "
                                     f"not necessarily concealed"}
    # the entity is the owned side that is never itself an owner (the root of the chain).
    owners = {field(r, "owner_name", "parent_party_name") for r in rows}
    owned = [field(r, "owns_name", "child_party_name") for r in rows]
    entity = next((o for o in owned if o and o not in owners), (owned[0] if owned else "ENTITY"))
    edges = []
    for r in rows:
        owner = field(r, "owner_name", "parent_party_name")
        pct = r.get("ownership_percentage", r.get("pct"))
        edges.append(OwnershipEdge(
            owner_ref=owner, owner_name=owner,
            owner_type=(field(r, "owner_type", "parent_party_type") or "legal_entity"),
            owns_ref=(field(r, "owns_name", "child_party_name") or entity),
            pct=(Decimal(str(pct)) if pct is not None else None),
            control_via_other_means=bool(r.get("control_via_other_means", False)),
            is_nominee=bool(r.get("is_nominee", False)),
        ))
    res = resolve_beneficial_ownership(edges, entity, threshold=beneficial_owner_threshold())
    return {
        "ubo_resolved": res.ubo_resolved,
        "identified_ubos": [u.name for u in res.ubos],
        "resolution_basis": res.resolution_basis,
        "ubos": [{"name": u.name, "basis": u.basis, "effective_pct": (float(u.effective_pct) if u.effective_pct is not None else None),
                  "control_type": u.control_type} for u in res.ubos],
        "unresolved_reason": res.unresolved_reason,
    }


# ── document parse tools — read the document the customer UPLOADED this session ──────────────────
# The customer uploads via POST /api/kyc/documents (see app/documents.py); that endpoint stores +
# parses the file and writes a gold.documents row keyed to the session's customer_id, then the next
# onboarding-step carries the uploaded_document_id in state. These tools read the parsed row for THIS
# customer (state.customer_id) — never a name/seed lookup — and return the extracted fields + quality
# so the agent can check them against what the customer declared. A poor/unreadable parse is the
# signal to ask for a re-upload; the document's own quality decides, not scaffolding.
_DOC_TYPE_GROUPS = {
    "parse_id_document": ("passport", "national_id", "residence_permit", "corporate_registry"),
    "extract_proof_of_address": ("utility_bill",),
    "extract_source_of_wealth": ("source_of_wealth", "edd_evidence"),
}


def _read_latest_document(customer_id: str, doc_types: tuple[str, ...]) -> dict | None:
    """Latest gold.documents row for this customer among the given types.

    ``documents`` is append-only, so a customer accumulates versions across a relationship's life — the
    passport captured at onboarding, then its renewal. This returns the most recent of the requested types
    WITH its age, because a perpetual review's question is whether the document is still CURRENT, not
    merely whether one exists: a clean parse of an expired passport proves identity as of years ago.
    """
    from agent_framework.sql import result_columns, safe_identifier

    if not customer_id:
        return None
    cat = safe_identifier(os.environ.get("CATALOG", ""), what="catalog")
    placeholders = ", ".join(f":t{i}" for i in range(len(doc_types)))
    params = [{"name": "cid", "value": customer_id, "type": "STRING"}]
    params += [{"name": f"t{i}", "value": t, "type": "STRING"} for i, t in enumerate(doc_types)]
    try:
        cols, rows = result_columns(
            f"SELECT document_id, document_type, CAST(parsed_fields AS STRING) AS parsed_fields, "
            f"extraction_quality, CAST(uploaded_at AS DATE) AS captured_on, "
            f"datediff(current_date(), CAST(uploaded_at AS DATE)) AS age_days, "
            f"count(*) OVER () AS versions_on_file "
            f"FROM {fq(cat, 'gold', 'documents')} "
            f"WHERE customer_id = :cid AND document_type IN ({placeholders}) "
            f"ORDER BY uploaded_at DESC LIMIT 1",
            warehouse_id=get_configured_warehouse_id(), parameters=params)
    except Exception as exc:  # noqa: BLE001
        logger.warning("_read_latest_document failed for %s: %s", customer_id, exc)
        return None
    return dict(zip(cols, rows[0])) if rows else None


def _make_doc_tool(name: str, human: str):
    doc_types = _DOC_TYPE_GROUPS[name]

    @tool(name)
    def _tool(state: Annotated[dict, InjectedState]) -> str:
        """Read and return the fields extracted from this customer's {human}. In a live conversation call
        it AFTER the customer has uploaded (you'll be told a document arrived); for a customer already on
        the book it returns the most recent one on file.
        Returns the parsed fields + an extraction_quality: if 'poor'/'unreadable', the scan was too
        unclear — ask for a clearer photo where there is someone to ask, and do NOT treat the document as
        proof. If 'good', check the parsed name / date of birth / nationality against what you were told
        before treating identity as verified.
        Also returns captured_on, age_days, and versions_on_file. A document is proof AS OF the date it was
        captured: an old one may have expired since, so for a customer under re-review judge whether it is
        still current and report a stale or expired document as a gap even when the parse was clean."""
        from agent_framework.document_parsing import summarise_fields

        customer_id = (state.get("customer_id", "") or "").strip() if isinstance(state, dict) else ""
        row = _read_latest_document(customer_id, doc_types)
        if not row:
            return json.dumps({"status": "no_document",
                               "message": f"No {human} is on file for this customer — identity is not "
                                          f"established from a document."})
        quality = row.get("extraction_quality") or "unreadable"
        parsed = row.get("parsed_fields")
        elements = []
        if parsed:
            try:
                doc = json.loads(parsed)
                elements = (doc.get("document") or {}).get("elements") or []
            except (json.JSONDecodeError, TypeError):
                elements = []
        # Identity documents: a GOOD parse IS the identity-verification event (AMLR Art. 22 — verified
        # against a reliable document). Record it now as verification_source='document_ai' with a score
        # from the parse confidence — this is what replaces the batch's fabricated 'verified'. A
        # poor/unreadable identity scan records NOTHING (the agent asks for a re-upload; only a real
        # clean parse yields a verification row). Non-identity docs (address/SoW) don't write here.
        if name == "parse_id_document" and quality == "good":
            _record_identity_verification(customer_id, row.get("document_id"),
                                          row.get("document_type"), elements)
        return json.dumps({
            "status": "parsed",
            "document_id": row.get("document_id"),
            "document_type": row.get("document_type"),
            "extraction_quality": quality,
            # the document proves identity AS OF this date — a re-review has to judge whether that still
            # holds, so the age travels with the parse rather than being inferred from its absence
            "captured_on": str(row.get("captured_on") or ""),
            "age_days": row.get("age_days"),
            "versions_on_file": row.get("versions_on_file"),
            "fields": summarise_fields(elements) if elements else "",
        })

    _tool.__doc__ = (_tool.__doc__ or "").format(human=human)
    return _tool


def _record_identity_verification(customer_id: str, document_id: str, document_type: str,
                                  elements: list) -> None:
    """Write a customer_identity_verifications row from a clean identity-document parse (fail-loud is
    swallowed to a warning — the agent still verified; a persist hiccup must not break the chat, but
    it is logged at ERROR for follow-up, never silently)."""
    try:
        from kyc.persist_live import write_identity_verification_live
        confs = [e.get("confidence") for e in elements
                 if isinstance(e, dict) and isinstance(e.get("confidence"), (int, float))
                 and (e.get("content") or "").strip()]
        score = round(sum(confs) / len(confs), 4) if confs else None
        write_identity_verification_live(
            catalog=os.environ.get("CATALOG", ""), warehouse_id=get_configured_warehouse_id(),
            customer_id=customer_id, document_id=document_id or "",
            document_type=document_type or "passport", outcome="verified",
            verification_score=score)
        logger.info("identity verification recorded for %s (document_ai, score=%.4f)", customer_id, score or 0)
    except Exception:  # noqa: BLE001
        logger.error("FAILED to write identity_verification for %s (document %s)",
                     customer_id, document_id, exc_info=True)


parse_id_document = _make_doc_tool("parse_id_document", "identity document (passport / national ID)")
extract_proof_of_address = _make_doc_tool("extract_proof_of_address", "proof of address (utility bill)")
extract_source_of_wealth = _make_doc_tool("extract_source_of_wealth", "source-of-wealth document")


# The local (non-UC) tools, keyed by the name the LLM calls.
_LOCAL_TOOLS = {
    "score_risk": score_risk,
    # The headless path checks the enumerable requirements from its own tool results and calls the
    # assessment only for the wealth lane's one qualitative ask. The live path still runs the whole-policy
    # LLM gate until it is clamped the same way, so both are registered.
    "assess_wealth_narrative_depth": assess_wealth_narrative_depth,
    "ownership_analysis": ownership_analysis,
    "resolve_ubo": resolve_ubo,
    "parse_id_document": parse_id_document,
    "extract_proof_of_address": extract_proof_of_address,
    "extract_source_of_wealth": extract_source_of_wealth,
}


def build_tool_registry(catalog: str | None = None, kyc_schema: str | None = None) -> dict[str, object]:
    """Build the agent's tool registry: the KYC UC functions + the local tools.

    UC is required — a silent fallback to local-only tools would run the agent without screening.
    Fail loudly if the catalog/schema or warehouse can't be resolved.
    """
    catalog = catalog or os.environ.get("CATALOG", "")
    kyc_schema = kyc_schema or os.environ.get("KYC_SCHEMA", "gold")
    if not catalog:
        raise RuntimeError("UC catalog not configured — set CATALOG.")
    warehouse_id = get_configured_warehouse_id()

    registry: dict[str, object] = dict(_LOCAL_TOOLS)

    from databricks_langchain import UCFunctionToolkit

    fq_names = [fq(catalog, kyc_schema, fn) for fn in UC_FUNCTION_NAMES]
    logger.info("Loading KYC UC function tools: %s", fq_names)
    toolkit = UCFunctionToolkit(function_names=fq_names, warehouse_id=warehouse_id)
    # In single mode the physical function carries the schema prefix (gold_sanctions_check), so the
    # UCFunctionToolkit tool name ends in that prefixed form. The agent addresses tools by their
    # logical name (sanctions_check), so key the registry by logical name, mapping back from the
    # physical short name. In multi mode physical == logical and this map is the identity.
    physical_to_logical = {physical_table(kyc_schema, fn): fn for fn in UC_FUNCTION_NAMES}
    for uc_tool in toolkit.tools:
        raw = uc_tool.name
        short = raw.rsplit("__", 1)[-1] if "__" in raw else (raw.rsplit(".", 1)[-1] if "." in raw else raw)
        logical = physical_to_logical.get(short, short)
        registry[logical] = uc_tool
        logger.info("Registered KYC UC tool: %s -> %s", raw, logical)

    return registry


TOOL_REGISTRY: dict[str, object] = {}


def init_tools(catalog: str | None = None, kyc_schema: str | None = None) -> dict[str, object]:
    """Initialise the global TOOL_REGISTRY (mutated in place so importers see the update)."""
    TOOL_REGISTRY.clear()
    TOOL_REGISTRY.update(build_tool_registry(catalog, kyc_schema))
    return TOOL_REGISTRY
