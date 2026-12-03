#!/usr/bin/env python3
"""
Generate the synthetic dataset for the Claims Call Centre real-time demo.

Reads:
  docs/call-scripts/home-insurance-call-scripts.md   (dialogue + fact blocks)
  data/scenarios.json                                (structured customer/policy/claim data)
  data/product_catalog.json                          (add-on products + eligibility)

Writes to data/generated/:
  transcripts.json          utterance-level transcript with timing (replay harness input)
  transcripts.jsonl         same, one utterance per line (streaming source)
  c360_profile.json         Lakebase c360_profile read-model
  interaction_history.json  Lakebase interaction_history (cross-channel timeline)
  policies.json             policy records
  claims.json               claim records
  product_catalog.json      flattened catalog for Vector Search indexing
  eligibility_matrix.json   pre-computed product eligibility per hero customer
  elevenlabs_manifest.json  per-utterance render manifest for TTS
  validation_report.txt     consistency checks

Standard library only — no third-party dependencies.

Usage:
    python3 scripts/generate_synthetic_data.py
"""

import json
import os
import random
import re
import sys
from datetime import datetime, timedelta

# ---------------------------------------------------------------- paths

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS_MD = os.path.join(ROOT, "docs", "call-scripts", "home-insurance-call-scripts.md")
SCENARIOS = os.path.join(ROOT, "data", "scenarios.json")
CATALOG = os.path.join(ROOT, "data", "product_catalog.json")
OUT = os.path.join(ROOT, "data", "generated")

DEMO_TODAY = datetime(2026, 3, 9, 9, 0, 0)

# Utterance timing. Operator turns tend to run slightly longer than customer
# turns in these scripts, and the harness needs a 1-3s cadence (PDR US-G1).
WORDS_PER_SECOND = 2.6
MIN_UTTERANCE_SECONDS = 1.4
MAX_UTTERANCE_SECONDS = 9.0
INTER_TURN_GAP = 0.45

random.seed(20260309)  # reproducible demos


# ---------------------------------------------------------------- parsing

def parse_scripts(path):
    """Extract per-scenario dialogue turns from the markdown scripts.

    Turns live inside fenced code blocks and look like `SPEAKER: text`.
    Fact blocks (which start with `--- FACTS:`) are skipped -- the structured
    equivalents live in scenarios.json.
    """
    with open(path, encoding="utf-8") as fh:
        text = fh.read()

    scenarios = {}
    # Scenario headings look like:  # === SCENARIO 1: Escape of water ... ===
    heading_re = re.compile(r"^#\s*===\s*SCENARIO\s+(\d+)\s*:\s*(.+?)\s*===\s*$", re.M)
    headings = list(heading_re.finditer(text))

    for idx, match in enumerate(headings):
        num = int(match.group(1))
        title = match.group(2).strip()
        start = match.end()
        end = headings[idx + 1].start() if idx + 1 < len(headings) else len(text)
        body = text[start:end]

        turns = []
        for block in re.findall(r"```(.*?)```", body, re.S):
            if "--- FACTS:" in block:
                continue
            for line in block.splitlines():
                line = line.strip()
                m = re.match(r"^(OPERATOR|CUSTOMER):\s*(.+)$", line)
                if m:
                    turns.append({"speaker": m.group(1).lower(), "text": m.group(2).strip()})

        if turns:
            scenarios[num] = {"title": title, "turns": turns}

    return scenarios


def estimate_duration(text):
    """Approximate spoken duration of an utterance, in seconds."""
    words = len(text.split())
    seconds = words / WORDS_PER_SECOND
    # Numbers read aloud digit-by-digit take longer than their word count suggests.
    digits = sum(ch.isdigit() for ch in text)
    seconds += digits * 0.28
    return round(max(MIN_UTTERANCE_SECONDS, min(MAX_UTTERANCE_SECONDS, seconds)), 2)


# ---------------------------------------------------------------- transcripts

def build_transcripts(parsed, scenarios_cfg):
    """Assign call ids, sequence numbers and cumulative timing to every turn."""
    by_scenario = {c["scenario"]: c for c in scenarios_cfg["customers"]}
    transcripts = []
    flat = []

    for num in sorted(parsed):
        cfg = by_scenario.get(num)
        if cfg is None:
            print(f"  ! scenario {num} has no entry in scenarios.json, skipping")
            continue

        call_id = f"CALL-{num:03d}"
        claim_ref = cfg["claims"][0]["claim_reference"] if cfg.get("claims") else None
        started = DEMO_TODAY + timedelta(minutes=(num - 1) * 37)

        offset = 0.0
        utterances = []
        for seq, turn in enumerate(parsed[num]["turns"], start=1):
            duration = estimate_duration(turn["text"])
            utt = {
                "call_id": call_id,
                "seq": seq,
                "ts_offset_seconds": round(offset, 2),
                "ts": (started + timedelta(seconds=offset)).isoformat() + "Z",
                "duration_seconds": duration,
                "speaker": turn["speaker"],
                "text": turn["text"],
                "audio_file": f"{call_id.lower().replace('-', '')}_seq{seq:03d}_{turn['speaker']}.mp3",
            }
            utterances.append(utt)
            flat.append(utt)
            offset += duration + INTER_TURN_GAP

        transcripts.append({
            "call_id": call_id,
            "scenario": num,
            "scenario_title": parsed[num]["title"],
            "customer_id": cfg["customer_id"],
            "customer_name": cfg["name"],
            "claim_reference": claim_ref,
            "started_at": started.isoformat() + "Z",
            "total_duration_seconds": round(offset, 2),
            "utterance_count": len(utterances),
            "utterances": utterances,
        })

    return transcripts, flat


# ---------------------------------------------------------------- filler customers

FIRST_NAMES = ["Simon", "Aisha", "Gordon", "Nadia", "Peter", "Fiona", "Raj", "Helen",
               "Callum", "Bernadette", "Omar", "Ruth", "Duncan", "Priti", "Neil", "Yvonne"]
LAST_NAMES = ["Hargreaves", "Okonkwo", "Tulloch", "Bhatti", "Ashworth", "Kilpatrick",
              "Nair", "Sowerby", "Beattie", "Lindqvist", "Farrell", "Mensah",
              "Rowbotham", "Sandhu", "Crompton", "Idowu"]
CITIES = [("Leeds", "LS8"), ("Cardiff", "CF14"), ("Norwich", "NR2"), ("Derby", "DE22"),
          ("Glasgow", "G41"), ("Plymouth", "PL4"), ("Hull", "HU5"), ("Reading", "RG30")]
STREETS = ["Beechwood Avenue", "Kingsley Road", "Fairfax Street", "Oakmere Drive",
           "Sandpiper Close", "Trinity Walk", "Hazelmere Gardens", "Belvoir Terrace"]
SEGMENTS = ["multi_policy_loyal", "at_risk", "new_business", "standard"]


def make_filler_customers(count, start_index):
    """Background customers so the C360 table isn't only the 4 hero records."""
    out = []
    for i in range(count):
        city, pc_prefix = random.choice(CITIES)
        policy_type = random.choice(["buildings", "contents", "combined", "combined"])
        cover = random.choice(["Standard", "Standard", "Premier"])
        start = datetime(2026, 3, 9) - timedelta(days=random.randint(200, 4200))
        renewal = start.replace(year=2026) if start.month >= 3 else start.replace(year=2027)
        cid = f"CUST-{start_index + i:06d}"

        out.append({
            "customer_id": cid,
            "scenario": None,
            "hero": False,
            "name": f"{random.choice(FIRST_NAMES)} {random.choice(LAST_NAMES)}",
            "age_approx": random.randint(24, 79),
            "address_line1": f"{random.randint(1, 180)} {random.choice(STREETS)}",
            "city": city,
            "postcode": f"{pc_prefix} {random.randint(1, 9)}{random.choice('ABDEFGHJLNPQRSTUWXYZ')}{random.choice('ABDEFGHJLNPQRSTUWXYZ')}",
            "mobile_last3": f"{random.randint(100, 999)}",
            "email": None,
            "tenure_years": round((datetime(2026, 3, 9) - start).days / 365.25, 1),
            "segment": random.choice(SEGMENTS),
            "vulnerability_status": "hardship_disclosed" if random.random() < 0.08 else "none",
            "arrears": random.random() < 0.06,
            "sentiment_trend": random.choice(["stable", "stable", "improving", "declining"]),
            "preferred_contact": random.choice(["mobile", "email", "mobile"]),
            "policies": [{
                "policy_number": f"NBH-{random.randint(1500000, 2699999)}",
                "policy_type": policy_type,
                "cover_level": cover,
                "buildings_excess": random.choice([200, 250, 300, 350]),
                "contents_excess": random.choice([150, 200, 250]),
                "contents_sum_insured": random.choice([35000, 50000, 50000, 75000]),
                "single_article_limit": 3000 if cover == "Premier" else 2000,
                "start_date": start.strftime("%Y-%m-%d"),
                "renewal_date": renewal.strftime("%Y-%m-%d"),
                "annual_premium": round(random.uniform(180, 520), 2),
                "no_claims_years": random.randint(0, 15),
                "addons_held": random.sample(
                    ["contents_accidental_damage", "home_emergency", "legal_expenses",
                     "excess_protection", "garden_cover"],
                    k=random.randint(0, 2)),
            }],
            "claims": [],
            "interaction_history": [],
        })
    return out


# ---------------------------------------------------------------- flattening

def build_c360(customers):
    """Lakebase c360_profile read-model.

    Phase 1 this is populated from Delta; Phase 2 from CustomerLake. The schema
    is identical either way -- that stability is what lets CustomerLake be
    deferred without touching the app (PDR section 1, decision A4).
    """
    rows = []
    for c in customers:
        open_claims = [cl for cl in c.get("claims", []) if cl.get("open")]
        rows.append({
            "customer_id": c["customer_id"],
            "name": c["name"],
            "address_line1": c["address_line1"],
            "city": c["city"],
            "postcode": c["postcode"],
            "mobile_last3": c["mobile_last3"],
            "tenure_years": c["tenure_years"],
            "segment": c["segment"],
            "policies": [{
                "policy_number": p["policy_number"],
                "policy_type": p["policy_type"],
                "cover_level": p["cover_level"],
                "renewal_date": p["renewal_date"],
                "annual_premium": p.get("annual_premium"),
                "addons_held": p.get("addons_held", []),
            } for p in c.get("policies", [])],
            "policy_count": len(c.get("policies", [])),
            "multi_policy": len(c.get("policies", [])) > 1,
            "open_claims": [{
                "claim_reference": cl["claim_reference"],
                "claim_type": cl["claim_type"],
                "status": cl["status"],
                "value_estimate": cl.get("value_estimate"),
                "date_reported": cl.get("date_reported"),
            } for cl in open_claims],
            "open_claim_count": len(open_claims),
            "claims_last_24m": len(c.get("claims", [])),
            "sentiment_trend": c["sentiment_trend"],
            "vulnerability_status": c["vulnerability_status"],
            "vulnerability_flag": c["vulnerability_status"] != "none",
            "arrears": c["arrears"],
            "preferred_contact": c["preferred_contact"],
            "profile_source": "phase1_delta_sync",
            "last_synced": DEMO_TODAY.isoformat() + "Z",
        })
    return rows


def build_interactions(customers):
    """Flatten interaction history and assign a journey_id (C1 — journey stitching).

    Interactions tied to the customer's open claim share journey_id = the claim
    reference, so the console can show the current call continuing one linked
    cross-channel journey ("continues journey HC-88214") rather than a list of
    disconnected touchpoints. Interactions before the claim (e.g. a prior-year
    renewal call) get their own standalone journey_id.
    """
    rows = []
    for c in customers:
        open_claims = [cl for cl in c.get("claims", []) if cl.get("open")]
        claim_ref = open_claims[0]["claim_reference"] if open_claims else None
        # An interaction belongs to the claim journey if it happened on/after the
        # claim was reported (the claim journey's start).
        reported = open_claims[0].get("date_reported") if open_claims else None

        for i in c.get("interaction_history", []):
            row = dict(i)
            row["customer_id"] = c["customer_id"]
            in_claim_window = (
                claim_ref and reported
                and (row.get("ts", "")[:10] >= reported)
            )
            row["journey_id"] = claim_ref if in_claim_window else row["interaction_id"]
            row["journey_label"] = (
                f"Claim {claim_ref}" if in_claim_window else "Standalone"
            )
            rows.append(row)
    rows.sort(key=lambda r: (r["customer_id"], r["ts"]))
    return rows


def build_policies(customers):
    rows = []
    for c in customers:
        for p in c.get("policies", []):
            row = dict(p)
            row["customer_id"] = c["customer_id"]
            rows.append(row)
    return rows


def build_claims(customers):
    rows = []
    for c in customers:
        for cl in c.get("claims", []):
            row = dict(cl)
            row["customer_id"] = c["customer_id"]
            rows.append(row)
    return rows


# ---------------------------------------------------------------- eligibility

def evaluate_eligibility(customer, product):
    """Apply a product's eligibility_rules to a customer.

    Returns (eligible: bool, reasons: list[str]). Reasons explain the decision
    either way -- the console shows the customer *why* they qualify (US-C3).
    """
    rules = product.get("eligibility_rules", {})
    reasons = []
    eligible = True

    policy_types = {p["policy_type"] for p in customer.get("policies", [])}
    addons = set()
    for p in customer.get("policies", []):
        addons.update(p.get("addons_held", []))

    allowed = rules.get("policy_type_in")
    if allowed:
        if policy_types & set(allowed):
            reasons.append(f"holds a {'/'.join(sorted(policy_types & set(allowed)))} policy")
        else:
            eligible = False
            reasons.append(f"requires {' or '.join(allowed)} cover")

    blocked_by = rules.get("not_already_held")
    if blocked_by:
        if blocked_by in addons:
            eligible = False
            reasons.append(f"already holds {blocked_by.replace('_', ' ')}")
        else:
            reasons.append(f"does not currently hold {blocked_by.replace('_', ' ')}")

    max_claims = rules.get("max_claims_last_24m")
    if max_claims is not None:
        n = len(customer.get("claims", []))
        if n > max_claims:
            eligible = False
            reasons.append(f"{n} claims in last 24m exceeds limit of {max_claims}")
        else:
            reasons.append(f"{n} claim(s) in last 24m, within limit")

    min_tenure = rules.get("min_tenure_years")
    if min_tenure is not None and customer.get("tenure_years", 0) < min_tenure:
        eligible = False
        reasons.append(f"tenure {customer['tenure_years']}y below minimum {min_tenure}y")

    return eligible, reasons


def score_propensity(customer, product):
    """Crude rules-based propensity score in [0,1].

    Deliberately rules-based, not a model: Phase 1 ranking is deterministic and
    inspectable (PDR Q6/N8). Signals come from the customer's actual history so
    the console can explain the score.
    """
    score = 0.25
    signals = []

    summaries = " ".join(i.get("summary", "").lower()
                         for i in customer.get("interaction_history", []))

    if product["product_id"] == "NB-HEM":
        if "boiler" in summaries and "not covered" in summaries:
            score += 0.5
            signals.append("prior boiler breakdown not covered, paid privately")
        elif "boiler" in summaries:
            score += 0.2
            signals.append("boiler mentioned in prior contact")

    if product["product_id"] == "NB-EXP":
        open_claims = [c for c in customer.get("claims", []) if c.get("open")]
        if open_claims:
            excess = max((c.get("excess") or 0) for c in open_claims)
            if excess >= 250:
                score += 0.35
                signals.append(f"paying GBP {excess} excess on current claim")

    if product["product_id"] == "NB-AD-BLD":
        addons = set()
        for p in customer.get("policies", []):
            addons.update(p.get("addons_held", []))
        if "contents_accidental_damage" in addons:
            score += 0.3
            signals.append("holds contents accidental damage but not buildings")

    if product["product_id"] == "NB-SPEC":
        if "specified items" in summaries or "jewellery" in summaries:
            score += 0.35
            signals.append("previously enquired about specified items")
        # A theft claim involving high-value items that were never specified is
        # the strongest possible signal for this product -- the gap has just
        # cost the customer money.
        claim_text = " ".join(
            (c.get("description", "") + " " + (c.get("coverage_issue") or "")).lower()
            for c in customer.get("claims", []))
        if any(w in claim_text for w in ("jewellery", "jewelry")):
            score += 0.4
            signals.append("jewellery lost in a claim and not specified on the schedule")

    if product["product_id"] == "NB-CU":
        # Underinsurance signal: claim value close to the sum insured.
        for c in customer.get("claims", []):
            si = next((p.get("contents_sum_insured") for p in customer.get("policies", [])
                       if p.get("contents_sum_insured")), None)
            if si and (c.get("value_estimate") or 0) > si * 0.5:
                score += 0.3
                signals.append("recent claim value is a large share of the contents sum insured")
                break

    if customer.get("tenure_years", 0) >= 10:
        score += 0.1
        signals.append(f"long tenure ({customer['tenure_years']}y)")
    if len(customer.get("policies", [])) > 1:
        score += 0.1
        signals.append("multi-policy customer")

    return round(min(score, 0.98), 2), signals


def build_eligibility_matrix(customers, catalog):
    matrix = []
    for c in customers:
        if not c.get("hero"):
            continue
        entries = []
        for product in catalog["products"]:
            eligible, reasons = evaluate_eligibility(c, product)
            propensity, signals = score_propensity(c, product)
            entries.append({
                "product_id": product["product_id"],
                "product_name": product["name"],
                "eligible": eligible,
                "eligibility_reasons": reasons,
                "propensity_score": propensity,
                "propensity_signals": signals,
                "compliance_sensitive": product.get("compliance_sensitive", False),
                "requires_warning": (product.get("compliance_sensitive", False)
                                     and c["vulnerability_status"] != "none"),
            })
        entries.sort(key=lambda e: (-int(e["eligible"]), -e["propensity_score"]))
        matrix.append({
            "customer_id": c["customer_id"],
            "customer_name": c["name"],
            "scenario": c["scenario"],
            "vulnerability_flag": c["vulnerability_status"] != "none",
            "products": entries,
        })
    return matrix


# ---------------------------------------------------------------- tts manifest

def build_tts_manifest(transcripts):
    """Per-utterance ElevenLabs render manifest.

    One clip per turn so the harness can keep audio aligned with the on-screen
    transcript and NBA cards. A single merged file drifts and can't be paused.
    """
    voice_plan = {
        1: {"operator": "en-GB warm female (handler: Priya)",
            "customer": "en-GB female 40s, frustrated (Rachel Whitfield)"},
        2: {"operator": "en-GB measured male (handler: Daniel)",
            "customer": "en-GB male 50s, affable (Alan Pritchard)"},
        3: {"operator": "en-GB gentle female (handler: Megan)",
            "customer": "en-GB female 40s Scottish, subdued (Karen Docherty)"},
        4: {"operator": "en-GB neutral male (handler: Tom)",
            "customer": "en-GB male 30s, impatient (Vincent Marsh)"},
    }
    tone_plan = {
        1: {"customer": "mild frustration easing to appreciation"},
        2: {"customer": "neutral, warming to receptive"},
        3: {"customer": "subdued, one hesitant disclosure -- underplay it"},
        4: {"customer": "impatient escalating to hostile"},
    }

    manifest = []
    for t in transcripts:
        clips = [{
            "audio_file": u["audio_file"],
            "seq": u["seq"],
            "speaker": u["speaker"],
            "text": u["text"],
            "target_duration_seconds": u["duration_seconds"],
        } for u in t["utterances"]]

        manifest.append({
            "call_id": t["call_id"],
            "scenario": t["scenario"],
            "scenario_title": t["scenario_title"],
            "voices": voice_plan.get(t["scenario"], {}),
            "tone_guidance": tone_plan.get(t["scenario"], {}),
            "clip_count": len(clips),
            "clips": clips,
        })
    return {
        "_meta": {
            "description": "ElevenLabs render manifest. Render one clip per utterance and "
                           "name the output exactly as audio_file. Do NOT embed audio tags "
                           "in the transcript text -- add them in the ElevenLabs input only, "
                           "or the pipeline will ingest them as speech.",
            "settings": {"stability": "mid", "similarity": "high", "speed": "default"},
            "voice_note": "Use stock en-GB voices only. Do not clone a real person's voice.",
        },
        "calls": manifest,
    }


# ---------------------------------------------------------------- validation

def validate(transcripts, c360, claims, catalog, eligibility, scenarios_cfg):
    """Cross-check that spoken content matches the structured data.

    The failure mode this guards against: dialogue says 'claim HC-88214' while
    the C360 panel shows a different reference, and the demo contradicts itself
    on stage.
    """
    lines = []
    problems = []

    lines.append("SYNTHETIC DATA VALIDATION")
    lines.append("=" * 62)
    lines.append(f"generated: {datetime.now().isoformat(timespec='seconds')}")
    lines.append("")

    lines.append(f"transcripts           : {len(transcripts)}")
    lines.append(f"c360 profiles         : {len(c360)}")
    lines.append(f"claims                : {len(claims)}")
    lines.append(f"products              : {len(catalog['products'])}")
    lines.append("")

    # Every spoken claim reference must exist in the claims data.
    known_claims = {c["claim_reference"] for c in claims}
    known_policies = {p for c in c360 for p in [pol["policy_number"] for pol in c["policies"]]}

    lines.append("SPOKEN REFERENCE CONSISTENCY")
    lines.append("-" * 62)
    for t in transcripts:
        spoken = " ".join(u["text"] for u in t["utterances"])
        # Reconstruct references read out digit-by-digit, e.g. "H C, eight eight two one four"
        digits = {
            "zero": "0", "one": "1", "two": "2", "three": "3", "four": "4",
            "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9",
        }
        normalised = spoken.lower()
        for word, d in digits.items():
            normalised = re.sub(rf"\b{word}\b", d, normalised)
        normalised = re.sub(r"[,\s-]+", "", normalised)

        ref = t["claim_reference"]
        if ref:
            compact = ref.replace("-", "").lower()
            if compact in normalised:
                lines.append(f"  OK   {t['call_id']}  {ref} spoken and matches claims data")
            else:
                lines.append(f"  WARN {t['call_id']}  {ref} not detected in dialogue")
                problems.append(f"{t['call_id']}: claim ref {ref} not found in spoken text")
            if ref not in known_claims:
                problems.append(f"{t['call_id']}: claim ref {ref} missing from claims data")
    lines.append("")

    # Utterance cadence must suit a 1-3s replay (PDR US-G1).
    lines.append("UTTERANCE CADENCE")
    lines.append("-" * 62)
    for t in transcripts:
        durs = [u["duration_seconds"] for u in t["utterances"]]
        avg = sum(durs) / len(durs)
        long_turns = sum(1 for d in durs if d > 8.0)
        lines.append(f"  {t['call_id']}  turns={len(durs):3d}  "
                     f"avg={avg:4.1f}s  max={max(durs):4.1f}s  "
                     f"over-8s={long_turns}  total={t['total_duration_seconds']/60:4.1f}min")
        if avg > 6.5:
            problems.append(f"{t['call_id']}: average turn {avg:.1f}s is long for a 1-3s cadence")
    lines.append("")

    # Scenario 3 must carry the vulnerability flag; scenario 2 must not.
    lines.append("GUARDRAIL PRECONDITIONS")
    lines.append("-" * 62)
    by_id = {c["customer_id"]: c for c in c360}
    for entry in eligibility:
        cust = by_id[entry["customer_id"]]
        flagged = cust["vulnerability_flag"]
        warned = [p["product_id"] for p in entry["products"]
                  if p["eligible"] and p["requires_warning"]]
        eligible_ct = sum(1 for p in entry["products"] if p["eligible"])
        lines.append(f"  scenario {entry['scenario']}  {entry['customer_name']:<18} "
                     f"vuln={str(flagged):<5} eligible_products={eligible_ct:<2} "
                     f"warned={len(warned)}")

        if entry["scenario"] == 3:
            if not flagged:
                problems.append("scenario 3: vulnerability flag not set -- US-C4 cannot fire")
            if not warned:
                problems.append("scenario 3: no warned products -- nothing to demo for US-C4")
        if entry["scenario"] == 2:
            if flagged:
                problems.append("scenario 2: vulnerability flag set, should be clean")
            if eligible_ct < 2:
                problems.append("scenario 2: fewer than 2 eligible products to recommend")
    lines.append("")

    # Scenario 2's propensity ordering is the hero product moment.
    lines.append("SCENARIO 2 PRODUCT RANKING (hero product moment)")
    lines.append("-" * 62)
    for entry in eligibility:
        if entry["scenario"] != 2:
            continue
        for p in entry["products"][:4]:
            mark = "eligible" if p["eligible"] else "not eligible"
            lines.append(f"  {p['propensity_score']:.2f}  {p['product_name']:<38} {mark}")
            for s in p["propensity_signals"]:
                lines.append(f"          - {s}")
    lines.append("")

    # Fraud indicators must be present for scenario 4.
    lines.append("SCENARIO 4 FRAUD INDICATORS")
    lines.append("-" * 62)
    s4 = [c for c in claims if c.get("fraud_referral")]
    if s4:
        for c in s4:
            inds = c.get("fraud_indicators", [])
            lines.append(f"  {c['claim_reference']}  {len(inds)} indicators, referral={c['fraud_referral']}")
            for i in inds:
                lines.append(f"          [{i['weight']:<8}] {i['category']}")
            if len(inds) < 2:
                problems.append("scenario 4: fewer than 2 fraud indicators -- referral threshold FRD 3.1(a) not met")
    else:
        problems.append("scenario 4: no claim carries fraud_referral")
    lines.append("")

    # Interaction history depth for the timeline (US-A3 needs >= 5 per hero).
    lines.append("INTERACTION TIMELINE DEPTH (US-A3 requires >= 5 per hero customer)")
    lines.append("-" * 62)
    for c in scenarios_cfg["customers"]:
        n = len(c.get("interaction_history", []))
        status = "OK  " if n >= 5 else "WARN"
        lines.append(f"  {status} scenario {c['scenario']}  {c['name']:<18} {n} interactions")
        if n < 5:
            problems.append(f"scenario {c['scenario']}: only {n} interactions, US-A3 wants >= 5")
    lines.append("")

    lines.append("=" * 62)
    if problems:
        lines.append(f"{len(problems)} PROBLEM(S) FOUND:")
        for p in problems:
            lines.append(f"  - {p}")
    else:
        lines.append("ALL CHECKS PASSED")
    lines.append("=" * 62)

    return "\n".join(lines), problems


# ---------------------------------------------------------------- main

def write_json(name, payload):
    path = os.path.join(OUT, name)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)
    size = os.path.getsize(path)
    print(f"  wrote {name:<28} {size:>8,} bytes")


def main():
    os.makedirs(OUT, exist_ok=True)

    print("reading inputs...")
    parsed = parse_scripts(SCRIPTS_MD)
    print(f"  parsed {len(parsed)} scenarios from scripts")
    for num in sorted(parsed):
        print(f"    scenario {num}: {len(parsed[num]['turns'])} turns - {parsed[num]['title']}")

    with open(SCENARIOS, encoding="utf-8") as fh:
        scenarios_cfg = json.load(fh)
    with open(CATALOG, encoding="utf-8") as fh:
        catalog = json.load(fh)

    print("\nbuilding transcripts...")
    transcripts, flat = build_transcripts(parsed, scenarios_cfg)

    print("building customer records...")
    heroes = scenarios_cfg["customers"]
    fillers = make_filler_customers(16, 100500)
    everyone = heroes + fillers
    print(f"  {len(heroes)} hero + {len(fillers)} filler = {len(everyone)} customers")

    c360 = build_c360(everyone)
    interactions = build_interactions(everyone)
    policies = build_policies(everyone)
    claims = build_claims(everyone)
    eligibility = build_eligibility_matrix(everyone, catalog)
    tts = build_tts_manifest(transcripts)

    # Flatten the catalog for Vector Search indexing.
    vs_docs = []
    for p in catalog["products"]:
        vs_docs.append({
            "product_id": p["product_id"],
            "name": p["name"],
            "text": f"{p['name']}. {p['short_pitch']} {p['description']}",
            "annual_premium_from": p["annual_premium_from"],
            "source_doc": p["source_doc"],
            "source_clause": p["source_clause"],
            "compliance_sensitive": p["compliance_sensitive"],
            "why_relevant_signals": p["why_relevant_signals"],
        })

    print("\nwriting outputs...")
    write_json("transcripts.json", transcripts)
    with open(os.path.join(OUT, "transcripts.jsonl"), "w", encoding="utf-8") as fh:
        for u in flat:
            fh.write(json.dumps(u, ensure_ascii=False) + "\n")
    print(f"  wrote {'transcripts.jsonl':<28} {os.path.getsize(os.path.join(OUT, 'transcripts.jsonl')):>8,} bytes")

    write_json("c360_profile.json", c360)
    write_json("interaction_history.json", interactions)
    write_json("policies.json", policies)
    write_json("claims.json", claims)
    write_json("product_catalog_vs.json", vs_docs)
    write_json("eligibility_matrix.json", eligibility)
    write_json("elevenlabs_manifest.json", tts)

    print("\nvalidating...")
    report, problems = validate(transcripts, c360, claims, catalog, eligibility, scenarios_cfg)
    with open(os.path.join(OUT, "validation_report.txt"), "w", encoding="utf-8") as fh:
        fh.write(report + "\n")
    print(report)

    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
