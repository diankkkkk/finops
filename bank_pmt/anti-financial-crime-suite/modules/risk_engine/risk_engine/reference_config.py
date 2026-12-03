"""Load the versioned methodology the scorer needs — the factor library and the controls-quality
baseline — pinning the exact version in force (rule 6: pin from data, never derive from timestamps).

Reads the current-state views the data model generates (``v_risk_factors_current``,
``v_controls_quality_current``). Fails loud if config is absent: a missing factor library or
controls baseline means the accelerator's setup step (``afc_data_model_seed_reference``) has not run, and scoring
must not proceed against no methodology.
"""
from __future__ import annotations

from agent_framework.schema import fq

from dataclasses import dataclass
from decimal import Decimal


_SEGMENTS = ("retail_sme", "wealth", "corporate")


@dataclass(frozen=True)
class LoadedConfig:
    # segment -> [(factor_category, factor_name, factor_weight)]  (KYC-010 segment-aware)
    factors_by_segment: dict[str, list[tuple[str, str, Decimal]]]
    # segment -> {factor_category -> inter-category weight}
    category_weights_by_segment: dict[str, dict[str, Decimal]]
    risk_factors_version: str
    risk_category_weights_version: str
    controls_quality: Decimal
    controls_quality_version: str
    controls_quality_components: tuple[tuple[str, Decimal, Decimal], ...]


def load_config(spark, catalog: str) -> LoadedConfig:
    """Load the current PER-SEGMENT risk-factor weights + controls-quality baseline for ``catalog``.

    Raises if config is unpopulated or a segment is missing (fail-closed — see module docstring).
    """
    factor_rows = spark.sql(
        f"SELECT segment, factor_category, factor_name, factor_weight, risk_factors_version "
        f"FROM {fq(catalog, 'reference', 'v_risk_factors_current')}"
    ).collect()
    if not factor_rows:
        raise RuntimeError(
            f"No current risk-factor config in {fq(catalog, 'reference', 'v_risk_factors_current')} — "
            f"run the afc_data_model_seed_reference job before scoring"
        )
    versions = {r["risk_factors_version"] for r in factor_rows}
    if len(versions) != 1:
        raise RuntimeError(
            f"Ambiguous current risk-factor config: {len(versions)} versions marked current "
            f"({sorted(versions)}) — exactly one must have effective_to IS NULL"
        )
    risk_factors_version = next(iter(versions))
    factors_by_segment: dict[str, list[tuple[str, str, Decimal]]] = {s: [] for s in _SEGMENTS}
    for r in factor_rows:
        seg = r["segment"]
        if seg not in factors_by_segment:
            raise RuntimeError(f"risk_factors has an unknown segment {seg!r} — expected {_SEGMENTS}")
        factors_by_segment[seg].append(
            (r["factor_category"], r["factor_name"], Decimal(str(r["factor_weight"]))))
    missing = [s for s, f in factors_by_segment.items() if not f]
    if missing:
        raise RuntimeError(
            f"risk_factors config missing factor rows for segment(s) {missing} at version "
            f"{risk_factors_version} — run afc_data_model_seed_reference")

    # inter-category weights for the SAME methodology version (they share the risk_factors header)
    cat_rows = spark.sql(
        f"SELECT segment, factor_category, category_weight, risk_category_weights_version "
        f"FROM {fq(catalog, 'reference', 'risk_category_weights')} "
        f"WHERE risk_factors_version = '{risk_factors_version}'"
    ).collect()
    required_cats = {"customer", "product", "channel", "geography"}
    category_weights_by_segment: dict[str, dict[str, Decimal]] = {}
    for seg in _SEGMENTS:
        seg_rows = [r for r in cat_rows if r["segment"] == seg]
        if {r["factor_category"] for r in seg_rows} != required_cats:
            raise RuntimeError(
                f"Inter-category weights in {fq(catalog, 'reference', 'risk_category_weights')} do not cover "
                f"exactly {sorted(required_cats)} for segment {seg!r} at version "
                f"{risk_factors_version} — run afc_data_model_seed_reference")
        category_weights_by_segment[seg] = {
            r["factor_category"]: Decimal(str(r["category_weight"])) for r in seg_rows}
    # Pin the shared METHODOLOGY version (factor + category weights are published as ONE version, per
    # the contract), NOT a per-row PK — the risk_category_weights_version PK column is a row id
    # (RCW-<segment>-<category>), unique per row, and would pin an arbitrary segment/category on the
    # score. The reproducible thing a score pins is the methodology version the whole tree shares.
    cat_weights_version = risk_factors_version

    cq_rows = spark.sql(
        f"SELECT controls_quality_version, controls_quality_score "
        f"FROM {fq(catalog, 'reference', 'v_controls_quality_current')}"
    ).collect()
    if not cq_rows:
        raise RuntimeError(
            f"No current controls-quality baseline in "
            f"{fq(catalog, 'reference', 'v_controls_quality_current')} — run afc_data_model_seed_reference before scoring"
        )
    if len(cq_rows) != 1:
        raise RuntimeError(
            f"Ambiguous controls-quality config: {len(cq_rows)} current versions — exactly one "
            f"must have effective_to IS NULL"
        )
    controls_version = cq_rows[0]["controls_quality_version"]
    component_rows = spark.sql(
        f"SELECT control_domain, control_domain_score, control_domain_weight "
        f"FROM {fq(catalog, 'reference', 'controls_quality_components')} "
        f"WHERE controls_quality_version = '{controls_version}' ORDER BY control_domain"
    ).collect()
    required_domains = {
        "governance", "cdd_policies", "transaction_monitoring",
        "suspicious_activity_reporting", "record_keeping", "staff_training", "internal_audit",
    }
    if {row["control_domain"] for row in component_rows} != required_domains:
        raise RuntimeError(
            f"Controls-quality version {controls_version} must contain exactly seven governed domains")
    components = tuple(
        (row["control_domain"], Decimal(str(row["control_domain_score"])),
         Decimal(str(row["control_domain_weight"])))
        for row in component_rows
    )
    weight_total = sum((weight for _, _, weight in components), Decimal("0"))
    if weight_total != Decimal("1.0000"):
        raise RuntimeError(f"Controls-quality weights sum to {weight_total}, expected 1.0000")
    calculated_controls = sum((score * weight for _, score, weight in components), Decimal("0"))
    calculated_controls = calculated_controls.quantize(Decimal("0.01"))
    stored_controls = Decimal(str(cq_rows[0]["controls_quality_score"]))
    if calculated_controls != stored_controls:
        raise RuntimeError(
            f"Controls-quality composite {stored_controls} does not match components {calculated_controls}")

    return LoadedConfig(
        factors_by_segment=factors_by_segment,
        category_weights_by_segment=category_weights_by_segment,
        risk_factors_version=risk_factors_version,
        risk_category_weights_version=cat_weights_version,
        controls_quality=calculated_controls,
        controls_quality_version=controls_version,
        controls_quality_components=components,
    )
