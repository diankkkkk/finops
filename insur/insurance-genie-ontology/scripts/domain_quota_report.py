#!/usr/bin/env python3
"""Report on the account domain quota and surface the safest candidates to free.

Why this exists: domains are an ACCOUNT-level resource shared by every demo in this account, and the
account is at its combined cap of 1000 domains and subdomains. This demo needs four subdomain slots.

This script **only reports**. It never deletes anything, and it never will — the domains belong to
other teams' demos, and deleting one could break a colleague's demo the day before they present
(NFR-06, ADR-0006). The point is to let a human decide in seconds with evidence in front of them.

    python3 scripts/domain_quota_report.py
    python3 scripts/domain_quota_report.py --need 4 --show 25

Signals used to rank a domain as disposable, weakest claim first:
  * throwaway name      - zz_*, test*, tmp*, probe*, foo/bar, dated auto-generated names
  * draft               - never published, so invisible to consumers either way
  * never touched       - update_time == create_time, i.e. created and abandoned
  * no owner            - neither a technical nor a business owner was ever assigned
  * empty metadata      - no subtitle and no description
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone

PROFILE_ARGS = ["--profile", os.environ["DATABRICKS_PROFILE"]] if os.environ.get("DATABRICKS_PROFILE") else []
CAP = 1000

THROWAWAY = re.compile(
    r"^(zz|z_|test|tst|tmp|temp|scratch|probe|foo|bar|baz|asdf|qwer|xxx|aaa|delete|dummy|sample|"
    r"demo_test|mytest|untitled|new domain|copy of)",
    re.I,
)
DATED_AUTONAME = re.compile(r"_\d{8}_[0-9a-f]{6}|_\d{4}-\d{2}-\d{2}", re.I)


def list_domains() -> list[dict]:
    out, token = [], None
    for _ in range(30):
        path = "/api/2.0/domains?page_size=1000" + (f"&page_token={token}" if token else "")
        raw = subprocess.run(
            ["databricks", "api", "get", path, *PROFILE_ARGS],
            capture_output=True, text=True).stdout
        try:
            d = json.loads(raw or "{}")
        except json.JSONDecodeError:
            sys.exit(f"could not list domains:\n{raw[:400]}")
        batch = d.get("domains") or []
        out.extend(batch)
        token = d.get("next_page_token")
        if not token or not batch:
            break
    return out


def age_days(ts: str | None) -> int | None:
    if not ts:
        return None
    try:
        t = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        return (datetime.now(timezone.utc) - t).days
    except Exception:                                            # noqa: BLE001
        return None


def score(d: dict) -> tuple[int, list[str]]:
    """Higher score = weaker claim on its slot. Returns (score, reasons)."""
    tag = d.get("tag_key") or ""
    pts, why = 0, []
    if THROWAWAY.match(tag):
        pts += 40
        why.append("throwaway name")
    if DATED_AUTONAME.search(tag):
        pts += 30
        why.append("auto-generated name")
    if d.get("effective_draft"):
        pts += 20
        why.append("draft (unpublished)")
    if d.get("create_time") and d.get("create_time") == d.get("update_time"):
        pts += 15
        why.append("never edited after creation")
    if not d.get("technical_owner_ids") and not d.get("business_owner_ids"):
        pts += 10
        why.append("no owner assigned")
    if not (d.get("subtitle") or "").strip() and not (d.get("description") or "").strip():
        pts += 10
        why.append("no subtitle or description")
    a = age_days(d.get("update_time"))
    if a is not None and a > 180:
        pts += 10
        why.append(f"untouched {a}d")
    return pts, why


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--need", type=int, default=4, help="slots this demo needs")
    ap.add_argument("--show", type=int, default=20, help="candidates to list")
    args = ap.parse_args()

    domains = list_domains()
    tops = [d for d in domains if not d.get("parent_domain_id")]
    subs = [d for d in domains if d.get("parent_domain_id")]
    drafts = [d for d in domains if d.get("effective_draft")]

    print("=" * 84)
    print("ACCOUNT DOMAIN QUOTA")
    print("=" * 84)
    print(f"  in use            {len(domains)} / {CAP}   (top-level {len(tops)}, subdomains {len(subs)})")
    print(f"  free              {max(CAP - len(domains), 0)}")
    print(f"  needed by demo    {args.need}   (Acme Mutual/P&C Underwriting, Claims, Actuarial, Reinsurance)")
    print(f"  in DRAFT state    {len(drafts)}   (invisible to consumers regardless)")
    print()
    print("  Note: subdomains count against the SAME cap as top-level domains. Per")
    print("  docs.databricks.com/aws/en/resources/limits the 'Discover Page / Domain' limit is marked")
    print("  Fixed = Yes, so there is no standard account-team increase path; the documented value")
    print("  (300) is stale against the enforced value (1000).")

    ranked = sorted(((*score(d), d) for d in domains), key=lambda t: -t[0])
    ranked = [(s, w, d) for s, w, d in ranked if s >= 40]

    print()
    print("=" * 84)
    print(f"WEAKEST CLAIMS ON A SLOT  —  top {min(args.show, len(ranked))} of {len(ranked)} scoring >= 40")
    print("=" * 84)
    print("These belong to OTHER teams' demos. This script will not delete them and neither will the")
    print("agent. Shown so a human can decide quickly, with evidence.")
    print()
    for s, why, d in ranked[: args.show]:
        kind = "sub " if d.get("parent_domain_id") else "top "
        print(f"  [{s:>3}] {kind}{(d.get('tag_key') or '')[:56]:56}")
        print(f"        {d.get('domain_id')}  ·  {', '.join(why)}")

    print()
    print("=" * 84)
    print("OPTIONS")
    print("=" * 84)
    print(f"  1. Free {args.need} slot(s) from the list above, then re-run notebook 05. Fastest path.")
    print("  2. Ask the team owning Discover / Unity Catalog semantics to raise the account cap.")
    print("  3. Run notebook 05 with fail_on_quota=false: everything else builds, and the app renders")
    print("     the intended subdomain hierarchy labelled 'not yet provisioned' (honest, but O7/O8")
    print("     are described rather than demonstrated).")
    print()
    print("  To delete one (a human should run this, having checked it is genuinely disposable):")
    print("     databricks api delete /api/2.0/domains/<domain_id> --profile <profile>")
    return 0


if __name__ == "__main__":
    sys.exit(main())
