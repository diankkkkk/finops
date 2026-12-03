# First load and skeletons, 2026-11-08 (certify 2, local visual check)

Harness (not committed; recreated under /tmp for this check):

- Build: `apx build` in `app/`, output in `app/src/fraud_false_decline_demo/__dist__`. The build rewrote `package.json`,
  `bun.lock` and `lib/api.ts`; those were restored before commit.
- Stub: a node server at `/tmp/ffd-visual/serve.mjs` serves the built UI and answers `/api/*` from
  `ui/test/api-snapshot.json` (the same key map the vitest harness uses). It holds the paths listed in
  `/tmp/ffd-visual/hold.json` open, so the route's skeleton stays on screen. A fresh stub starts for each capture, so held
  sockets from one capture cannot fill the browser's per-host pool.
- Browser: agent-browser, headed, no CDP, session `ffd-cert2`, `set viewport 1440 900` or `1280 900`. Dark is the kit's
  `.dc-dark` class added to every `.dc-root`, as the earlier busy-states check did.
- No backend, no workspace, no login.

Files:

- `feed-skel-light-1440.png`, `feed-skel-dark-1440.png`, `feed-skel-dark-1280.png`: the feed while its read is held. The count
  placeholder sits inline on the summary line; the feed card reserves eight rows.
- `feed-loaded-light-1440.png`: the feed loaded (40 rows; the card grows past the reserved eight).
- `comparison-skel-light-1440.png`, `comparison-skel-dark-1440.png`, `comparison-skel-light-1280.png`: the T4 headline above the
  body (two-line skeleton while its reads are held, real text once they land), then the summary card (four figure columns),
  the matrix head, the toolbar and the table skeleton.
- `comparison-loaded-light-1440.png`, `comparison-loaded-dark-1440.png`: the loaded comparison.
- `proposals-skel-light-1440.png`, `proposals-skel-dark-1440.png`, `proposals-skel-light-1280.png`: the Run-now bar shows at
  once above the proposal skeleton.
- `proposals-loaded-light-1440.png`: the loaded proposal.
- `auth-skel-light-1440.png`, `auth-skel-dark-1440.png`, `auth-skel-light-1280.png`: the authorization skeleton (head, verdict,
  six rail rows with the loaded heights, actions).
- `auth-loaded-light-1440.png`: the loaded authorization.
- `approve-busy-light-1440.png`: the checkpoint's "Approving..." held on the approve POST; the spinner clears its label.

Measured (element top and height, px, light theme, from `getBoundingClientRect` before and after):

| Route | Region | Skeleton | Loaded | Note |
|---|---|---|---|---|
| comparison, 1440 | cohort card | y 217, h 158 | y 217, h 164 | headline line at y 192 in both |
| comparison, 1440 | table card | y 508, h 197 | toolbar y 465, table y 514 | toolbar is in the skeleton |
| comparison, 1280 | cohort card | y 217, h 158 | y 217, h 182 | label wraps to two lines at 1280 only |
| proposals, 1440 | card | y 270, h 753 | y 270, h 737 | Run-now bar at y 78 in both |
| authorization, 1440 | card | y 190, h 796 | y 190, h 786 | rail row heights as loaded |
| feed, 1440 | card | y 579, h 304 | y 579, h 1553 | the card grows with the rows; the head does not move |

Fonts: DM Sans 400, 500, 600, 700 and DM Mono 400 load from the build's own `/assets` (woff2). The preload fetched the DM Sans
400 latin file before the stylesheet asked for it. The built CSS has no `fonts.googleapis.com` reference.

Contrast, dark theme, against the page background (`.dc-root` `rgb(11, 32, 38)`): `.ffd-quiet` text 5.4:1, `.ffd-sub` 7.7:1,
title 15.7:1. Lower readings from the probe came from translucent card layers that the probe did not blend; they are not
the page's text contrast.

Busy button: the spinner ends 3.6 px before "Approving..." after the Fraud-side rule (1.7 px before it).
