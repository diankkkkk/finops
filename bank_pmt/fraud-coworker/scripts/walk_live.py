"""Walk beats 1 to 3 on the deployed live app, on the real hero case, and screenshot each screen with the
data-sources toggle off and on.

The hero case comes from `POST /api/feed/inject-next`: the endpoint scores the recorded pick from
`fraud_ops.injector_pick` and the app appends it to `fraud_ops.feed_event` (`injected = true`). No mock authorization id is
used. Approve stays out of the walk: it never clicks an approve control and never calls an approve route, so the
proposal is still pending afterward (beat 4 and AC-15 are the parent's).

The inject is a write through the app (one feed row). The integrator runs this, not a lane:
    uv run --with playwright python scripts/walk_live.py -p disputes-demo \
        --url https://<demo-app-url>
Exit 1 when the inject fails, a screen does not reach its ready text, or banned text shows on a screen.
"""
import argparse
import datetime as dt
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Vendor and product names, raw enums, narration words that the copy rules forbid, and the em dash.
BANNED = re.compile(
    r"mastercard|visa\b|plaid|early warning|\bEWS\b|decision intelligence|\bDI\b|network_di|issuer_inhouse"
    r"|live from|went through|goes through|approved live|under your identity|\u2014",
    re.I,
)
# Beats 1 to 3: (name, path, ready text). The path is filled from the hero case.
BEATS = (
    ("1-feed", "/", "Latest authorizations"),
    ("1-detail", "/auth/{authorization_id}", "Why "),
    ("2-comparison", "/comparison?segment={segment_code}", "Route by segment"),
    ("3-proposals", "/proposals", "Proposals"),
)
TOGGLE = "Show data sources"


def token(profile: str) -> str:
    out = subprocess.check_output(["databricks", "auth", "token", "-p", profile])
    return json.loads(out)["access_token"]


def hero_case(inject: dict) -> dict:
    """The fields the walk needs from an InjectOut body. Every value is a record field."""
    item = inject["item"]
    response = item["response"]
    return {
        "pick_id": inject["pick_id"],
        "authorization_id": item["request"]["authorization_id"],
        "segment_code": response["segment_code"],
        "routing_version": response["routing_version"],
        "recommendation": response["recommendation"],
        "picked_at": inject["picked_at"],
    }


def banned(text: str) -> list[str]:
    return sorted({m.group(0) for m in BANNED.finditer(text)})


def paths(case: dict) -> list[tuple[str, str, str]]:
    return [(name, path.format(**case), ready) for name, path, ready in BEATS]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", required=True, help="The deployed app URL")
    ap.add_argument("-p", "--profile", default="disputes-demo")
    ap.add_argument("--out", type=Path, default=ROOT / "docs" / "screenshots" / dt.date.today().isoformat() / "walk-live")
    args = ap.parse_args(argv)

    from playwright.sync_api import sync_playwright

    url = args.url.rstrip("/")
    args.out.mkdir(parents=True, exist_ok=True)
    report: dict = {"url": url, "screens": [], "logs": []}
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={"width": 1440, "height": 900},
                                  extra_http_headers={"Authorization": f"Bearer {token(args.profile)}"})
        inject = ctx.request.post(f"{url}/api/feed/inject-next")
        report["inject_status"] = inject.status
        if inject.status != 200:
            report["inject_error"] = inject.text()[:400]
            print(json.dumps(report, indent=1))
            return 1
        case = report["hero"] = hero_case(inject.json())

        page = ctx.new_page()
        page.on("console", lambda m: report["logs"].append(f"{m.type}: {m.text}") if m.type in ("error", "warning") else None)
        page.on("response", lambda r: report["logs"].append(f"HTTP {r.status} {r.url}") if r.status >= 400 else None)
        for name, path, ready in paths(case):
            for toggle in ("off", "on"):
                page.goto(url + path, wait_until="networkidle")
                page.wait_for_timeout(1500)
                if toggle == "on":
                    page.get_by_role("button", name=TOGGLE).click()
                    page.wait_for_timeout(800)
                text = page.inner_text("body")
                page.screenshot(path=str(args.out / f"{name}-{toggle}.png"), full_page=True)
                report["screens"].append({"screen": name, "path": path, "toggle": toggle,
                                          "ready": ready.lower() in text.lower(),
                                          "hero_shown": str(case["authorization_id"]) in text,
                                          "banned": banned(text)})
        # Beat 3 ends at the pending proposal: list its controls, click none of them.
        report["proposal_buttons"] = [t.strip() for t in page.locator("button").all_inner_texts() if t.strip()]
        browser.close()

    (args.out / "report.json").write_text(json.dumps(report, indent=1))
    print(json.dumps(report, indent=1))
    bad = [s for s in report["screens"] if not s["ready"] or s["banned"]]
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
