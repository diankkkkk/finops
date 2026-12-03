# Loading states, 2026-11-06 (local visual check)

Harness: `vite build` of the Fraud UI with an out-of-repo config (`/tmp/ffd-approvecard-visual/vite.visual.config.mjs`), served by
a stub node server (`serve2.mjs`). The stub answers `/api/me` from the recorded UI snapshot, serves `/api/warm` from a control
file (each capture sets the wake's stages), holds three reads (proposals, routing, queue) so the region keeps waiting, and
settles every other read as 404. No backend, no workspace. Browser: agent-browser, headed, no CDP. Dark is the kit's `.dc-dark`
class added to every `.dc-root` (the shell and the kit's root inside it). Widths: 1932 px and 1200 px windows, and 1280 px.

- `skeleton-1s-light.png`, `skeleton-1s-dark.png`: the proposal skeleton on a warm load, shaped like the final layout: the head
  (eyebrow, title, meta, agent chip and pill), the card with its label column and two-line rows, the three-column segment table,
  and the approval box with two button blocks. The page bar is the 2 px line on the top edge.
- `staged-midway-light.png`, `staged-midway-dark.png`: a cold start after two seconds, at the default width. The status is the mark
  and the stage dots; the label is visually hidden under 1280 px (still announced). Compute done, data active, desk pending.
- `staged-midway-1280.png`: the same state at 1280 px. The label shows, right-aligned against "Show data sources" with the bar's
  14 px gap, vertically centred on the bar.
- `staged-failed-light.png`, `staged-failed-dark.png`: after the 30 s limit, under 1280 px: "Couldn't reach the data." wraps to two
  lines with Retry under it, clear of the nav and the controls.
- `loaded-light.png`, `loaded-dark.png`: the final page. No status, no bar, no busy regions. The skeleton's geometry matches it.

Not captured in this round: the feed, comparison, authorization and dossier skeletons (built to the same rule; to check next).
The shimmer is a slow sweep, so a still frame shows only its position.
