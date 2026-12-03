# Join flow, 2026-11-09 (local visual check)

Harness (not committed): the Fraud UI built from this tree with `vite build` into `/tmp/ffd-join-visual/dist`, served by a node
stub on port 4181 (`/tmp/ffd-join-visual/serve.mjs`). `/api/me` comes from the recorded snapshot with `runs_on` on; the run
routes (`/api/runs/mine`, `/api/runs/join`) answer from a control file per capture. No backend, no workspace, no login. Browser:
agent-browser, headed, no CDP, session `ffd-join`. Dark is the kit's `.dc-dark` class added to each `.dc-root`.

Run chip (top bar, right cluster, after Show data sources):

- `owner-chip-light-1440.png`, `owner-chip-dark-1440.png`: an approver's open run. The mono run name, the end time, and the copy
  icon. The identity pill and the nav do not move when the chip appears (nav x 327, 382, 482 with and without it).
- `owner-chip-light-1280.png`, `owner-chip-dark-1280.png`: under 1360 px the end time is hidden so the copy icon clears the
  identity pill. The end time stays in the chip's tooltip.
- `joined-chip-light-1440.png`, `joined-chip-dark-1440.png`: a joined auditor, the hat first.

Account menu:

- `account-menu-owner-light-1440.png`, `account-menu-owner-dark-1440.png`: Join a run and Copy join link, with Start my run
  hidden while the run is open.
- `account-menu-copied-light-1440.png`: after Copy join link, the menu note reads "Link copied."

Join a run dialog:

- `join-empty-light-1440.png`: nothing typed. Join is disabled, "Choose a hat to join." shows under it, and the field's guidance
  reads "Ask your presenter to start a run and send you the join link."
- `join-invalid-light-1440.png`: text that is neither a join link nor a run name. "That run is not open. Ask your presenter for a
  new link."
- `join-prefilled-light-1440.png`: opened from a `?run=` link. The run name is filled in; no hat is chosen yet.
- `join-hat-light-1440.png`, `join-hat-dark-1440.png`: a hat chosen (Auditor, Viewer). Join is enabled.
- `join-hat-light-1280.png`, `join-hat-dark-1280.png`: the dialog at 1280 px, Co-approver chosen.

Copy that did not appear in the headless browser: the clipboard is denied there, so the chip shows "Copy failed" when the copy is
clicked for real. The "Link copied" captures stub `navigator.clipboard.writeText` for the screenshot only.
