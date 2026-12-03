#!/usr/bin/env python3
"""Record the fraud false-decline demo run of show as a captioned video.

Drives the app in headless Chromium through RUNBOOK section 5 (Beats 1 to 4 and the Genie close), burns a caption bar
into the page from scripts/video_captions.yml, and writes an MP4 (WebM if ffmpeg is missing).

Local mock run (start the server first, see scripts/README-video.md):
    uv run --with playwright --with pyyaml python scripts/record_video.py --url http://127.0.0.1:8765

Live run, a person approves in the room (records through Beat 3 only):
    uv run --with playwright --with pyyaml python scripts/record_video.py --url https://APP --no-approve

Live run, the script approves (changes live routing; reset the demo afterwards):
    uv run --with playwright --with pyyaml python scripts/record_video.py --url https://APP \
        --approve-live --token-cmd "<command that prints a bearer token>"
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import urlparse

import yaml
from playwright.sync_api import Page, sync_playwright

REPO = Path(__file__).resolve().parents[1]
DEFAULT_CAPTIONS = Path(__file__).resolve().parent / "video_captions.yml"
DEFAULT_OUT = REPO / "docs" / "video" / "fraud-false-decline-demo.mp4"
DEFAULT_URL = "http://127.0.0.1:8765"
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}
VIEW = {"width": 1920, "height": 1080}

STEP_MS = 20_000  # per-action wait
MIN_HOLD_S = 5.0  # no caption leaves the screen sooner than this (at pace 1.0)
BASE_HOLD_S = 2.0
SECONDS_PER_WORD = 0.6  # reading speed for on-screen text

CAPTION_JS = """
({label, text}) => {
  if (!document.getElementById('vid-caption-style')) {
    const s = document.createElement('style');
    s.id = 'vid-caption-style';
    s.textContent = `
      #vid-caption{position:fixed;left:0;right:0;bottom:0;z-index:2147483647;pointer-events:none;
        background:rgba(27,49,57,0.94);color:#fff;font-family:Inter,Helvetica,Arial,sans-serif;
        padding:22px 64px 26px;box-sizing:border-box;border-top:6px solid #FF3621;min-height:150px;}
      #vid-caption .vc-label{font-size:20px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;
        color:rgba(255,255,255,0.75);margin-bottom:8px;}
      #vid-caption .vc-text{font-size:30px;line-height:1.35;}`;
    document.head.appendChild(s);
  }
  let bar = document.getElementById('vid-caption');
  if (!bar) {
    bar = document.createElement('div');
    bar.id = 'vid-caption';
    bar.innerHTML = '<div class="vc-label"></div><div class="vc-text"></div>';
    document.body.appendChild(bar);
  }
  bar.querySelector('.vc-label').textContent = label;
  bar.querySelector('.vc-text').textContent = text;
  return true;
}
"""


def load_captions(path: Path, pace: float) -> dict[str, tuple[str, str, float]]:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    steps = data.get("steps") or {}
    out: dict[str, tuple[str, str, float]] = {}
    for key, entry in steps.items():
        text = str(entry.get("text", "")).strip()
        if not text:
            raise SystemExit(f"caption '{key}' has no text in {path}")
        label = str(entry.get("label", "")).strip()
        if "hold" in entry:
            hold = float(entry["hold"])
        else:
            hold = max(MIN_HOLD_S, BASE_HOLD_S + SECONDS_PER_WORD * len(text.split()))
        out[key] = (label, text, hold * pace)
    required = {
        "opening", "feed", "beat1", "beat2_sources", "beat2_comparison", "beat3_agent", "beat3_numbers",
        "beat4_approve", "beat4_next", "close_genie", "close_offer",
    }
    missing = required - out.keys()
    if missing:
        raise SystemExit(f"captions file is missing keys: {sorted(missing)}")
    return out


class Scenes:
    """Shows one caption at a time and holds it for its dwell time while the actions run."""

    def __init__(self, page: Page, captions: dict[str, tuple[str, str, float]]):
        self.page = page
        self.captions = captions
        self.t0 = time.monotonic()

    def scene(self, key: str, *actions) -> None:
        label, text, hold = self.captions[key]
        print(f"[{time.monotonic() - self.t0:6.1f}s] {key}", flush=True)
        self.page.evaluate(CAPTION_JS, {"label": label, "text": text})
        started = time.monotonic()
        for action in actions:
            action()
        remaining = hold - (time.monotonic() - started)
        if remaining > 0:
            self.page.wait_for_timeout(int(remaining * 1000))

    def pause(self, seconds: float) -> None:
        self.page.wait_for_timeout(int(seconds * 1000))


def nav(page: Page, label: str) -> None:
    link = page.get_by_role("link", name=label, exact=True)
    if link.count() == 0:
        link = page.get_by_text(label, exact=True)
    link.first.click()


def record(args: argparse.Namespace, approve: bool, captions: dict[str, tuple[str, str, float]],
           rec_dir: Path, headers: dict[str, str]) -> Path:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            viewport=VIEW,
            record_video_dir=str(rec_dir),
            record_video_size=VIEW,
            extra_http_headers=headers or None,
        )
        page = context.new_page()
        video = page.video
        scenes = Scenes(page, captions)
        try:
            run(page, scenes, args, approve)
        except Exception:
            shot = rec_dir / "error.png"
            try:
                page.screenshot(path=str(shot))
                print(f"error screenshot: {shot}", file=sys.stderr)
            except Exception:
                pass
            raise
        finally:
            context.close()
            browser.close()
        return Path(video.path())


def run(page: Page, s: Scenes, args: argparse.Namespace, approve: bool) -> None:
    timeout = STEP_MS
    base = args.url.rstrip("/")

    # Opening and feed.
    page.goto(base + "/", wait_until="domcontentloaded")
    page.get_by_test_id("feed-table").wait_for(timeout=timeout)
    s.scene("opening")
    s.scene("feed")

    # Beat 1: open the hero row. Prefer the first flagged decline in the Waiting-on-you queue; if the queue does
    # not list one (the mock queue lists only the proposal), use the newest declined hero row in the feed.
    queue_hero = page.get_by_test_id("queue-false_decline").first
    feed_hero = page.locator('[data-testid^="feed-row-"][data-cohort="declined"]').first
    page.locator('[data-testid="waiting-queue"][data-state="answered"]').wait_for(timeout=timeout)
    if queue_hero.count() > 0 and queue_hero.is_visible():
        hero = queue_hero
    else:
        hero = feed_hero
    hero.wait_for(state="visible", timeout=timeout)

    def open_hero():
        s.pause(1.2)
        hero.click()
        page.get_by_test_id("case-card").wait_for(timeout=timeout)

    s.scene("beat1", open_hero)

    # Beat 2: Show data sources on, then off; then Comparison.
    toggle = page.get_by_test_id("reveal-toggle").first

    def sources_on():
        toggle.click()
        s.pause(5.0)

    def sources_off():
        toggle.click()
        s.pause(0.8)

    s.scene("beat2_sources", sources_on, sources_off)

    def open_comparison():
        nav(page, "Comparison")
        page.get_by_test_id("comparison-table").wait_for(timeout=timeout)
        s.pause(1.0)

    s.scene("beat2_comparison", open_comparison)

    # Beat 3: the agent dock, then Review the change.
    def open_review():
        nav(page, "Feed")
        page.get_by_test_id("feed-table").wait_for(timeout=timeout)
        dock = page.get_by_test_id("agent-dock")
        dock.wait_for(state="visible", timeout=timeout)
        s.pause(1.2)
        dock.get_by_text("Review the change", exact=True).first.click()
        page.get_by_test_id("proposal-card").wait_for(timeout=timeout)

    s.scene("beat3_agent", open_review)
    s.scene("beat3_numbers", lambda: page.get_by_test_id("replay-net").wait_for(timeout=timeout))

    if not approve:
        print("Stopping after Beat 3 (no approval clicked). Beat 4 and the Genie close are not recorded.", flush=True)
        return

    # Beat 4: approve (card button, then the confirm dialog), then send and watch the next authorization.
    def approve_change():
        card = page.get_by_test_id("checkpoint-card")
        card.get_by_role("button", name="Approve routing change", exact=True).click()
        dialog = page.get_by_role("dialog", name="Approve this routing change?")
        dialog.get_by_role("button", name="Approve routing change", exact=True).click()
        page.get_by_test_id("approved").wait_for(timeout=timeout)
        s.pause(1.0)

    s.scene("beat4_approve", approve_change)

    def send_next():
        page.get_by_test_id("inject-next").click()
        s.pause(2.0)
        page.get_by_role("button", name="Watch the next authorization in the feed").click()
        page.get_by_test_id("feed-table").wait_for(timeout=timeout)

    s.scene("beat4_next", send_next)

    # Close: one Genie question in Ask about this, wait for the answer (capped).
    def ask_genie():
        nav(page, "Comparison")
        page.get_by_test_id("ask-panel").wait_for(timeout=timeout)
        box = page.get_by_test_id("ask-input")
        box.click()
        box.press_sequentially(GENIE_QUESTION, delay=35)
        page.get_by_test_id("ask-send").click()
        answer = page.get_by_test_id("ask-answer").or_(page.get_by_test_id("ask-error")).first
        try:
            answer.wait_for(timeout=args.genie_timeout * 1000)
        except Exception:
            print(f"Genie answer not seen within {args.genie_timeout}s; continuing.", file=sys.stderr, flush=True)

    s.scene("close_genie", ask_genie)
    s.scene("close_offer")


GENIE_QUESTION = "How many good customers did the approved change stop declining, and did we still catch the fraud?"


def token_header(cmd: str | None) -> dict[str, str]:
    if not cmd:
        return {}
    res = subprocess.run(cmd, shell=True, capture_output=True, text=True, check=False)
    token = res.stdout.strip()
    if res.returncode != 0 or not token:
        raise SystemExit("--token-cmd did not print a token (non-zero exit or empty output)")
    return {"Authorization": f"Bearer {token}"}


def convert(webm: Path, out: Path) -> Path:
    if shutil.which("ffmpeg") is None:
        dest = out.with_suffix(".webm")
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(webm), dest)
        print("ffmpeg not found: kept WebM at", dest)
        return dest
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error", "-i", str(webm),
        "-c:v", "libx264", "-preset", "slow", "-crf", "22", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", "-an", str(out),
    ]
    subprocess.run(cmd, check=True)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", default=DEFAULT_URL, help="app base URL (default: local mock server)")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT, help="output MP4 path (WebM if no ffmpeg)")
    ap.add_argument("--captions", type=Path, default=DEFAULT_CAPTIONS, help="captions YAML")
    ap.add_argument("--no-approve", action="store_true", help="stop after Beat 3; a person approves live")
    ap.add_argument("--approve-live", action="store_true",
                    help="allow clicking Approve on a non-local URL (changes live routing)")
    ap.add_argument("--token-cmd", help="shell command printing a bearer token, sent as Authorization")
    ap.add_argument("--genie-timeout", type=int, default=120, help="seconds to wait for the Genie answer")
    ap.add_argument("--pace", type=float, default=1.8, help="multiply caption hold times (1.8 gives about 6 minutes)")
    args = ap.parse_args()

    host = urlparse(args.url).hostname
    is_local = host in LOCAL_HOSTS
    if args.no_approve:
        approve = False
    elif is_local:
        approve = True
    elif args.approve_live:
        approve = True
        print("WARNING: --approve-live on a live URL. Approve changes live routing (routing version 2 for three "
              "segments) and Send the next authorization writes a live authorization. Run a demo reset after this "
              "video.", file=sys.stderr, flush=True)
    else:
        approve = False
        print("REFUSING to click Approve on a live URL without --approve-live. Stopping after Beat 3.",
              file=sys.stderr, flush=True)

    captions = load_captions(args.captions, args.pace)
    headers = token_header(args.token_cmd)

    rec_dir = Path(tempfile.mkdtemp(prefix="fraud-video-rec-"))
    try:
        webm = record(args, approve, captions, rec_dir, headers)
        final = convert(webm, args.out)
    finally:
        shutil.rmtree(rec_dir, ignore_errors=True)
    print("wrote", final, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
