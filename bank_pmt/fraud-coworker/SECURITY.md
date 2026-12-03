# Security policy

the card false-decline demo defines governance boundaries for regulated, case-based agent workflows. Treat identity, isolation, evidence access, model routing, approvals, and reconstruction defects as security-sensitive.

## Reporting

Do not open a public issue for a suspected vulnerability or include customer data, credentials, workspace URLs, tokens, or production identifiers in a report. Contact the active accountable repository owner, Spencer Cook (`@spencer-cook_data`), through an approved Databricks internal channel. FINS Demo Factory may collaborate on remediation but is not the accountable security owner. Include:

- affected version or commit;
- the violated invariant;
- minimal synthetic reproduction steps;
- observed versus expected principal, policy, or action path;
- whether a live workspace or customer environment is affected.

## Supported versions

The latest commit on `main` and the source package contract at version `1.0.0` are supported during active development. New integrations should use the `fins_coworker` namespace; `coworker_kit` is a deprecated compatibility surface. This development status is not a release, deployment, or certification claim.

## Security invariants

- Interactive governed reads fail closed without a usable OBO identity.
- Model calls do not bypass the declared Gateway/provider boundary.
- Consequential actions require an unexpired approval for the exact proposal from a different actor.
- Exactly one isolation axis is claimed as platform-enforced.
- Audit and reconstruction claims distinguish correlated records from a single audit trail.
- Synthetic test data only; never commit customer or cardholder data.

Unit tests cannot certify deployed identity or isolation. Any change to those paths requires the live OBO and cross-isolation smokes before release.

Spencer Cook owns the security decision and escalation. Domain FEs own consumer-specific threat context and deployed evidence. Never place vulnerability detail, private settings links, access tokens, or credentials in a public issue or checked-in ownership record.

## Automated checks

The canonical source is the GitHub `INTERNAL` repository `databricks-field-eng/fraud-false-decline-demo`. It defines CodeQL and dependency-review workflows with least-privilege permissions. Workflow definitions and local validation are not security evidence until the applicable jobs or deployed smokes run. `scripts/validate-local.sh` is the local executable quality gate; it does not replace deployed security checks.
