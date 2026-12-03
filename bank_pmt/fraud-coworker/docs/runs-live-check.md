# Live check: runs, hats and two-person approval

One run, three people, about 15 minutes. It proves on the live app what the RUNS gate proves in code, plus the one piece no test has run live: a co-approver's approval on their own login.

- App: `https://<governed-app-url>` (get it with `databricks apps get fraud-desk-governed -p <profile>`; sign in as yourself)
- Spencer: run owner. Marc: auditor. Vidya: co-approver.
- Nothing here touches the bank's live record. Every change stays in Spencer's run, which ends on its own after 2 hours.
- Nobody types a run ID or needs a link. Joiners pick the open run from the list in **Join a run**.

## Steps

### 0. Joiners wait

Marc and Vidya: wait for Spencer's message that the run is open. Nothing to do before it, and no link is needed.

### 1. Spencer starts the run

1. Open the app. Account menu (top right): **Start my run**.
2. Wait about a minute.
3. Expect: the top bar shows the run chip, `run-1a2b3c4d · Ends 4:12 PM`, next to your name.
4. Check the chip names your run, then tell Marc and Vidya the run is open.
5. Optional: click the copy icon on the run chip. The link opens **Join a run** with your run already picked. The account menu's **Copy join link** does the same. Joiners do not need it.

### 2. Marc joins as auditor

1. Account menu (top right): **Join a run**. The dialog lists the open runs. With one run open it is picked for you; with several, pick Spencer's (`spencer.cook@databricks.com's run`, with its end time).
2. Pick the **Auditor** card (`Check the record. You cannot change it.`).
3. Click **Join**.
4. Expect: `Joining run-1a2b3c4d as auditor. This can take a few minutes.` in the dialog, then the answer. The join job can take a few minutes to start. If the dialog says the join has not been answered after a minute and a half, keep the dialog open. The answer replaces that line when it comes.
5. Expect: the top bar chip reads `Auditor · run-1a2b3c4d · Ends 4:12 PM`.
6. Screenshot the top bar.

### 3. Vidya joins as co-approver (before anyone approves)

1. Account menu: **Join a run**. Pick Spencer's run, then the **Co-approver** card (`A second approval on every change.`), click **Join**.
2. Expect: the top bar chip reads `Co-approver · run-1a2b3c4d · Ends 4:12 PM`.
3. Screenshot the top bar.

Vidya must be joined before Spencer approves in step 5. The approval rule locks at the first approval.

### 4. Marc tries to approve (must be refused)

1. Proposals. On the open proposal, click **Approve routing change** and confirm.
2. Expect, directly under the Approve buttons: `Refused. Your auditor hat can read this run, not change it. Routing is unchanged.` with the line `The approval broker refused it (approval_denied: auditor_hat).` Routing does not change.
3. Screenshot the refusal.

### 5. Spencer approves first

1. Proposals. **Approve routing change**, confirm.
2. Expect: the change is not live yet. The card says `Approved by spencer.cook@databricks.com. This run has a co-approver, so a second person must approve before routing changes.`
3. Tell Vidya right away. The second approval must come within 5 minutes.

### 6. Vidya approves second (within 5 minutes)

1. Proposals. **Approve routing change**, confirm.
2. Expect: the card turns to `Approved, and live` in Spencer's run.
3. Screenshot the card.

## Pass or fail

| # | Check | Pass when |
|---|---|---|
| 1 | Run starts | The top bar chip names the run |
| 2 | Auditor joins | Marc's top bar chip says `Auditor · run-… · Ends …` |
| 3 | Co-approver joins | Vidya's top bar chip says `Co-approver · run-… · Ends …` |
| 4 | Auditor refused | Marc's approval did not go through, routing unchanged |
| 5 | First approval waits | The card says a second person must approve |
| 6 | Second approval executes | `Approved, and live`, and the run's record names both Spencer and Vidya |

Check 6's record (both approvers in the run's audit) is read on the run's branch after the test. Spencer's session does that, read-only.

## If something fails

Send the screenshot and the exact text. Likely causes:

- `No run is open right now. Ask your presenter to start one.`: Spencer's run has not started, or it has ended. Start it (step 1), then reload and try again.
- `That run is not open. Ask your presenter for a new link.`: a ?run= link names a run that is not open. Ask Spencer for a new link, or pick the run from the list.
- `Your join has not been answered after a minute and a half.`: the join job has not served the request yet. Keep the dialog open; the answer replaces this line. If it never comes, ask Spencer whether the run is still open.
- Vidya's approval says it did not go through: the co-approver's own Lakebase sign-in or the SCIM check of the first approval failed. This is the check no test has run live.
- The window passed (more than 5 minutes between approvals): start again from step 5 on a new proposal.
- The proposals screen says `This is the bank's live record. Start your run or join one to approve.`: you have no run of your own yet. Start your run (step 1) first, then reload. Approving the live record is refused for anyone who is not an approver on it.

## Results

Screenshots go to `docs/screenshots/2026-11-06-runs-live-check/`, named by step (`2-marc-joined.png`, `4-marc-refused.png` and so on). One result line goes in `docs/coworker/live-runs.md`.
