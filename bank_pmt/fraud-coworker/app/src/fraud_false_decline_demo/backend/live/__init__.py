"""Live data plane for `FRAUD_DEMO_DATA=live` (gate 2 F6).

Identity is split by what is being touched (D3, FR-3):

- The calling user (OBO, `x-forwarded-access-token`): every UC read the screens show. The feed, the
  detail, the comparison and the proposals. Also the approved `fraud.rule_version` write, as the approver
  (parent note 7, 2026-10-21: the app SP holds no MODIFY there and is not an approver).
- The app service principal: the Lakebase routing read and upsert, the approval ledger and audit, and
  the Jobs API triggers. Nothing else.
"""
