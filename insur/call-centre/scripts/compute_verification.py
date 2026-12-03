#!/usr/bin/env python3
"""
Derive the identity-verification point for each call.

The C360 panel should not be fully populated before the handler has actually
verified who they are speaking to -- that is how a real contact centre works, and
withholding it until verification makes the reveal itself the demo moment.

Rather than pattern-matching operator prose ("that all matches" -- which one script
does not say at all), we detect when the customer has supplied the three factors
the scripts actually ask for: name, postcode and first line of address. Verification
completes on the turn the last of the three lands.

Writes verification_seq into data/generated/verification.json, consumed by the app.

Usage:
    python3 scripts/compute_verification.py
"""

import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GEN = os.path.join(ROOT, "data", "generated")


def normalise_spoken_digits(text):
    """'M twenty, four J P' -> 'm20 4jp'-ish, enough for a containment test."""
    words = {
        "zero": "0", "one": "1", "two": "2", "three": "3", "four": "4",
        "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9",
        "ten": "10", "eleven": "11", "twelve": "12", "thirteen": "13",
        "fourteen": "14", "fifteen": "15", "sixteen": "16", "seventeen": "17",
        "eighteen": "18", "nineteen": "19", "twenty": "20", "thirty": "30",
        "forty": "40", "fifty": "50", "sixty": "60", "seventy": "70",
        "eighty": "80", "ninety": "90",
    }
    out = text.lower()
    for w, d in words.items():
        out = re.sub(rf"\b{w}\b", d, out)
    return re.sub(r"[^a-z0-9]", "", out)


def surname_of(name):
    return name.split()[-1].lower()


def house_number_of(address):
    m = re.search(r"\d+", normalise_spoken_digits(address))
    return m.group(0) if m else None


def street_word_of(address):
    # Longest alphabetic token -- distinctive enough to match on ("Ashcombe").
    tokens = re.findall(r"[A-Za-z]{4,}", address)
    tokens = [t for t in tokens if t.lower() not in
              ("road", "close", "grove", "street", "flat", "avenue", "drive")]
    return max(tokens, key=len).lower() if tokens else None


def find_verification(call, profile):
    """Return the seq at which name + postcode + address have all been supplied."""
    want_surname = surname_of(profile["name"])
    want_postcode = normalise_spoken_digits(profile["postcode"])
    want_house = house_number_of(profile["address_line1"])
    want_street = street_word_of(profile["address_line1"])

    got = {"name": None, "postcode": None, "address": None}

    for u in call["utterances"]:
        if u["speaker"] != "customer":
            continue
        raw = u["text"].lower()
        norm = normalise_spoken_digits(u["text"])

        if got["name"] is None and want_surname in raw:
            got["name"] = u["seq"]
        if got["postcode"] is None and want_postcode and want_postcode in norm:
            got["postcode"] = u["seq"]
        if got["address"] is None:
            house_ok = want_house and want_house in norm
            street_ok = want_street and want_street in raw
            if house_ok or street_ok:
                got["address"] = u["seq"]

        if all(v is not None for v in got.values()):
            return max(got.values()), got

    # Fall back to the last factor we did find, so the panel still reveals.
    found = [v for v in got.values() if v is not None]
    return (max(found) if found else 0), got


def main():
    with open(os.path.join(GEN, "transcripts.json"), encoding="utf-8") as fh:
        calls = json.load(fh)
    with open(os.path.join(GEN, "c360_profile.json"), encoding="utf-8") as fh:
        profiles = {p["customer_id"]: p for p in json.load(fh)}

    out = {}
    print("Identity verification points")
    print("-" * 72)
    for call in calls:
        profile = profiles[call["customer_id"]]
        seq, got = find_verification(call, profile)
        # The panel reveals on the operator turn that follows the last factor,
        # which is where the handler would say "that all matches".
        reveal = seq + 1
        out[call["call_id"]] = {
            "customer_id": call["customer_id"],
            "customer_name": profile["name"],
            "verified_seq": seq,
            "reveal_seq": reveal,
            "factors": got,
            # Per-field capture schedule for the animated identity-capture UI:
            # which turn each factor is spoken at, and the value to show once it is.
            # These are the customer's own spoken details (fine to show as captured);
            # the profile itself still only appears at reveal.
            "capture": {
                "name": {"seq": got["name"], "value": profile["name"]},
                "postcode": {"seq": got["postcode"], "value": profile["postcode"]},
                "address": {"seq": got["address"], "value": profile["address_line1"]},
            },
            "total_utterances": len(call["utterances"]),
        }
        print(f"  {call['call_id']}  {profile['name']:<18} "
              f"name@{got['name']} postcode@{got['postcode']} address@{got['address']} "
              f"-> reveal at seq {reveal}/{len(call['utterances'])}")

    path = os.path.join(GEN, "verification.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2)
    print(f"\nwrote {path}")

    missing = [c for c, v in out.items()
               if any(f is None for f in v["factors"].values())]
    if missing:
        print(f"\nWARNING: incomplete factor detection for {missing}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
