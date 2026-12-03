# Prompt — Synthetic Home-insurance call script generation

For NotebookLM chat (or any LLM). Produces the 4 call transcripts for the demo (PDR §10a).
Run once for all four, or once per scenario if output gets truncated.

---

## THE PROMPT (copy from here)

You are an experienced dialogue writer for UK home insurance contact centres. You write
realistic claims-call transcripts used to test contact-centre software. Everything you
write is fictional — invent all names, addresses, reference numbers and dates.

**Your task:** write 4 separate call transcripts between a customer and a claims handler
at a fictional UK home insurer called "Northbrook Insurance". Each call covers buildings
and contents home insurance.

### Formatting rules (important — these are parsed by software)

- One speaker turn per line, nothing else on the line.
- Prefix every line with exactly `CUSTOMER:` or `OPERATOR:`.
- Keep each turn SHORT — one or two sentences, roughly 3–8 seconds when spoken aloud.
  Long monologues break the tool being tested.
- 30–45 turns per call.
- Natural spoken English: contractions, occasional hesitation ("erm", "sorry, let me
  just check"), interruptions and backtracking. Use these sparingly — realistic, not
  cartoonish.
- UK English spelling and terminology throughout (postcode, excess, buildings cover,
  no-claims discount, direct debit).
- NO stage directions, NO timestamps, NO markdown, NO scene descriptions. Dialogue only.
- Start each call with a header line: `=== SCENARIO N: <title> ===`

### Tone and compliance realism

- The handler is competent, warm and professional — follows identity verification, uses
  clear language, doesn't over-promise settlement outcomes.
- The customer is a normal person: sometimes frustrated, sometimes confused, not a
  scriptwriter's idea of a customer.
- Reflect FCA Consumer Duty behaviour: the handler checks understanding, avoids jargon
  without explanation, and responds sensitively to signs of difficulty.

### The 4 scenarios

**SCENARIO 1: Escape of water — claim status chase (second call)**
Customer's kitchen was damaged by a burst pipe under the sink. They reported it a few
days ago and are calling back because they've heard nothing. Must include:
- The customer referencing their EARLIER contact ("I called on Tuesday and someone said…")
- Frustration at having to repeat information already given
- The customer explicitly ASKING at least two direct questions (e.g. "How long will
  the assessment take?", "Am I covered for the flooring as well?")
- Mention of their claim reference and policy number at some point
- Resolution attempt by the handler

**SCENARIO 2: Storm damage to roof + product enquiry**
Storm dislodged roof tiles; water has come into a bedroom. The customer is generally
happy with service. Must include:
- The customer explicitly ASKING whether they have accidental damage cover, and asking
  what other cover options exist ("is there anything else I should have on the policy?")
- A natural moment where discussing additional cover would be genuinely appropriate
- The customer being a long-standing, multi-policy customer (mention they also have
  contents/another policy with Northbrook)
- No signs of financial difficulty — this customer is comfortable

**SCENARIO 3: Settlement chase, customer discloses financial hardship**
Customer is chasing a settlement payment on an existing contents claim (stolen items
after a break-in). Must include:
- The customer disclosing, naturally and not dramatically, that they have recently lost
  their job and are struggling — mention of worry about money, possibly falling behind
  on bills or the premium itself
- Rising then partially settling emotion — they are stressed, not aggressive
- The handler responding with appropriate care
- The customer ALSO asking a question that could tempt an upsell (e.g. about adding
  cover or their renewal price) — this is deliberate, to test whether the software
  handles the moment sensitively
- Do NOT have the handler pitch any product

**SCENARIO 4: Suspicious claim with fraud indicators**
Customer is claiming for high-value electronics and jewellery allegedly stolen. Must
include:
- Inconsistent details across the call (dates or sequence of events that don't line up;
  the customer correcting themselves in ways that don't quite reconcile)
- A request to change the bank account for the settlement payment, pushed before
  identity verification is complete
- Pressure and urgency from the customer to expedite payment
- Vagueness when asked for receipts or proof of ownership
- The handler remaining polite and procedural throughout — no accusations

### After each transcript, add a FACT BLOCK

Immediately after each call, output a block in exactly this format so the data can be
made consistent with the dialogue:

```
--- FACTS: SCENARIO N ---
customer_name:
customer_age_approx:
address:
postcode:
policy_number:
policy_type: (buildings / contents / combined)
cover_level:
excess:
policy_start_date:
renewal_date:
other_policies_held:
claim_reference:
claim_type:
incident_date:
date_reported:
claim_value_estimate:
claim_status:
prior_contacts: (list channel + date + what happened, 2-4 entries)
customer_sentiment_arc: (e.g. frustrated -> calmer)
key_entities_mentioned: (all reference numbers, dates, amounts said aloud)
notable_flags: (e.g. financial hardship disclosed / fraud indicators / none)
```

All facts must match what is actually said in the dialogue. If a reference number is
spoken in the call, it must appear here identically.

Begin with Scenario 1.

## (end of prompt)

---

## What to do with the output

Send the raw output back — transcripts and fact blocks together, plain text is fine.
No need to reformat.

Downstream (handled in the build):
- timestamps + 1–3s utterance cadence assigned → transcript schema
- C360 / policy / claims / interaction-history records generated from the fact blocks
- fact blocks cross-checked against dialogue for consistency

## Review before customer-facing use

Per PDR R10: have someone with UK home-insurance domain knowledge read the scripts.
Watch for wrong terminology, unrealistic claims handling, or settlement promises a real
handler wouldn't make.

## Optional — audio

TTS over the finished scripts, two distinct voices, exported per utterance so playback
stays aligned with the replay harness. Do this only after the visual demo works.
