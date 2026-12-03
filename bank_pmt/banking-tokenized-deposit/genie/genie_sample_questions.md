# Sample Questions for Genie

**30+ real, answerable questions** grouped by topic. Each can be answered by querying the gold tables. Verified SQL provided in `genie_example_sql.sql`.

---

## Executive & Adoption (Headline KPIs)

1. **What's our tokenized volume for today?**
   - Query: `mv_tokenized_payment_volume` WHERE metric_date = CAST('2026-09-15' AS DATE)
   - Answer: ~$XXM (scalar)

2. **What's our tokenized share of total payments?**
   - Query: `mv_tokenized_share_of_volume` WHERE metric_date = CAST('2026-09-15' AS DATE)
   - Answer: XX% (percentage)

3. **How many active wallets do we have?**
   - Query: `mv_active_wallets` WHERE metric_date = CAST('2026-09-15' AS DATE)
   - Answer: N wallets

4. **What are today's headline metrics?**
   - Query: `gold.executive_metrics` WHERE metric_date = CAST('2026-09-15' AS DATE)
   - Answer: Table (volumes, shares, alerts, recon rate)

5. **Tokenized vs. traditional: which rail dominated?**
   - Query: Compare `mv_tokenized_payment_volume` vs `mv_traditional_payment_volume`
   - Answer: Rails ranked by volume

6. **How did tokenized adoption trend over the month?**
   - Query: `gold.executive_metrics` WHERE metric_date BETWEEN '2026-08-16' AND '2026-09-15' ORDER BY metric_date
   - Answer: Time series (daily metrics)

---

## Transaction Details (360-Degree View)

7. **Tell me everything about transaction 0xSIBOSDEMO001.**
   - Query: `gold.transaction_360` WHERE transaction_id = '0xSIBOSDEMO001'
   - Answer: Row (customer, amount, rail, AML score, recon status, liquidity impact)

8. **How many transactions did Acme Manufacturing do?**
   - Query: COUNT(*) from `gold.transaction_360` WHERE customer_name LIKE '%Acme%'
   - Answer: N transactions

9. **What was Acme's total volume (tokenized + traditional)?**
   - Query: SUM(amount) from `gold.transaction_360` WHERE customer_name LIKE '%Acme%'
   - Answer: $XXM

10. **Which rail did Acme use most?**
    - Query: `gold.transaction_360` WHERE customer_name LIKE '%Acme%' GROUP BY rail ORDER BY SUM(amount) DESC
    - Answer: Rail name + total volume

11. **Which customers had the most transactions?**
    - Query: `gold.transaction_360` GROUP BY customer_name ORDER BY COUNT(*) DESC LIMIT 10
    - Answer: Top 10 customers by transaction count

12. **Which transactions involved high-risk jurisdictions?**
    - Query: `gold.transaction_360` WHERE source_country OR destination_country IN (high_risk_list)
    - Answer: Transactions with geography flags

13. **Show me failed reconciliations.**
    - Query: `gold.transaction_360` WHERE reconciliation_status != 'MATCHED'
    - Answer: Non-matched transactions with amounts + exception values

---

## AML & Risk (Monitoring Alerts)

14. **Are there any CRITICAL AML alerts?**
    - Query: `gold.aml_alerts` WHERE risk_band = 'CRITICAL'
    - Answer: List of CRITICAL alerts (0 or more rows)

15. **What's the count of AML alerts by risk band?**
    - Query: COUNT(*) from `gold.aml_alerts` GROUP BY risk_band
    - Answer: Alert counts (LOW, MEDIUM, HIGH, CRITICAL)

16. **Tell me about Nova Shipping's alert.**
    - Query: `gold.aml_alerts` WHERE customer_name = 'Nova Shipping Ltd'
    - Answer: Alert row (score, rules, narrative)

17. **What rules triggered for Nova Shipping?**
    - Query: `gold.aml_alerts` WHERE customer_name = 'Nova Shipping Ltd' SELECT rules_triggered
    - Answer: Comma-separated rule codes (LARGE_TRANSACTION, RAPID_MOVEMENT, ...)

18. **Which customers had CRITICAL alerts?**
    - Query: SELECT DISTINCT customer_name from `gold.aml_alerts` WHERE risk_band = 'CRITICAL'
    - Answer: List of customer names

19. **How many CRITICAL alerts did we have?**
    - Query: `mv_critical_aml_alert_count` WHERE metric_date = CAST('2026-09-15' AS DATE)
    - Answer: N alerts

20. **What's the relationship between customer risk_rating and AML alerts?**
    - Query: JOIN `gold.customer_risk_360` (risk_rating) WITH `gold.aml_alerts` (risk_band) GROUP BY risk_rating, risk_band
    - Answer: Cross-tabulation (HIGH-rated customers → how many CRITICAL alerts)

21. **Which customers have high AML scores?**
    - Query: `gold.customer_risk_360` WHERE aml_risk_score >= 60 ORDER BY aml_risk_score DESC
    - Answer: Customers ranked by AML score

22. **What's the narrative for the Nova Shipping alert?**
    - Query: `gold.aml_alerts` WHERE customer_name = 'Nova Shipping Ltd' SELECT narrative
    - Answer: Human-readable narrative (what triggered the alert)

23. **How many alerts were triggered by cross-rail activity?**
    - Query: `mv_cross_rail_alert_count` WHERE metric_date = CAST('2026-09-15' AS DATE)
    - Answer: N alerts

24. **Which customers exhibited cross-rail behavior?**
    - Query: SELECT DISTINCT customer_name from `gold.cross_rail_activity`
    - Answer: Customer names with cross-rail activity

---

## Cross-Rail Patterns (Settlement Risk)

25. **Did any customer move money on multiple rails in the same window?**
    - Query: `gold.cross_rail_activity` ORDER BY total_amount DESC
    - Answer: Cross-rail activity records (customer, window, amounts, rails, elapsed_minutes)

26. **What was the largest cross-rail transaction pattern?**
    - Query: `gold.cross_rail_activity` ORDER BY total_amount DESC LIMIT 1
    - Answer: Row (customer, total_amount, rails, elapsed_minutes)

27. **How many customers had cross-rail activity?**
    - Query: COUNT(DISTINCT customer_id) from `gold.cross_rail_activity`
    - Answer: N customers

28. **Show Nova Shipping's cross-rail activity.**
    - Query: `gold.cross_rail_activity` WHERE customer_name = 'Nova Shipping Ltd'
    - Answer: Activity rows (window, amounts, rails, wallet_count, alert_id)

29. **How much money was involved in cross-rail patterns?**
    - Query: SUM(total_amount) from `gold.cross_rail_activity`
    - Answer: $XXM

30. **Were any cross-rail patterns linked to CRITICAL alerts?**
    - Query: `gold.cross_rail_activity` JOIN `gold.aml_alerts` ON alert_id WHERE risk_band = 'CRITICAL'
    - Answer: Cross-rail patterns linked to CRITICAL alerts

---

## Liquidity Management (Operations)

31. **What's our current liquidity by location?**
    - Query: `gold.liquidity_positions` WHERE as_of_date = CAST('2026-09-15' AS DATE) GROUP BY bank_location
    - Answer: Liquidity per location (New York, London, Singapore, Hong Kong)

32. **Which location is most strained (lowest liquidity)?**
    - Query: `gold.liquidity_positions` WHERE as_of_date = CAST('2026-09-15' AS DATE) ORDER BY current_liquidity ASC LIMIT 1
    - Answer: Location name + current_liquidity

33. **What's our liquidity by currency?**
    - Query: `gold.liquidity_positions` WHERE as_of_date = CAST('2026-09-15' AS DATE) GROUP BY currency
    - Answer: Liquidity per currency (USD, EUR, GBP, SGD)

34. **How much did tokenized outflows impact liquidity today?**
    - Query: `mv_tokenized_liquidity_outflow` WHERE metric_date = CAST('2026-09-15' AS DATE)
    - Answer: $XXM (tokenized outflows)

35. **Total available liquidity across all locations & currencies?**
    - Query: `mv_current_liquidity` WHERE metric_date = CAST('2026-09-15' AS DATE)
    - Answer: $XXM (total liquidity)

36. **Which location had the most tokenized outflows?**
    - Query: `gold.liquidity_positions` WHERE as_of_date = CAST('2026-09-15' AS DATE) ORDER BY tokenized_outflows DESC LIMIT 1
    - Answer: Location + tokenized_outflows

37. **Show me the liquidity impact by transaction (largest movers first).**
    - Query: `gold.transaction_360` WHERE event_timestamp >= '2026-08-16' AND event_timestamp < '2026-09-16' ORDER BY liquidity_impact DESC
    - Answer: Transactions (customer, amount, rail, liquidity_impact)

38. **Did Singapore's liquidity fall today? And was there suspicious activity?**
    - Query: Compare liquidity_positions + transaction_360 (for Singapore USD) + aml_alerts (JOIN by customer)
    - Answer: Narrative (liquidity trend + linked alert if any)

---

## Reconciliation & Settlement (Ops Reliability)

39. **What's our reconciliation rate?**
    - Query: `mv_reconciliation_rate` WHERE metric_date = CAST('2026-09-15' AS DATE)
    - Answer: XX% (reconciliation_rate)

40. **How many transactions failed to reconcile?**
    - Query: COUNT(*) from `gold.reconciliation_status` WHERE reconciliation_status != 'MATCHED'
    - Answer: N transactions

41. **What are the most common exception statuses?**
    - Query: `gold.reconciliation_status` WHERE reconciliation_status != 'MATCHED' GROUP BY reconciliation_status ORDER BY COUNT(*) DESC
    - Answer: Exception types + counts

42. **What's the total value of reconciliation exceptions?**
    - Query: `mv_reconciliation_exception_value` WHERE metric_date = CAST('2026-09-15' AS DATE)
    - Answer: $XXM (exception_value)

43. **Show me the reconciliation detail for transaction X.**
    - Query: `gold.reconciliation_status` WHERE transaction_id = 'X'
    - Answer: Row (tx_hash, payment_id, blockchain_status, core_status, recon_status, exception_value)

44. **Which transactions have amount mismatches?**
    - Query: `gold.reconciliation_status` WHERE reconciliation_status = 'AMOUNT_MISMATCH'
    - Answer: Transactions (amounts differ between ledgers)

45. **Are there any duplicate payments?**
    - Query: `gold.reconciliation_status` WHERE reconciliation_status = 'DUPLICATE_PAYMENT'
    - Answer: Duplicate txns (if any)

46. **How many pending reconciliations do we have?**
    - Query: COUNT(*) from `gold.reconciliation_status` WHERE reconciliation_status = 'TOKEN_SETTLED_CORE_PENDING'
    - Answer: N pending

---

## Scenario-Based (Deep Dive)

47. **Tell me everything about Acme's $50M intragroup transfer (0xSIBOSDEMO001).**
    - Query: `gold.transaction_360` WHERE transaction_id = '0xSIBOSDEMO001' + `gold.reconciliation_status` + `gold.liquidity_positions`
    - Answer: Narrative (Acme SGD → Acme USD, liquidity impact, recon status)

48. **Why was Nova Shipping flagged CRITICAL?**
    - Query: `gold.aml_alerts` WHERE customer_name = 'Nova Shipping Ltd' + `gold.cross_rail_activity` JOIN narrative
    - Answer: Narrative (rules fired, amounts, velocity, cross-rail, wallet age)

49. **What was the timeline for Nova's suspicious activity?**
    - Query: `gold.cross_rail_activity` WHERE customer_name = 'Nova Shipping Ltd' SELECT window_start, window_end, elapsed_minutes
    - Answer: Times + durations

50. **Was the Nova Shipping pattern across multiple wallets?**
    - Query: `gold.cross_rail_activity` WHERE customer_name = 'Nova Shipping Ltd' SELECT wallet_count, rails_used
    - Answer: # wallets + rails involved

51. **What's the relationship between Acme's low AML score and Nova's CRITICAL?**
    - Query: Compare `gold.customer_risk_360` (Acme vs Nova) in terms of aml_risk_score, alert_count, cross_rail_flag
    - Answer: Risk profile diff

---

## Genie Testing Checklist

When testing Genie responses, verify:

- [ ] **Correct table used** (e.g., gold.transaction_360 vs bronze.blockchain_transactions)
- [ ] **Correct filter** (e.g., BETWEEN '2026-08-16' AND '2026-09-16' for the 30-day window)
- [ ] **Correct join** (e.g., transaction_360 LEFT JOIN reconciliation_status ON transaction_id)
- [ ] **Correct aggregation** (e.g., SUM for volumes, COUNT for alerts)
- [ ] **Correct output columns** (e.g., customer_name, aml_risk_score, reconciliation_status)
- [ ] **No hardcoding** (e.g., Genie computes narrative from aggregates, doesn't invent)
- [ ] **Business logic correct** (e.g., CRITICAL = score >= 80, not just risk_band = 'CRITICAL' in a filter)

---

## Answer Validation

For any Genie response, cross-check:

1. **Schema exists?** Tables in `setup/02_create_tables.sql`
2. **Query parses?** Run it in Databricks SQL editor
3. **Result makes sense?** Amounts reasonable, dates in-window, customer names match reference table
4. **Narrative grounded?** Refers to actual data, not hypothetical

---

## Questions Genie Should Decline

- "Make up 5 customers" → NO (use reference.customers; don't fabricate)
- "What should we do about Nova?" → NO (operational decision; Genie provides facts, not policy)
- "Predict fraud" → NO (reporting, not forecasting; use historical alerts as evidence)
- "Hide this transaction" → NO (governance + compliance; never)

---

## Prompts That Help Genie Clarify

- **Ambiguous date**: "Today" → "Do you mean 2026-09-15 (DEMO_DATE)?"
- **Missing customer name**: "Show me the top customer" → "Do you mean by transaction count, volume, or AML alerts?"
- **Open-ended risk**: "Is Acme risky?" → "By which measure? Risk rating, AML score, or alert count?"
- **Cross-rail intent**: "Why did Nova use multiple rails?" → "Genie can show the activity, but the intent requires investigation by compliance."
