# Copy pass, 2026-11-09 (local visual check)

Build: the copy-pass worktree UI (`feat/copy-pass`, from `ffc73a2` plus the copy commits), `vite build` to `/tmp`, served by a
stub node server with no backend and no workspace. `/api/me` and every read the recorded UI snapshot knows answer from it; the
rest settle as 404. Browser: agent-browser, headed, no CDP, its own session. Viewport 1440 px. Dark is the kit's `.dc-dark`
class added to every `.dc-root`. Data is the recorded mock fixture (`mock data` chip in the top bar).

- `feed-light.png`, `feed-dark.png`: the feed with the waiting-on-you queue. The feed sub-line is now one lead sentence and one
  basis sentence. The next-step column is the backend's label ("Review the change"), not changed here.
- `comparison-light.png`, `comparison-dark.png`: the headline, the segment table and the T4 tiles. The route line is a finding
  now, not an imperative; the button reads "Review the proposal".
- `proposals-light.png`, `proposals-dark.png`: the routing proposal from the top. The rail's labels and sentences are shorter;
  the sub-line ends "Nothing changes until an approver decides."
- `approve-light.png`, `approve-dark.png`: the approve card on its own. Title, one line of who drafted it, one line of what
  approval does, then the verb buttons. Approval refusals and the record read in the same plain words.
- `auth-light.png`, `auth-dark.png`: the authorization detail. The decision sentence and the cost line are unchanged in meaning.

Checked by eye at 1440 px: the feed sub-line sits on one row; the proposal rail and the approve card render without overflow in
light and dark. Contrast was not measured. Not captured here: the dock's cold-start status and the budget dialog (their copy is
covered by the guard and the unit tests).
