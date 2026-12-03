"""ULID minting — time-sortable 26-char identifiers, dependency-free.

A ULID is a 128-bit id: 48 bits of millisecond timestamp + 80 bits of randomness, rendered in
Crockford base32 (26 chars). Lexicographic order == chronological order, which is what lets the
`v_cdd_current` / `v_customers_current` "latest row" views tie-break on the id alone when two rows
share a timestamp — a plain uuid4 would break that (random order on same-instant ties).

Kept in `agent_framework` (both the kyc and risk_engine wheels depend on it) so ids are minted the
same way everywhere. No external dependency — the stdlib is enough, so it adds nothing to the
serverless job environments.
"""
from __future__ import annotations

import os
import time

# Crockford base32 alphabet (excludes I, L, O, U to avoid transcription ambiguity).
_CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"


def _encode(value: int, length: int) -> str:
    chars = []
    for _ in range(length):
        value, rem = divmod(value, 32)
        chars.append(_CROCKFORD[rem])
    return "".join(reversed(chars))


def new_ulid() -> str:
    """A fresh ULID: 10 chars of millisecond timestamp + 16 chars of randomness (26 total).

    Monotonic across a process only to the millisecond; within the same millisecond ordering falls to
    the random tail, which is acceptable for the tie-breaks here (same-ms collisions on one customer
    are vanishingly rare and the views also carry a stable secondary sort)."""
    ts_ms = int(time.time() * 1000) & ((1 << 48) - 1)      # 48-bit timestamp
    rand = int.from_bytes(os.urandom(10), "big")            # 80-bit randomness
    return _encode(ts_ms, 10) + _encode(rand, 16)
