# KYC module — docs

Per-requirement implementation status (KYC-001..045) is the leading status column in the PRD,
[`docs/prd/AFC_Application_Suite_PRD.md`](../../../docs/prd/AFC_Application_Suite_PRD.md) §7.

| Doc | Status | What |
|---|---|---|
| [kyc-prd-gaps.md](kyc-prd-gaps.md) | proposed | Prioritized gap list — *what's* missing to close KYC-001..045. |
| [kyc-prd-gaps-execution.md](kyc-prd-gaps-execution.md) | proposed | The buildable *how* for the gaps above (contract edits + work). |
| [kyc-040-event-driven-design.md](kyc-040-event-driven-design.md) | implemented | The event-driven refresh: which change sources fire, how a cohort is derived, and the trigger→CDD split. |

Suite-wide decisions live in [`docs/decisions/`](../../../docs/decisions/); this folder is KYC-only.
