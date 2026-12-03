"""Id ranges and token minting (NFR-5, T7). Every BIGINT id stays below 10^12, so no id
renders as a 13+ digit value. Tokens are a letter prefix plus base32, never digits only.

History ids are chunk-addressed: base + chunk * CHUNK_STRIDE + local index, so each Spark
partition mints its own ids without coordination. Live traffic (gate 2) uses LIVE_BASE.
"""
import base64
import hashlib

import numpy as np

MAX_ID = 10**12
CHUNK_STRIDE = 100_000_000

BASE = {
    "cardholder_profile": 100_000_000_000,
    "cardholder_account": 110_000_000_000,
    "pan_record": 120_000_000_000,
    "merchant": 130_000_000_000,
    "device": 140_000_000_000,
    "fraud_case": 150_000_000_000,
    "payment_txn": 160_000_000_000,
    "authorization": 170_000_000_000,
    "dispute_case": 190_000_000_000,
}
# score_event_id = 4 * authorization_id + source index: 4 * 1.8e11 stays below 10^12.
SCORE_SOURCES = ("network_di", "plaid", "ews", "issuer_inhouse")
LIVE_BASE = 180_000_000_000
SEGMENT_BASE, RULE_BASE, RULE_VERSION_BASE = 1_000, 2_000, 3_000


def chunk_ids(kind, chunk, n):
    if n > CHUNK_STRIDE:
        raise ValueError(f"{kind}: {n} ids exceed the chunk stride")
    return BASE[kind] + chunk * CHUNK_STRIDE + np.arange(n, dtype=np.int64)


def payment_txn_id(authorization_id):
    return np.asarray(authorization_id) - BASE["authorization"] + BASE["payment_txn"]


def score_event_id(authorization_id, source):
    sid = 4 * np.asarray(authorization_id, dtype=np.int64) + SCORE_SOURCES.index(source)
    assert np.all(sid < MAX_ID)
    return sid


def token(prefix, value, salt="v1"):
    """Non-numeric token: lowercase letter prefix plus 16 base32 chars from a keyed hash."""
    digest = hashlib.sha256(f"{salt}:{prefix}:{value}".encode()).digest()[:10]
    return f"{prefix}_{base64.b32encode(digest).decode().lower()}"
