# Spec — Persona-gated identity resolution (demo enhancement)

**Status:** proposal / spec only (not built). **Goal:** make the talk's "governed, role-based identity resolution — not de-anonymization" point *visible and live* in the app, using the persona switcher that already exists.

## The idea in one line
On-chain data is **pseudonymous** to everyone. Only an **authorized persona (AML officer)** can resolve `wallet → customer → KYC → history`. The **CFO/Treasury and Product** personas see the transaction (wallet, amount, rail, status) but the customer identity/KYC is **masked**, with a visible "resolution restricted — Unity Catalog governs this" affordance. Flip the persona on stage and identity appears/disappears — that *is* the governance story.

## Why it's worth doing
- Turns an abstract slide point ("governed identity resolution") into a **live, memorable demo moment**.
- Directly answers the privacy/de-anonymization objection (now in the prep doc) *by showing it*.
- Reuses the persona layer already shipped (`PersonaProvider`, `usePersona`, `PERSONAS`), so it's incremental.

## Where it shows in the app
1. **Transaction 360 → "Customer" card** (primary surface): the legal entity, risk rating, KYC, sanctions, 30-day history. This is the richest identity surface — mask it for non-authorized personas.
2. **Transaction 360 → "Wallet & account" card**: keep the wallet visible for all (it's pseudonymous, that's fine); the *account/counterparty* → mask for non-authorized.
3. **Payments table → `customer_name` column**: show for authorized; mask (e.g. "•••• — resolve as AML") for others.
4. *(Optional)* A one-line banner on those pages: "Identity resolution is governed by Unity Catalog. Viewing as **{role}** — {resolved | pseudonymous}."

AML pages already show full identity by design (the investigator context), so they need no change — which is the point.

## Authorized-to-resolve set
`RESOLVE_ROLES = ["aml"]` (start strict; optionally add a future "compliance"/"ops-exception" role). CFO, Product, Treasury → pseudonymous view.

## Implementation options (pick one)

### Option A — Frontend masking (recommended for the demo) · ~half day
- The active persona is already known client-side (`usePersona()`).
- Add a helper `canResolveIdentity(persona)` → `RESOLVE_ROLES.includes(persona)`.
- In `transaction360.tsx` / `payments.tsx`, wrap identity fields: if not authorized, render a **masked component** (lock icon + "Identity restricted — governed by Unity Catalog · resolve with the AML role") instead of the customer name / KYC / risk.
- Add the governance banner line.
- **Pros:** fast, no backend/data change, works with the existing persona toggle, great on-stage effect.
- **Cons / honesty:** it's *cosmetic* gating — the API still returns the identity fields to the browser. Fine for a demo, but say on stage "in production this is enforced in Unity Catalog, not the UI." Don't imply the UI toggle is real access control.

### Option B — Backend persona-scoped responses · ~+1 day
- Pass persona to the API (`?persona=` or a header); the FastAPI routes (`transaction360`, `payments`) **omit/mask** identity fields unless the persona is authorized.
- **Pros:** unauthorized UI never receives the PII — materially closer to real.
- **Cons:** persona is still *client-asserted* (not real auth), so it's "more honest but still illustrative." Touches `server/routes/transaction360.py` + `payments.py`.

### Option C — Real Unity Catalog enforcement · multi-day, not recommended for the demo
- Model two UC views or **column masks / row filters** keyed to a Databricks group; enforce per **viewer** identity.
- **Blocker:** the app runs as a **single service principal** (`c3a7c3b9-…`), so per-viewer UC enforcement needs **on-behalf-of (OBO) user auth** or per-role warehouses, and the demo personas are **UI toggles, not real Databricks principals**. Significant auth re-architecture.
- **Use this framing in the talk as "how it's real in prod," not as the demo mechanism.**

## Recommendation
**Ship Option A for Sibos**, with the explicit stage line: *"This is governed by Unity Catalog — in production, column masks and row filters tied to the viewer's role enforce it; here I'm simulating the roles with the persona switch."* If time allows, do **Option B** so PII isn't sent to the unauthorized view (a cleaner story for a technical room). Keep **Option C** as the verbal "production architecture" answer.

## Talk tie-in (the live beat)
1. On **Transaction 360**, start as **CFO** → Customer card shows *"Identity restricted — governed by Unity Catalog."* "As treasury, I see the money moved and reconciled — I do **not** need the customer's KYC."
2. Switch to **AML officer** → the same card resolves to Acme Manufacturing, LOW risk, KYC verified, history. "The investigator, and only the investigator, resolves identity — governed and audited."
3. Land it: *"Same platform, same data, governed access. We don't de-anonymize the chain — Unity Catalog decides who can resolve identity."*

## Effort & files (Option A)
- New: `canResolveIdentity()` in `lib/personas.ts` (or a small `lib/access.ts`); a `<Restricted/>` masked component in `components/td/primitives.tsx`.
- Edit: `routes/transaction360.tsx` (Customer + account/counterparty), `routes/payments.tsx` (`customer_name` cell), optional banner.
- No data or backend change (Option A). Rebuild + redeploy as usual.

## Risks / honest caveats
- The persona switcher is a **UI lens, not real RBAC** — never present Option A masking as enforced security; always attribute enforcement to Unity Catalog in production.
- Under Option A, PII is still in the API payload — for a fully honest technical demo, prefer Option B.
- Keep the masked copy accurate ("governed by Unity Catalog / resolve with AML role"), not "encrypted" or "anonymized."
