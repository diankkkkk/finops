"""Pure ultimate-beneficial-owner resolution (AMLR Arts. 22(2), 51-53).

Walks a legal entity's ownership graph to the natural persons who ultimately own or control it, and
decides — per the three AMLR limbs — who is a beneficial owner:

  * AMLR Art. 52 OWNERSHIP — a natural person whose EFFECTIVE stake (direct, or indirect with intermediate
    stakes MULTIPLIED down the chain) is at/above the configured threshold (25% default, 15% tightened).
  * AMLR Art. 53 CONTROL — a natural person who controls the entity by other means (voting/veto rights),
    regardless of stake.
  * AMLR Art. 22(2) SENIOR-MANAGING-OFFICIAL FALLBACK — when the chain resolves to natural persons but NONE
    qualify on ownership or control, the senior managing official IS the beneficial owner. Never a
    silent "unresolved": the law mandates a person here, so returning none would fail open.

"unresolved" is reserved for genuinely opaque structures — a circular holding, or a nominee terminal
with no disclosed natural person behind it — where resolution is a HARD BLOCKER for a specialist
(escalate). It is also returned, fail-loud, when a fallback is due but no senior managing official is
on record (we do not fabricate one).

No I/O — pure Python over an edge list (what ``ownership_lookup`` / ``ownership_structures`` return),
so the whole resolution path is unit-testable and both the batch and the agent tool are thin wrappers.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

_HUNDRED = Decimal("100")


@dataclass(frozen=True)
class OwnershipEdge:
    """One declared ownership edge: ``owner`` owns ``pct`` percent of ``owns`` (both source-registry
    refs). ``control_via_other_means`` marks an AMLR Art. 53 control edge. ``pct`` None = undisclosed stake
    (traversed for control/reachability, but contributes 0 to an effective-ownership stake)."""
    owner_ref: str
    owner_name: str
    owner_type: str                       # 'individual' | 'legal_entity'
    owns_ref: str
    pct: Decimal | None = None            # 0-100 on this edge
    control_via_other_means: bool = False
    is_nominee: bool = False              # owner is a nominee/proxy — obscures the true owner


@dataclass(frozen=True)
class Ubo:
    """A resolved beneficial owner (natural person) and the basis on which they qualify."""
    name: str
    party_ref: str
    basis: str                            # 'ownership' | 'control' | 'smo_fallback'
    effective_pct: Decimal | None         # aggregated effective stake (None when not stake-based)
    control_type: str                     # 'direct' | 'indirect'
    control_via_other_means: bool
    is_senior_managing_official: bool


@dataclass(frozen=True)
class UboResolution:
    """Outcome of resolving a legal entity's UBO."""
    ubo_resolved: bool
    ubos: tuple[Ubo, ...] = ()
    unresolved_reason: str | None = None
    resolution_basis: str | None = None   # 'ownership' | 'control' | 'smo_fallback' | 'mixed'


def _norm(pct: Decimal | None) -> Decimal:
    return pct if isinstance(pct, Decimal) else (Decimal(str(pct)) if pct is not None else Decimal("0"))


def resolve_beneficial_ownership(
    edges: list[OwnershipEdge],
    entity_ref: str,
    *,
    threshold: Decimal,
    smo_name: str | None = None,
    smo_ref: str | None = None,
) -> UboResolution:
    """Resolve ``entity_ref``'s beneficial owners from its ownership ``edges``.

    Walks every path from the entity up through its owners, multiplying stakes down each path, and
    aggregates each natural person's effective ownership across all paths. Then applies the AMLR Art. 52 /
    53 / 22(2) limbs (see module docstring). Deterministic; fail-loud on genuine opacity.
    """
    # owners_of[node] = edges whose owned side is `node` (i.e. who owns `node`)
    owners_of: dict[str, list[OwnershipEdge]] = {}
    for e in edges:
        owners_of.setdefault(e.owns_ref, []).append(e)

    # Per natural person: aggregated effective stake, whether they own the entity DIRECTLY (depth 1),
    # whether any edge to them carries AMLR Art. 53 control, and their display name.
    eff_pct: dict[str, Decimal] = {}
    direct: dict[str, bool] = {}
    control: dict[str, bool] = {}
    names: dict[str, str] = {}

    cycle_hit = False
    nominee_terminal = False

    def walk(node: str, acc_fraction: Decimal, path: frozenset[str], depth: int) -> None:
        nonlocal cycle_hit, nominee_terminal
        for e in owners_of.get(node, ()):
            if e.owner_ref in path:
                cycle_hit = True                      # revisiting a party on this path — circular
                continue
            edge_fraction = acc_fraction * (_norm(e.pct) / _HUNDRED)
            if e.owner_type == "individual":
                ref = e.owner_ref
                names[ref] = e.owner_name
                eff_pct[ref] = eff_pct.get(ref, Decimal("0")) + (edge_fraction * _HUNDRED)
                # direct = this natural person owns the ENTITY itself on this edge (depth 1)
                direct[ref] = direct.get(ref, False) or (depth == 0)
                control[ref] = control.get(ref, False) or e.control_via_other_means
            else:
                if e.is_nominee and not owners_of.get(e.owner_ref):
                    nominee_terminal = True            # nominee with nothing disclosed behind it
                walk(e.owner_ref, edge_fraction, path | {e.owner_ref}, depth + 1)

    walk(entity_ref, Decimal("1"), frozenset({entity_ref}), 0)

    # Classify each reached natural person against the ownership + control limbs.
    ownership_ubos: list[Ubo] = []
    control_ubos: list[Ubo] = []
    for ref, pct in eff_pct.items():
        pct = pct.quantize(Decimal("0.01"))
        ctrl_type = "direct" if direct.get(ref) else "indirect"
        if pct >= threshold:
            ownership_ubos.append(Ubo(names[ref], ref, "ownership", pct, ctrl_type,
                                      control.get(ref, False), False))
        elif control.get(ref, False):
            control_ubos.append(Ubo(names[ref], ref, "control", pct, ctrl_type, True, False))

    qualifying = ownership_ubos + control_ubos
    if qualifying:
        bases = {u.basis for u in qualifying}
        basis = bases.pop() if len(bases) == 1 else "mixed"
        return UboResolution(True, tuple(qualifying), resolution_basis=basis)

    # No natural person qualifies on ownership or control. If the structure is genuinely opaque, that
    # is a HARD BLOCKER — a specialist must resolve it (never a silent pass, never a fabricated UBO).
    if cycle_hit:
        return UboResolution(False, unresolved_reason="circular ownership prevents resolution to a natural person")
    if nominee_terminal:
        return UboResolution(False, unresolved_reason="nominee structure — the beneficial owner is obscured")
    if not eff_pct:
        return UboResolution(False, unresolved_reason="no natural person reachable in the ownership chain")

    # The chain resolved to natural persons but none met a limb → AMLR Art. 22(2) SMO fallback.
    if smo_name:
        smo = Ubo(smo_name, smo_ref or f"SMO-{entity_ref}", "smo_fallback", None, "direct", False, True)
        return UboResolution(True, (smo,), resolution_basis="smo_fallback")

    # Fallback is due but no senior managing official is on record — fail loud, do not invent one.
    return UboResolution(
        False,
        unresolved_reason="no ownership/control UBO and no senior managing official on record (AMLR Art. 22(2))",
    )
