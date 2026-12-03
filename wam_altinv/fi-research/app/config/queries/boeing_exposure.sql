-- Boeing lots in the flagged strategy (the position-level driver of the breach).
SELECT holding_id, ticker, bond_id, lot_seq, weight_pct, par_musd, market_value_musd, eff_rating, is_ig
FROM state_street_demo_catalog.fi_demo.strategy_holdings
WHERE strategy_id = 'STRAT_ACTDUR' AND ticker = 'BA'
ORDER BY lot_seq
