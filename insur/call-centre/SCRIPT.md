# Demo script (~5–7 minutes)

Open the `claims-call-centre` app and log in with Databricks SSO. (Full operator notes:
[DEMO-RUNBOOK.md](DEMO-RUNBOOK.md).)

**One-sentence pitch:** "Every utterance the customer speaks becomes governed, explainable
guidance for the handler in real time — and the same data is analytics seconds later, on one
Databricks platform."

## Flow

1. **Scenario 3 (Karen).** Press **Start**. Before she finishes, Customer 360 populates —
   policies, the break-in claim, six prior interactions. *"It already knows her."*
2. Let it run. Karen mentions **job loss** → a **vulnerability flag** appears in the
   transcript header; the risk card tells the handler what to do (`VUL 3.1`).
3. She asks about renewal → a product card appears **with an amber advisory**. Click
   **Why?** → the reasoning trace: candidates, scores, guardrails fired.
4. Click **Dismiss**. *"AI advised, the human decided, and both are logged."*
5. **Management view** → guardrail audit shows `vulnerability_warning` fired once, then
   dismissed — the Consumer-Duty evidence. Compliance tab shows the quote with PII masked by
   `ai_mask`.
6. **Scenario 2 (Alan)** for contrast: no flags, Home Emergency at 0.95 because of a boiler
   failure two years ago. Same engine, opposite behaviour — the context guardrail at work.
7. **Ask the assistant:** *"is trace and access covered and what is the limit?"* → cites
   `EOW 2.4`, £10,000 for Premier, in a few seconds.

## Platform talk-tracks (click to prove)

- **View as → Liam (engineer):** opens *AI functions in action* — `ai_transcribe` (audio →
  transcript), `ai_classify`, `ai_analyze_sentiment`, `ai_extract`, `ai_mask`, `ai_summarize`,
  all plain SQL.
- **Architecture button (or View as → James/CDO):** full solution diagram; **hover** any
  component for what it does, **click** to open the real resource in the workspace.
- **Guided tour** button: a spotlighted walkthrough of the whole cockpit that ends by
  starting a call.

## Reset

Use **Reset** (↺) to replay, or pick another scenario from the Call dropdown.
