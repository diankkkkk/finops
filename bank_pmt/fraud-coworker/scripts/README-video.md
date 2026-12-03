# Captioned screen capture for the fraud false-decline demo

`scripts/record_video.py` drives the app in headless Chromium through RUNBOOK section 5 (Feed, Beats 1 to 4, the
Genie close) and writes an MP4 at 1920x1080 with a caption bar burned into the page. Captions come from
`scripts/video_captions.yml`, which the owner edits. The script reads it at run time.

Dev-only tooling. It adds nothing to the app's runtime dependencies. Playwright and PyYAML come in through `uv run --with`.

## Local mock run (test or rehearsal)

Start the mock server yourself, then record against it:

```bash
cd app
FRAUD_DEMO_DATA=mock uv run uvicorn fraud_false_decline_demo.backend.app:app --host 127.0.0.1 --port 8765
# in another shell, from the repo root:
uv run --with playwright --with pyyaml python scripts/record_video.py --url http://127.0.0.1:8765 \
    --out docs/video/fraud-false-decline-demo.mp4
```

Build the UI first with `cd app && uv run apx build`.
Restart the server before each run. A run approves a change, and the mock keeps that state until restart.

## Live final build

Two modes. Both need the run to start on a clean demo (reset first).

**A person approves live** (the script records through Beat 3 and stops; the presenter does Beat 4 in the room):

```bash
uv run --with playwright --with pyyaml python scripts/record_video.py --url https://APP_URL --no-approve
```

**The script approves** (it clicks Approve and Send the next authorization on the live app):

```bash
uv run --with playwright --with pyyaml python scripts/record_video.py --url https://APP_URL \
    --approve-live --token-cmd "<command that prints a bearer token>"
```

`--approve-live` is required for any non-local URL. Without it the script refuses to click Approve and stops after
Beat 3. Approving changes live routing, so run a demo reset after the video.

## Flags

| Flag | Default | Meaning |
|------|---------|---------|
| `--url` | `http://127.0.0.1:8765` | App base URL |
| `--out` | `docs/video/fraud-false-decline-demo.mp4` | Output MP4 (WebM if ffmpeg is missing) |
| `--captions` | `scripts/video_captions.yml` | Caption copy |
| `--no-approve` | off | Stop after Beat 3 |
| `--approve-live` | off | Allow Approve on a non-local URL |
| `--token-cmd` | none | Shell command printing a bearer token, sent as `Authorization` |
| `--genie-timeout` | 120 | Seconds to wait for the Genie answer |
| `--pace` | 1.8 | Multiplies caption hold times. 1.8 gives about 6 minutes. |

## Notes

- Each caption holds for its dwell time (word count based, minimum 5 seconds at pace 1.0). A caption can carry an
  explicit `hold` in the YAML.
- The caption bar covers the bottom 150 px of the page.
- Playwright records no cursor. Clicks show as page changes only.
- On failure the script saves `error.png` in a temp folder and prints its path.
