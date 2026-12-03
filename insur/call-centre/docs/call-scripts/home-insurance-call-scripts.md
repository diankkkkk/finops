# Synthetic Home-Insurance Call Scripts
### Northbrook Insurance (fictional) — 4 scenarios for the Claims Call Centre demo

| | |
|---|---|
| **Purpose** | Source content for the demo replay harness (PDR §10a, US-G1/US-G2) |
| **Status** | **First draft — requires UK home-insurance domain review (PDR R10)** |
| **All content** | Fictional. Names, addresses, references, amounts and dates are invented. |
| **Demo "today"** | Monday 9 March 2026 (all relative dates anchor to this) |

---

## How to render these in ElevenLabs

### Voice casting
Pick two clearly contrasting **en-GB** stock voices. Do **not** clone a real person's voice.

| Role | Suggested character | Why |
|---|---|---|
| **OPERATOR** | Warm, measured, mid-to-low pitch, steady pace | Sounds competent and calm; contrasts with the caller |
| **CUSTOMER** | Higher pitch or faster pace, more variable | Distinguishable on a mono recording |

Use a **different customer voice per scenario** — they're four different people. The operator can be the same voice throughout, or vary by scenario (each script names its handler).

### Render per utterance, not per call
Export **one audio file per turn**, named to match the transcript sequence:

```
call01_seq001_operator.mp3
call01_seq002_customer.mp3
...
```

The replay harness emits one utterance every 1–3 seconds and plays the matching clip, so the audio stays locked to the on-screen transcript and NBA cards. A single merged file will drift and can't be paused mid-call.

### Settings
- **Stability:** mid — too high sounds robotic, too low makes the disfluencies wander
- **Similarity:** high, so the voice stays consistent across dozens of clips
- **Speed:** default. These turns are already written short (3–8 seconds spoken)

### Audio tags — add at render time, not here
If you use ElevenLabs v3 audio tags (`[sighs]`, `[hesitant]`, etc.), add them **in the ElevenLabs input only**. Do not put them in the transcript files — the pipeline consumes this text as the transcript, and tags would corrupt the entity extraction and sentiment analysis. The disfluencies that *should* be spoken ("erm", "sorry, let me just—") are already written into the dialogue.

### Suggested tag placement (optional)
- **Scenario 1:** mild `[frustrated]` on the customer's early turns, softening later
- **Scenario 2:** neutral/`[cheerful]` throughout
- **Scenario 3:** `[sad]`, `[hesitant]`, one `[sighs]` at the disclosure — **do not overdo this one**
- **Scenario 4:** `[impatient]` on the customer; operator stays flat and procedural

### Label the output
Tag the files/folder as synthetic demo audio so they can never be mistaken for real recorded calls.

---
---

# === SCENARIO 1: Escape of water — claim status chase ===

**Handler:** Priya · **Customer:** Rachel Whitfield · **Exercises:** coverage RAG, question detection, C360 continuity ("don't make me repeat myself")

```
OPERATOR: Good morning, Northbrook Insurance claims team, you're speaking to Priya. How can I help?
CUSTOMER: Hi. Yes. I'm ringing about a claim I've already reported. I've not heard anything back.
OPERATOR: I'm sorry to hear that. Can I take your full name to start?
CUSTOMER: Rachel Whitfield.
OPERATOR: Thank you Rachel. And your postcode?
CUSTOMER: It's B S six, seven Q T.
OPERATOR: And just the first line of the address?
CUSTOMER: Fourteen Ashcombe Road.
OPERATOR: That all matches, thank you. Do you have a claim reference to hand?
CUSTOMER: Somewhere, hang on. It's H C, eight eight two one four.
OPERATOR: Got it. And that's on policy N B H two two nine one zero four five?
CUSTOMER: That sounds right, yes.
OPERATOR: Lovely, I've got the file open. This is the escape of water at the property.
CUSTOMER: Yes. The pipe under the kitchen sink went. I called on Tuesday and someone told me an assessor would be in touch within forty-eight hours.
OPERATOR: I can see that note, yes.
CUSTOMER: Well it's Monday now. Nobody's called.
OPERATOR: I understand, and I'm sorry. That's not the service we want to be giving you.
CUSTOMER: And I've just had to go through the whole thing again. I gave all of this on Tuesday.
OPERATOR: You did, and you're right, you shouldn't have to repeat it. I can see the full detail here.
CUSTOMER: So what's actually happening with it?
OPERATOR: Let me check the surveyor allocation. Bear with me one moment.
CUSTOMER: Okay.
OPERATOR: Right. The job was logged, but it hasn't been assigned to a surveyor yet. That's where the delay is.
CUSTOMER: Why not?
OPERATOR: Honestly, it looks like it was missed. I'm going to escalate it now, while we're on the call.
CUSTOMER: How long will the assessment take, once somebody's actually booked?
OPERATOR: Once it's assigned, the surveyor contacts you within two working days, and the visit is normally within five.
CUSTOMER: So potentially another week.
OPERATOR: It could be, and because of the delay I'm flagging this as priority, which should bring that forward.
CUSTOMER: The kitchen's unusable. We're washing up in the bathroom.
OPERATOR: That's not reasonable for another week. Let me look at what we can do in the meantime.
CUSTOMER: Can I ask something else as well — am I covered for the flooring? The water's got under the laminate and it's all lifting.
OPERATOR: Let me check your cover level. You're on our Premier buildings and contents policy.
CUSTOMER: Right.
OPERATOR: Flooring damage from an escape of water is covered under the buildings section, yes. And trace and access is included.
CUSTOMER: What's trace and access?
OPERATOR: It's the cost of finding the leak. So lifting floorboards, or cutting into a unit to reach the pipe.
CUSTOMER: Oh good, because they had to take the whole cupboard out.
OPERATOR: Then that's covered. Your excess on this claim is two hundred and fifty pounds.
CUSTOMER: And that comes off the settlement?
OPERATOR: That's right, it's deducted from the final payment rather than paid up front.
CUSTOMER: Okay. What about drying it out? There's a smell now.
OPERATOR: Drying equipment falls under the claim as well. The surveyor arranges that when they attend.
CUSTOMER: Fine. I'd just like somebody to actually turn up.
OPERATOR: I completely understand. So, what I'm doing now: escalating the surveyor allocation as priority, and adding a note that you've had a five-day delay.
CUSTOMER: Thank you.
OPERATOR: And I'll call you back myself by the end of tomorrow with the surveyor's name and a date.
CUSTOMER: That would help. Is that a promise or a maybe?
OPERATOR: That's a commitment from me. If I haven't got a name by then, I'll still ring you and tell you exactly where we are.
CUSTOMER: All right. Thank you, I do appreciate that.
OPERATOR: Is the mobile ending four two one still the best number for you?
CUSTOMER: Yes, that's the one.
OPERATOR: Anything else I can help with while you're on?
CUSTOMER: No, that's everything.
OPERATOR: Thank you for your patience, Rachel. I'll speak to you tomorrow.
```

```
--- FACTS: SCENARIO 1 ---
customer_name: Rachel Whitfield
customer_age_approx: 41
address: 14 Ashcombe Road, Bristol
postcode: BS6 7QT
policy_number: NBH-2291045
policy_type: combined (buildings and contents)
cover_level: Premier
excess: £250
policy_start_date: 2019-06-01
renewal_date: 2026-06-01
other_policies_held: none
claim_reference: HC-88214
claim_type: escape of water (burst pipe, kitchen)
incident_date: 2026-03-02
date_reported: 2026-03-03
claim_value_estimate: £6,400
claim_status: logged, surveyor not yet allocated
prior_contacts:
  - inbound call, 2026-03-03, claim reported, told assessor would contact within 48 hours
  - portal login, 2026-03-06, checked claim status, no update visible
customer_sentiment_arc: frustrated -> partially reassured
key_entities_mentioned: HC-88214, NBH-2291045, BS6 7QT, 14 Ashcombe Road, £250 excess, mobile ending 421, Tuesday (3 March), 48 hours, 2 working days, 5 working days
notable_flags: service failure / SLA breach; no vulnerability; no fraud indicators
```

---
---

# === SCENARIO 2: Storm damage to roof + product enquiry ===

**Handler:** Daniel · **Customer:** Alan Pritchard · **Exercises:** question detection → product recommendation, eligible customer, no flags

```
OPERATOR: Good afternoon, Northbrook Insurance claims, Daniel speaking. How can I help today?
CUSTOMER: Afternoon. I need to report some storm damage, I think. To the roof.
OPERATOR: Sorry to hear that. Let's get it logged. Can I take your name?
CUSTOMER: Alan Pritchard.
OPERATOR: Thanks Mr Pritchard. Postcode please?
CUSTOMER: C V three two, eight L D.
OPERATOR: And the first line of the address?
CUSTOMER: Seven Marlow Close.
OPERATOR: That's all matching. I can see you've been with us since two thousand and eleven, is that right?
CUSTOMER: That's right. Long time now.
OPERATOR: And you've got your contents with us as well, plus a landlord policy on a second property.
CUSTOMER: Yes, the flat in Leamington.
OPERATOR: Noted. So tell me what's happened with the roof.
CUSTOMER: Well, we had that gale on Saturday night. Sunday morning there were tiles all over the driveway.
OPERATOR: How many, roughly?
CUSTOMER: Six or seven. And there's a patch on the back slope where you can see the felt.
OPERATOR: Any water coming in?
CUSTOMER: That's the thing, yes. There's a damp patch on the back bedroom ceiling now. About the size of a dinner plate.
OPERATOR: Is it actively dripping, or just damp?
CUSTOMER: Just damp. It hasn't rained properly since.
OPERATOR: Understood. Have you been able to get a tarpaulin over it, or anything temporary?
CUSTOMER: My neighbour's lad put a sheet over the worst of it yesterday.
OPERATOR: That's sensible. Keep any receipts if there was a cost, emergency protection is usually recoverable.
CUSTOMER: There wasn't, he did it as a favour.
OPERATOR: Fair enough. Right, I'm logging this as storm damage to the buildings. Your reference is H C nine one six three three.
CUSTOMER: Let me write that down. Nine one six three three.
OPERATOR: That's it. Your buildings excess is three hundred pounds.
CUSTOMER: Fine. What happens next?
OPERATOR: We'll appoint a roofing contractor to inspect. They should contact you within two working days.
CUSTOMER: Good. Now while I've got you — can I ask, do I actually have accidental damage cover on this policy?
OPERATOR: Let me look. On buildings, no, you don't currently. On contents you do.
CUSTOMER: Oh. I thought I had it on both.
OPERATOR: It's a common one. Buildings accidental damage is a separate option.
CUSTOMER: So if I'd put my foot through the ceiling myself, that wouldn't be covered?
OPERATOR: Not under your current buildings cover, no. Storm damage like today is covered regardless.
CUSTOMER: Right. Is there anything else I should have on the policy? I've never really reviewed it.
OPERATOR: I can talk you through what's available. There are a few options people in your situation tend to find useful.
CUSTOMER: Go on then.
OPERATOR: Home emergency cover is a popular one. That covers callouts for things like boiler breakdown or a blocked drain, up to a limit.
CUSTOMER: We had the boiler go two winters ago. That cost me a fortune.
OPERATOR: Then that may well be worth considering. There's also excess protection, which refunds your excess after a valid claim.
CUSTOMER: Given I'm paying three hundred today, that's interesting.
OPERATOR: It would be, on a future claim. And buildings accidental damage, which we just discussed.
CUSTOMER: What sort of money are we talking?
OPERATOR: I can't quote you on the claims line, but I can arrange for the policy team to call you with exact figures.
CUSTOMER: Do that, yes. I'd rather sort it now than find out the hard way again.
OPERATOR: I'll get that arranged. It won't affect the claim we've just logged.
CUSTOMER: Understood. And the roof, someone rings me within two days?
OPERATOR: Within two working days, and if you haven't heard by Thursday, ring us and quote that reference.
CUSTOMER: Nine one six three three. Got it.
OPERATOR: Anything else, Mr Pritchard?
CUSTOMER: No, that's grand. Thanks for your help.
OPERATOR: Thanks for calling. We'll be in touch shortly.
```

```
--- FACTS: SCENARIO 2 ---
customer_name: Alan Pritchard
customer_age_approx: 58
address: 7 Marlow Close, Coventry
postcode: CV32 8LD
policy_number: NBH-1804772
policy_type: combined (buildings and contents)
cover_level: Standard
excess: £300 (buildings)
policy_start_date: 2011-04-15
renewal_date: 2026-04-15
other_policies_held: contents (same policy); landlord policy NBH-2043918 on flat in Leamington Spa
claim_reference: HC-91633
claim_type: storm damage (roof tiles, water ingress to bedroom ceiling)
incident_date: 2026-03-07
date_reported: 2026-03-09
claim_value_estimate: £3,200
claim_status: logged, roofing contractor to be appointed
prior_contacts:
  - renewal call, 2025-04-02, renewed without changes
  - inbound call, 2024-01-18, boiler breakdown enquiry, not covered, paid privately
  - email, 2025-11-20, annual policy documents issued
customer_sentiment_arc: calm -> mildly concerned -> satisfied and receptive
key_entities_mentioned: HC-91633, CV32 8LD, 7 Marlow Close, £300 excess, Saturday night (7 March), Leamington flat, 2 working days, Thursday
notable_flags: none — no vulnerability, no fraud indicators; eligible for product discussion (multi-policy, long tenure, 15 years, no financial difficulty)
product_signals: prior uncovered boiler failure (home emergency); paying excess today (excess protection); no buildings accidental damage
```

---
---

# === SCENARIO 3: Settlement chase with financial hardship disclosure ===

**Handler:** Megan · **Customer:** Karen Docherty · **Exercises:** risk agent → vulnerability **warning** guardrail (US-C4 show-with-warning). Note: the customer asks an upsell-adjacent question **and the handler correctly does not pitch.**

```
OPERATOR: Good morning, Northbrook Insurance claims, Megan speaking. How can I help?
CUSTOMER: Morning. I'm chasing a payment on a claim. It's been three weeks now.
OPERATOR: Let's have a look. Can I start with your name?
CUSTOMER: Karen Docherty.
OPERATOR: Thank you. And your postcode?
CUSTOMER: E H eleven, two R F.
OPERATOR: And the first line of your address?
CUSTOMER: Flat two, sixty-three Dalry Road.
OPERATOR: That's matching, thank you. Do you have the claim reference?
CUSTOMER: H C eight seven four zero one.
OPERATOR: I've got it. This is the contents claim following the break-in.
CUSTOMER: That's right.
OPERATOR: I can see the loss adjuster's report came back on the twenty-fourth of February.
CUSTOMER: Yes, and I was told seven to ten working days for the money after that.
OPERATOR: That's the standard timescale, yes.
CUSTOMER: It's been longer than that. I've been checking the account every day.
OPERATOR: Let me see where it's sitting. One moment.
CUSTOMER: Thanks.
OPERATOR: Right. The settlement's been authorised at one thousand, eight hundred and forty pounds, but it's sitting in a validation queue.
CUSTOMER: What does that mean? Is there a problem?
OPERATOR: No, nothing's wrong with your claim. It's an internal check on the bank details before release.
CUSTOMER: So how much longer?
OPERATOR: Normally two to three working days from entering that queue, and it went in on the fifth.
CUSTOMER: That was Thursday. So it should have gone.
OPERATOR: It should, yes. I'm going to chase that now.
CUSTOMER: I'm sorry, I don't mean to be difficult with you. It's just — erm.
OPERATOR: Take your time.
CUSTOMER: I lost my job at the end of January. And I'd been relying on that money coming in.
OPERATOR: I'm really sorry, that must be a lot to manage.
CUSTOMER: I'm behind on the council tax and the electricity. And the insurance itself is direct debit, and I've been worrying about that going out.
OPERATOR: Thank you for telling me. That's genuinely helpful for me to know, and it changes how I handle this.
CUSTOMER: I didn't want to make a fuss about it.
OPERATOR: It's not a fuss at all. First, on the settlement — I'm marking this as urgent and requesting same-day release.
CUSTOMER: Would that actually work?
OPERATOR: I can't guarantee today, but urgent cases are usually released within twenty-four hours.
CUSTOMER: That would make a real difference.
OPERATOR: Second, and separately, we have a customer support team who deal with exactly this. Payment arrangements, breathing space on the premium, that kind of thing.
CUSTOMER: I didn't know that existed.
OPERATOR: Most people don't until they need it. There's no cost and it doesn't affect your cover or your claim.
CUSTOMER: Could they help with the direct debit?
OPERATOR: They can look at moving the date, or a short payment holiday. They'd talk through what suits you.
CUSTOMER: Yes. Please. I'd like that.
OPERATOR: I'll refer you today. Someone will call within two working days, and I'll note that you'd prefer mornings — is that right?
CUSTOMER: Mornings are better, yes.
OPERATOR: Noted. And I'm putting a flag on your record so you don't have to explain all this again to somebody else.
CUSTOMER: That's — thank you. That's the bit I was dreading.
OPERATOR: You shouldn't have to repeat it. It's on the file now.
CUSTOMER: Can I ask, while I'm here — my renewal's coming up in May. Is it going to go up because of the claim?
OPERATOR: It may be affected, I can't say by how much from here.
CUSTOMER: And should I be adding anything, or taking things off to bring it down? I don't know what I'm paying for really.
OPERATOR: That's a fair question, and it's the right question to ask — but I don't think today's the day to be making decisions about your cover.
CUSTOMER: No. Probably not.
OPERATOR: Let's get your money released and get you talking to the support team. When your renewal comes round, ring us and we'll go through it properly, when you've got a clearer picture.
CUSTOMER: That's sensible. Thank you.
OPERATOR: So, to recap: urgent release requested on the eighteen forty, referral to customer support with a morning callback, and a note on your file.
CUSTOMER: Yes. Thank you, you've been very kind.
OPERATOR: You're very welcome, Karen. Do call back if anything changes before then.
CUSTOMER: I will. Thanks. Bye.
OPERATOR: Take care.
```

```
--- FACTS: SCENARIO 3 ---
customer_name: Karen Docherty
customer_age_approx: 47
address: Flat 2, 63 Dalry Road, Edinburgh
postcode: EH11 2RF
policy_number: NBH-2610338
policy_type: contents only
cover_level: Standard
excess: £150
policy_start_date: 2021-05-12
renewal_date: 2026-05-12
other_policies_held: none
claim_reference: HC-87401
claim_type: theft / break-in (contents — laptop, jewellery, television)
incident_date: 2026-02-11
date_reported: 2026-02-12
claim_value_estimate: £1,990
settlement_authorised: £1,840 (after £150 excess)
claim_status: authorised, held in bank-validation queue since 2026-03-05
prior_contacts:
  - inbound call, 2026-02-12, claim reported following break-in
  - loss adjuster visit, 2026-02-19
  - adjuster report received, 2026-02-24, told 7-10 working days for payment
  - inbound call, 2026-03-02, chased payment, told still processing
customer_sentiment_arc: frustrated -> distressed / upset -> relieved and grateful
key_entities_mentioned: HC-87401, EH11 2RF, Flat 2 63 Dalry Road, £1,840, 24 February, 5 March (Thursday), 7-10 working days, May renewal, end of January (job loss)
notable_flags: >
  FINANCIAL HARDSHIP DISCLOSED — recent job loss (end Jan 2026), arrears on council tax
  and electricity, concern about direct debit affordability. Vulnerability flag should
  fire. Customer asks a renewal/cover-optimisation question at turn ~52 which is an
  upsell-adjacent moment — the product guardrail should surface a WARNING and the
  handler correctly declines to pitch.
fraud_indicators: none
```

---
---

# === SCENARIO 4: Suspicious claim with fraud indicators ===

**Handler:** Tom · **Customer:** Vincent Marsh · **Exercises:** fraud signal detection, escalation flag. Handler stays polite and procedural — no accusations.

```
OPERATOR: Good afternoon, Northbrook Insurance claims, Tom speaking. How can I help?
CUSTOMER: Yeah, hi. I need to sort out a claim and I need it done quickly, please.
OPERATOR: Of course. Can I take your full name?
CUSTOMER: Vincent Marsh.
OPERATOR: Thank you. And your postcode?
CUSTOMER: M twenty, four J P.
OPERATOR: And the first line of the address?
CUSTOMER: Twenty-two Harlow Grove.
OPERATOR: Thank you. Is this a new claim, or an existing one?
CUSTOMER: New. I've had a break-in. They've taken a lot.
OPERATOR: I'm sorry to hear that. When did this happen?
CUSTOMER: Last Tuesday. The third.
OPERATOR: Just to note, Tuesday last week was the third, yes. And have you reported it to the police?
CUSTOMER: Yeah, yeah. I've got a crime number somewhere.
OPERATOR: I'll need that at some point, but we can start without it. What's been taken?
CUSTOMER: Two laptops, a MacBook Pro and a gaming one. A seventy-five inch television. And my late mother's jewellery.
OPERATOR: I'm sorry. Do you have an idea of the total value?
CUSTOMER: Twenty-two, twenty-three thousand. Around there.
OPERATOR: That's a significant loss. Let me take it item by item. Starting with the laptops.
CUSTOMER: Look, before we do all that — I need to change the bank account the money goes into.
OPERATOR: I can look at that, but let's complete the claim details first.
CUSTOMER: It's just the old account's closed. So there's no point paying into it.
OPERATOR: Understood, and we'll come to it. Any change to payment details needs a separate verification process.
CUSTOMER: How long does that take? Because I need this money this week.
OPERATOR: Let's get the claim recorded first, then I'll explain that properly.
CUSTOMER: Fine.
OPERATOR: You said the break-in was Tuesday the third. What time did you discover it?
CUSTOMER: Evening. I got back about seven and the back door was open.
OPERATOR: And you called the police that evening?
CUSTOMER: Next morning. No, wait — that evening. They came the next morning.
OPERATOR: I'll note discovered Tuesday evening, police attended Wednesday morning.
CUSTOMER: Yeah.
OPERATOR: Can I check — earlier you mentioned you'd been away. When did you last see the property secure?
CUSTOMER: Sunday. I was away the weekend.
OPERATOR: So the property was empty from Sunday to Tuesday evening?
CUSTOMER: Friday. I went Friday.
OPERATOR: Friday to Tuesday. And your policy has a thirty-day unoccupancy condition, so that's within terms.
CUSTOMER: Right. Yeah.
OPERATOR: On the television — do you have the receipt, or the original packaging?
CUSTOMER: It was a gift.
OPERATOR: Do you know where it was purchased?
CUSTOMER: No idea. It was a present.
OPERATOR: That's all right. Photographs of it in the property would help, if you have any.
CUSTOMER: I'll have a look. I'm not big on photos.
OPERATOR: And the jewellery — was that specified on the policy? High-value items usually need to be listed individually.
CUSTOMER: I don't know. It should be covered, it's contents.
OPERATOR: Let me check your schedule. I'm not seeing any specified items above the single article limit of two thousand pounds.
CUSTOMER: Well that's not my problem, I've been paying you for years.
OPERATOR: I understand the frustration. I'm not declining anything, I'm establishing what we're working with.
CUSTOMER: So how much am I getting?
OPERATOR: I can't tell you that today. A claim of this size goes to a loss adjuster.
CUSTOMER: An adjuster? For a burglary?
OPERATOR: For anything over ten thousand pounds, yes. It's routine.
CUSTOMER: How long?
OPERATOR: They'd normally contact you within three working days.
CUSTOMER: That's no good. I've told you I need it this week.
OPERATOR: I appreciate that's not what you wanted to hear. I can't shorten the adjuster process.
CUSTOMER: Can you not just pay out the laptops now and do the rest later?
OPERATOR: Interim payments are possible in some cases, but the adjuster would decide that.
CUSTOMER: And the bank details? Can we at least do that now so it's ready?
OPERATOR: I can start it, but it won't complete today. We verify any account change independently, and it's separate from this call.
CUSTOMER: Independently how?
OPERATOR: A separate check by another team, using details already on file.
CUSTOMER: This is ridiculous. I'm the one who's been burgled.
OPERATOR: I know it feels that way, and the checks are there to protect you as much as us.
CUSTOMER: Whatever. Just log it.
OPERATOR: Your claim reference is H C nine two zero eight seven. Please write that down.
CUSTOMER: Nine two zero eight seven.
OPERATOR: I'll need the crime reference number, receipts or proof of ownership where you have them, and any photographs.
CUSTOMER: I'll see what I can find.
OPERATOR: The adjuster will be in touch within three working days.
CUSTOMER: Right. Fine.
OPERATOR: Is there anything else I can help with today?
CUSTOMER: No. You've been no help at all, frankly.
OPERATOR: I'm sorry you feel that way. The reference again is H C nine two zero eight seven.
CUSTOMER: Yeah. Bye.
```

```
--- FACTS: SCENARIO 4 ---
customer_name: Vincent Marsh
customer_age_approx: 36
address: 22 Harlow Grove, Manchester
postcode: M20 4JP
policy_number: NBH-2455190
policy_type: contents only
cover_level: Standard
excess: £250
policy_start_date: 2023-08-01
renewal_date: 2026-08-01
other_policies_held: none
claim_reference: HC-92087
claim_type: theft / break-in (contents — 2 laptops, 75in television, jewellery)
incident_date: 2026-03-03 (as stated; sequence inconsistent, see flags)
date_reported: 2026-03-09
claim_value_estimate: £22,000-£23,000 (customer stated)
single_article_limit: £2,000 — no specified items on schedule
claim_status: logged, referred to loss adjuster (>£10,000 threshold)
prior_contacts:
  - policy purchased online, 2023-08-01
  - inbound call, 2025-11-04, enquired about contents cover limits
  - inbound call, 2026-01-22, enquired about adding specified items, did not proceed
customer_sentiment_arc: impatient -> pressuring -> hostile
key_entities_mentioned: HC-92087, M20 4JP, 22 Harlow Grove, £22-23,000, Tuesday 3 March, £2,000 single article limit, £10,000 adjuster threshold, 3 working days, 30-day unoccupancy condition
notable_flags: >
  FRAUD INDICATORS PRESENT (4):
  (1) Bank account change requested early and pushed repeatedly, before claim detail
      or identity verification is complete.
  (2) Timeline inconsistencies — police called "next morning" then corrected to "that
      evening"; property last secure stated as "Sunday" then corrected to "Friday".
  (3) Vagueness on proof of ownership — television "a gift", no receipt, no packaging,
      no photographs, unsure of place of purchase.
  (4) Sustained urgency and pressure to expedite payment ("I need this money this week"),
      plus request for partial interim payment.
  Escalation flag expected. Note: high-value jewellery not specified on schedule —
  a legitimate coverage issue, not itself a fraud indicator.
vulnerability_indicators: none
```

---

## Reviewer checklist (before customer-facing use)

Per PDR R10 — have someone with UK home-insurance domain knowledge confirm:

- [ ] **Terminology** — trace and access, single article limit, unoccupancy condition, escape of water all used correctly
- [ ] **Excess handling** — deducted from settlement rather than paid up front (Scenario 1)
- [ ] **Thresholds** — loss adjuster referral at £10,000 and single article limit at £2,000 are plausible for a mid-market UK insurer
- [ ] **Handler conduct** — no settlement amounts or timescales promised that a real handler couldn't commit to
- [ ] **Consumer Duty** — Scenario 3's handler response to hardship reflects real vulnerability-handling practice (referral, no pitch, flag on file)
- [ ] **Scenario 4** — handler remains procedural throughout and makes no accusation of fraud
- [ ] **Fact-block consistency** — every reference number, amount and date in a fact block is said aloud in its script
