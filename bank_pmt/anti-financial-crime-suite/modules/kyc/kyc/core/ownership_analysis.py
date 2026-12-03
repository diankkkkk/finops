"""Pure ownership-chain structural analysis.

Given a resolved ownership chain (what ``ownership_lookup`` / ``resolve_ubo`` returned), score its
structural risk: depth, opacity, UBO-identification status, nominee/trust layers, and high-risk
jurisdictions in the chain. No I/O — pure Python, so it is unit-testable and the agent's
``ownership_analysis`` tool is a thin wrapper over it.
"""
from __future__ import annotations

import json

# Jurisdiction risk bands — the corporate-ownership analogue of country_risk (kept local to the
# structural analysis; the authoritative country tier is the Risk Engine's reference.country_risk).
HIGH_RISK_JURISDICTIONS = {
    "bvi", "british virgin islands", "panama", "seychelles", "cayman islands", "marshall islands",
    "vanuatu", "samoa", "belize", "nevis", "anguilla",
}
MEDIUM_RISK_JURISDICTIONS = {
    "cyprus", "malta", "mauritius", "hong kong", "singapore", "luxembourg", "liechtenstein",
    "dubai", "uae", "united arab emirates", "bahrain",
}
LOW_RISK_JURISDICTIONS = {
    "united kingdom", "uk", "united states", "us", "usa", "germany", "france", "netherlands",
    "sweden", "norway", "denmark", "japan", "australia", "canada", "switzerland", "ireland",
    "finland", "austria", "belgium", "new zealand",
}


def _classify_jurisdiction(jurisdiction: str) -> str:
    """Return 'high', 'medium', 'low', or 'unknown' risk for a jurisdiction string."""
    j = (jurisdiction or "").strip().lower()
    if j in HIGH_RISK_JURISDICTIONS:
        return "high"
    if j in MEDIUM_RISK_JURISDICTIONS:
        return "medium"
    if j in LOW_RISK_JURISDICTIONS:
        return "low"
    return "unknown"


def analyse_ownership_chain(findings: str) -> dict:
    """Analyse an ownership chain for structural risk.

    ``findings`` is a JSON string (list of ownership-layer dicts) or free text. Returns per-layer
    assessments, aggregated risk flags, an opacity score (how concealed the true owner is) and a
    complexity score (structural breadth/depth), plus UBO-identification status.
    """
    try:
        layers = json.loads(findings) if isinstance(findings, str) else findings
    except (json.JSONDecodeError, TypeError):
        layers = []

    risk_flags: list[str] = []
    layer_assessments: list[dict] = []
    max_depth = 0
    ubo_found = False
    unverified_count = 0
    high_risk_jurisdictions_found: list[str] = []

    if not isinstance(layers, list):
        layers = [layers] if isinstance(layers, dict) else []

    free_text = findings if isinstance(findings, str) else ""
    if not layers and free_text:
        text = free_text.lower()
        if "offshore" in text:
            risk_flags.append("Offshore ownership indicators mentioned in narrative findings")
        if any(j in text for j in ("bvi", "british virgin islands", "cayman", "panama", "seychelles")):
            risk_flags.append("High-risk jurisdiction mentioned in ownership narrative")
        if "nominee" in text or "proxy" in text:
            risk_flags.append("Nominee/proxy structure referenced in ownership narrative")
        if "trust" in text:
            risk_flags.append("Trust structure referenced in ownership narrative")
        if "unverified" in text:
            risk_flags.append("Ownership verification gaps referenced in narrative")
        if "ubo" in text and any(k in text for k in ("unknown", "missing", "not identified")):
            risk_flags.append("Ultimate Beneficial Owner may not be fully identified")

    for layer in layers:
        if not isinstance(layer, dict):
            continue
        level = layer.get("level", 0)
        max_depth = max(max_depth, level)
        owner = layer.get("owner_name", "Unknown")
        jurisdiction = layer.get("owner_jurisdiction", "unknown")
        pct = layer.get("ownership_pct", 0)
        entity_type = layer.get("owner_entity_type", "unknown")
        verified = layer.get("verification_status", "unknown")
        ubo_id = layer.get("ubo_identified", None)
        risk_notes = layer.get("risk_notes", "")

        jur_risk = _classify_jurisdiction(jurisdiction)
        if jur_risk == "high":
            high_risk_jurisdictions_found.append(jurisdiction)
        if verified and str(verified).lower() in ("unverified", "pending"):
            unverified_count += 1
        if ubo_id is True:
            ubo_found = True

        nominee_detected = any(
            kw in (entity_type or "").lower() or kw in (owner or "").lower()
            for kw in ("nominee", "proxy", "agent")
        )
        trust_detected = "trust" in (entity_type or "").lower() or "trust" in (owner or "").lower()

        layer_assessments.append({
            "level": level, "owner": owner, "jurisdiction": jurisdiction,
            "jurisdiction_risk": jur_risk, "ownership_pct": pct, "entity_type": entity_type,
            "verification_status": verified, "nominee_structure": nominee_detected,
            "trust_structure": trust_detected, "risk_notes": risk_notes,
        })

    if max_depth >= 4:
        risk_flags.append(f"Deep ownership chain ({max_depth} layers) — increases opacity")
    if high_risk_jurisdictions_found:
        unique = sorted(set(high_risk_jurisdictions_found))
        risk_flags.append(f"High-risk jurisdictions in chain: {', '.join(unique)}")
    if unverified_count > 0:
        risk_flags.append(f"{unverified_count} ownership layer(s) not independently verified")
    if not ubo_found and layers:
        risk_flags.append("Ultimate Beneficial Owner (UBO) has NOT been identified at any level")
    if any(la["nominee_structure"] for la in layer_assessments):
        risk_flags.append("Nominee/proxy structure detected — true beneficial owner may be obscured")
    if any(la["trust_structure"] for la in layer_assessments):
        risk_flags.append("Trust structure in ownership chain — beneficiaries may not be fully disclosed")

    high_risk_layers = sum(1 for la in layer_assessments if la["jurisdiction_risk"] == "high")
    layer_count = len(layers)
    unverified_ratio = unverified_count / max(layer_count, 1)
    depth_factor = min(1.0, max_depth / 6.0)
    jurisdiction_factor = high_risk_layers / max(layer_count, 1)
    nominee_or_trust = any(
        la["nominee_structure"] or la["trust_structure"] for la in layer_assessments
    )
    ubo_hidden = bool(layers) and not ubo_found

    # Opacity — how concealed the true beneficial owner is. Weights sum to 1.0 so the raw score is
    # naturally in [0, 1].
    if layer_count == 0:
        opacity_raw = min(1.0, len(risk_flags) / 4.0)
    else:
        opacity_raw = (
            (0.35 * jurisdiction_factor)
            + (0.30 * unverified_ratio)
            + (0.20 * (1.0 if ubo_hidden else 0.0))
            + (0.15 * (1.0 if nominee_or_trust else 0.0))
        )
    opacity_score = round(min(1.0, opacity_raw), 2)

    # Complexity — the structural breadth/depth of the chain, independent of concealment.
    if layer_count == 0:
        complexity_raw = min(1.0, len(risk_flags) / 4.0)
    else:
        breadth_factor = min(1.0, layer_count / 6.0)
        complexity_raw = (
            (0.50 * depth_factor)
            + (0.30 * breadth_factor)
            + (0.20 * (1.0 if nominee_or_trust else 0.0))
        )
    complexity_score = round(min(1.0, complexity_raw), 2)

    return {
        "total_layers": layer_count,
        "max_depth": max_depth,
        "ubo_identified": ubo_found,
        "unverified_layers": unverified_count,
        "high_risk_jurisdiction_count": high_risk_layers,
        "opacity_score": opacity_score,
        "complexity_score": complexity_score,
        "risk_flags": risk_flags,
        "layer_assessments": layer_assessments,
    }
