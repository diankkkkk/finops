SELECT advisor_id, advisor, month, sort_order, wallet_share_gain, net_new_assets, households_expanded
FROM {{SCHEMA_FQN}}.gold_app_leadership_wallet_growth_detail
WHERE ('ALL' = :advisor_id OR advisor_id = :advisor_id)
ORDER BY advisor, sort_order
