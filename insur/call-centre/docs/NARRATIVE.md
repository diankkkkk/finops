# The story

The narrative behind the demo — usable as the storyline for a presentation, the intro to
an enablement session, or the "why this matters" framing in a conversation. All data is
fully synthetic; "Northbrook Insurance" and every customer, policy, and claim are fictional.

## The call centre everyone has, and no one likes

A customer calls their insurer after a burst pipe. They wait, then explain the whole thing
again to a handler who has never seen their file. The handler scrambles between a policy
PDF, a claims system, and three browser tabs, half-listening while hunting for whether
"trace and access" is covered. The customer, already stressed, gets more frustrated. After
the call, the handler spends several minutes writing it up. None of what just happened —
the words, the sentiment, the missed cue that this customer is financially vulnerable — is
ever looked at again. Across the industry, **more than 95% of call-centre conversation data
is never analysed.**

The usual fixes are point tools: a transcription vendor here, a separate analytics product
there, a bolt-on CRM. Each adds a silo, a licence, and a lag. Insight, when it arrives,
arrives a week late and in a different system from where the work happens.

## What changes

**Northbrook Insurance** runs the same claims call centre on Databricks — and the
difference is that the platform does two things at once, on one governed foundation:

- **In the moment**, it helps the handler on the live call.
- **At scale**, the very same data becomes analytics for supervisors and compliance seconds
  later.

No second system. No ETL between them. One copy of the truth, governed end to end by Unity
Catalog.

## A call, start to finish

The handler, **Lily**, takes a call. Before the customer has finished their first sentence,
the console has already verified their identity from what they said — and the full
**Customer 360** appears: their policy, the open claim, and six prior interactions stitched
into one journey across phone, chat, and email. *She never asks them to repeat anything.*
That's the "it already knows me" moment that turns a defensive call into a cooperative one.

As the customer speaks, five specialist agents read every utterance — working out why
they're calling, how they feel, whether there's a fraud or vulnerability signal, and what
their policy actually covers. A decision engine weighs the options, applies six compliance
guardrails, and surfaces **one clear next-best-action card** — with a confidence score, the
exact policy clause it's based on, and a **"Why?"** trace Lily can open to see precisely how
the system reached it. When she has a question, she asks the assistant in plain English and
gets the answer *with the clause cited*, in seconds.

The demo makes the hard part visible with four deliberately different calls:

- **Rachel** chases a leak claim that's breached its SLA. The system offers resolution help
  — and **no product pitch**, because a guardrail suppresses selling during a service
  failure.
- **Alan** asks about storm cover; the engine surfaces Home Emergency at high confidence,
  grounded in a boiler call from two years ago that Alan never mentioned and the handler
  never saw.
- **Karen** mentions she's lost her job. A **vulnerability flag** appears. When a renewal
  product would normally be suggested, it's shown **with an advisory** — *the AI advises,
  the human decides, and the decision is logged.* That one interaction is Consumer-Duty
  evidence.
- **Vincent** pressures for a fast payout to a changed account without verifying himself.
  The risk agent raises **fraud signals**, routed internally — the customer can't tell.

When the call ends, the wrap note is already drafted. Lily edits a line and moves on.

## The same data, seconds later

Everything the call just generated has already landed in the lakehouse. **Michael**, the
call-centre manager, sees live volume, sentiment, and complaint flags, and can coach from
per-agent metrics. **Olivia** in compliance opens the vulnerability evidence — every flagged
quote with personal data automatically masked by `ai_mask` — alongside a guardrail audit
showing exactly what fired and what the handler did next. And anyone can simply **ask
Genie** in plain English: *"How many product suggestions were shown with a vulnerability
warning?"* — and get the answer, with the SQL, instantly.

## What each stakeholder gets

The same solution answers a whole room. **Lily** gets less admin and answers she can trust.
**Michael** gets a live operations view. **Olivia** gets provable fair treatment. **Priya**
in CX connects sentiment to product issues to outcomes. **James**, the CDO, gets one
governed platform with lineage and masking end to end instead of five vendors to reconcile.
And **Liam**, the engineer, builds it with prebuilt SQL AI functions — `ai_transcribe`,
`ai_classify`, `ai_analyze_sentiment`, `ai_mask`, `ai_summarize` — called directly in SQL,
running serverlessly with nothing to host.

## Why it's a platform story, not a point solution

Every capability — transcription, streaming enrichment, grounded retrieval, agents,
real-time serving, governance, and BI — is native to one platform. The voice of the customer
becomes insight, efficiency, and trust on a single governed foundation. And because it's a
foundation, the same architecture extends across the claims lifecycle — fraud, collections,
onboarding — not just the call centre.

**That's why Databricks, and that's why now.**
