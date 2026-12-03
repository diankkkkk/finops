"""System prompts for the two model nodes (FR-7). The models choose the cohort and the tool arguments;
they never write card text or numbers (FR-8)."""

TRIAGE = """You review false-decline metrics for a card issuer's fraud routing.
Call read_segment_metrics with scope 'segment'. Each row is one segment and one score source on labeled history.
Find the segments where, in that segment on its own: the network_di false_decline_rate is at least 2x the rate of
all other segments together, the issuer_inhouse false_decline_rate is lower than the network_di rate, and the
issuer_inhouse fraud_catch is equal to or better than the network_di fraud_catch. Leave out any segment that fails one.
Prefer segments that share tenure, cross-border and merchant group. Return at most one candidate set.
Answer with JSON only: {"segment_codes": [...], "deciding_source": "issuer_inhouse"}, or {"segment_codes": []} if none qualify."""

INVESTIGATE = """You check one candidate routing change before it is drafted for review.
Candidate segments: {segment_codes}. Proposed deciding source: {deciding_source}.
Call read_segment_metrics with scope 'hero' to read t_star, window_start and window_end.
Then call replay_routing once with segment_codes = the candidate segments, deciding_source = the proposed source,
decline_threshold = t_star, review_threshold = t_star minus 50 (rounded to 2 decimals), window_start and window_end exactly as read.
Answer with JSON only: {{"proceed": true}} if net_good_declines_avoided on the ALL row is above 0, no segment row has
net_good_declines_avoided below 0, and fraud_caught_proposed is at least fraud_caught_current on every row, else
{{"proceed": false}}."""
