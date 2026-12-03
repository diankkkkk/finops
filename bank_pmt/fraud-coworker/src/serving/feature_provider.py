"""Online feature lookup for the scoring endpoint (FR-9, FR-10).

`lookup()` returns one row per request (positional): the card state from
features.card_features and the account state from features.vendor_signals, in ONE query.
Missing rows come back as NaN with `card_found` / `account_found` false; the scorer applies
definitions.DEFAULTS and labels them feature_source = 'missing'.

A request with a replay_ref (A19) reads features.replay_features instead: the state as of that recorded
authorization, labeled feature_source = 'replay' and flagged `replay` so the scorer does not age it. A
replay_ref that does not resolve for the request's card and account, or a row written under another
feature definition, raises ReplayNotFound: replay never falls back to the online row or to defaults.

LakebaseFeatureProvider keeps a warm psycopg pool of autocommit connections (one round trip per lookup).
A background thread mints a fresh OAuth database credential every REFRESH_S (under the 1-hour token
life) and new connections pick it up; connections recycle before the token expires. Nothing on the request path mints tokens
(NFR-9). A failed query raises, so the endpoint returns an HTTP error, never a silent default.
"""
import os
import threading
import time

import numpy as np
import pandas as pd

from src.features import definitions as D

# device_first_seen_ts: when the device of the card's latest authorization was first seen on the card; the
# scorer ages new_device_7d from it at request time (Genie P2), so the stored flag is not served.
CARD_COLS = D.CARD_STATE + ["last_txn_ts", "device_first_seen_ts", "feature_ts", "feature_source"]
ACCOUNT_COLS = ["tenure_days", "account_tier_ord", "plaid_signal", "plaid_link_age_days", "ews_signal",
                "ews_account_age_days", "signal_ts"]
ROUTING_COLS = ["segment_code", "deciding_source", "decline_threshold", "review_threshold", "static_rules",
                "fraud_rule_id", "rule_version_id", "version_number", "updated_at"]
REFRESH_S = 30 * 60
MAX_CONN_LIFETIME_S = 45 * 60
SP_ENV = ("FRAUD_DEMO_HOST", "FRAUD_DEMO_SP_CLIENT_ID", "FRAUD_DEMO_SP_CLIENT_SECRET")

LOOKUP_SQL = (
    "SELECT r.ord, c.pan_record_id IS NOT NULL AS card_found, v.cardholder_account_id IS NOT NULL AS account_found, "
    + ", ".join(f"c.{c}" for c in CARD_COLS) + ", " + ", ".join(f"v.{c}" for c in ACCOUNT_COLS)
    + " FROM unnest(%s::bigint[], %s::bigint[]) WITH ORDINALITY AS r(pan, acct, ord)"
    " LEFT JOIN features.card_features c ON c.pan_record_id = r.pan"
    " LEFT JOIN features.vendor_signals v ON v.cardholder_account_id = r.acct ORDER BY r.ord")
ROUTING_SQL = "SELECT " + ", ".join(ROUTING_COLS) + " FROM routing.segment_routing_active"
REPLAY_STATE = D.CARD_STATE + ["tenure_days", "account_tier_ord", "plaid_signal", "plaid_link_age_days", "ews_signal",
                               "ews_account_age_days"]
REPLAY_COLS = ["authorization_id", "pan_record_id", "cardholder_account_id", *REPLAY_STATE, "feature_ts", "feature_set_hash"]
REPLAY_SQL = (
    "SELECT r.ord, f.authorization_id IS NOT NULL AS found, "
    + ", ".join(f"f.{c}" for c in REPLAY_STATE + ["feature_ts", "feature_set_hash"])
    + " FROM unnest(%s::bigint[], %s::bigint[], %s::bigint[]) WITH ORDINALITY AS r(aid, pan, acct, ord)"
    " LEFT JOIN features.replay_features f"
    " ON f.authorization_id = r.aid AND f.pan_record_id = r.pan AND f.cardholder_account_id = r.acct ORDER BY r.ord")
REPLAY_SOURCE = "replay"


# TCP keepalives so an idle pooled connection dropped by a load balancer is noticed by the kernel, not by
# the next request (which would pay the retry path in the tail).
KEEPALIVES = {"keepalives": 1, "keepalives_idle": 30, "keepalives_interval": 10, "keepalives_count": 3}


def prepared_statements():
    """LAKEBASE_PREPARE (default true): server-side prepared statements on every lookup. Set false for the Lakebase
    pooled host: a transaction-mode pooler hands each query to any server connection, so a statement prepared on one
    is unknown on the next (go/fins-demo 10/28: the pooled host failed at model load with prepare on)."""
    return os.environ.get("LAKEBASE_PREPARE", "true").strip().lower() != "false"


def connection_kwargs(host, database, user, password, prepare=True):
    """psycopg connect arguments for the pool. autocommit: every query is a single read, so there is no
    transaction to open or close. Without it psycopg sends BEGIN before the query and the pool sends
    ROLLBACK when the connection comes back, three round trips per lookup instead of one. prepare_threshold None
    turns prepared statements off entirely (the pooled host)."""
    return {"host": host, "dbname": database, "user": user, "sslmode": "require", "password": password,
            "prepare_threshold": 0 if prepare else None, "autocommit": True, "application_name": "fraud-demo-scoring",
            **KEEPALIVES}


class ReplayNotFound(LookupError):
    """A replay_ref the replay table cannot serve as is (A19)."""


def parse_replay_refs(values, n):
    """replay_ref values to authorization ids (None where absent)."""
    if values is None:
        return [None] * n
    out = []
    for v in values:
        if v is None or (isinstance(v, float) and np.isnan(v)) or str(v).strip() == "":
            out.append(None)
        else:
            try:
                out.append(int(str(v).strip()))
            except ValueError:
                raise ReplayNotFound(f"replay_ref {v!r} is not an authorization_id") from None
    return out


def replay_frame(raw, refs):
    """Lookup rows (online lookup columns plus `replay`) from replay table rows: REPLAY_STATE, feature_ts,
    feature_set_hash and `found`, positional to `refs`."""
    raw = raw.reset_index(drop=True)
    missing = [r for r, f in zip(refs, raw["found"].to_numpy(bool)) if not f]
    if missing:
        raise ReplayNotFound(f"replay_ref not in features.replay_features for the request's card and account: {missing[:5]}")
    stale = sorted(set(raw["feature_set_hash"]) - {D.feature_set_hash()})
    if stale:
        raise ReplayNotFound(f"features.replay_features rows built under feature set {stale}, serving {D.feature_set_hash()}: re-sync")
    out = pd.DataFrame({c: pd.to_numeric(raw[c], errors="coerce").astype(float) for c in REPLAY_STATE})
    ts = pd.to_datetime(raw["feature_ts"], utc=True)
    out["last_txn_ts"] = out["device_first_seen_ts"] = pd.Series(pd.NaT, index=out.index, dtype="datetime64[ns, UTC]")
    out["feature_ts"], out["signal_ts"], out["feature_source"] = ts, ts, REPLAY_SOURCE
    out["card_found"], out["account_found"], out["replay"] = True, True, True
    return out


class FeatureProvider:
    def lookup(self, pan_record_ids, account_ids, replay_refs=None):
        """One row per request, positional. Requests with a replay_ref read the replay table."""
        pan, acct = np.asarray(pan_record_ids, dtype=np.int64), np.asarray(account_ids, dtype=np.int64)
        refs = parse_replay_refs(replay_refs, len(pan))
        rep = [i for i, r in enumerate(refs) if r is not None]
        if not rep:
            return self.online_lookup(pan, acct).assign(replay=False)
        onl = [i for i, r in enumerate(refs) if r is None]
        rep_refs = [refs[i] for i in rep]
        parts = [replay_frame(self.replay_lookup(rep_refs, pan[rep], acct[rep]), rep_refs).assign(_pos=rep)]
        if onl:
            parts.append(self.online_lookup(pan[onl], acct[onl]).assign(replay=False, _pos=onl))
        return pd.concat(parts, ignore_index=True).sort_values("_pos").drop(columns="_pos").reset_index(drop=True)

    def online_lookup(self, pan_record_ids, account_ids):
        raise NotImplementedError

    def replay_lookup(self, authorization_ids, pan_record_ids, account_ids):
        """Replay table rows positional to authorization_ids: REPLAY_STATE, feature_ts, feature_set_hash, found."""
        raise NotImplementedError

    def routing_table(self):
        raise NotImplementedError


def _routing_dict(rows):
    return {r["segment_code"]: dict(r) for r in rows}


class StaticFeatureProvider(FeatureProvider):
    """In-memory provider for tests: card_df keyed by pan_record_id, account_df by
    cardholder_account_id, routing as a list of row dicts, replay_df (REPLAY_COLS) by authorization_id."""

    def __init__(self, card_df, account_df, routing_rows, replay_df=None):
        self.card = card_df.set_index("pan_record_id")[CARD_COLS]
        self.account = account_df.set_index("cardholder_account_id")[ACCOUNT_COLS]
        self.routing = _routing_dict(routing_rows)
        self.replay = (replay_df if replay_df is not None else pd.DataFrame(columns=REPLAY_COLS)).set_index("authorization_id")

    def replay_lookup(self, authorization_ids, pan_record_ids, account_ids):
        r = self.replay.reindex(np.asarray(authorization_ids, dtype=np.int64))
        found = ((r["pan_record_id"].to_numpy() == np.asarray(pan_record_ids))
                 & (r["cardholder_account_id"].to_numpy() == np.asarray(account_ids)))
        return r[REPLAY_STATE + ["feature_ts", "feature_set_hash"]].reset_index(drop=True).assign(found=found)

    def online_lookup(self, pan_record_ids, account_ids):
        c = self.card.reindex(np.asarray(pan_record_ids, dtype=np.int64))
        a = self.account.reindex(np.asarray(account_ids, dtype=np.int64))
        out = pd.concat([c.reset_index(drop=True), a.reset_index(drop=True)], axis=1)
        out["card_found"] = c.index.isin(self.card.index)
        out["account_found"] = a.index.isin(self.account.index)
        return out

    def routing_table(self):
        return self.routing


def _workspace_client():
    """Model Serving drops DATABRICKS_HOST from endpoint env vars, so the scoring SP comes in on
    app-owned names and the client is built explicitly. Called lazily (load_context / refresh
    thread), never at import or model-parse time."""
    from databricks.sdk import WorkspaceClient
    host, cid, secret = (os.environ.get(k) for k in SP_ENV)
    if host and cid and secret:
        return WorkspaceClient(host=host, client_id=cid, client_secret=secret, auth_type="oauth-m2m")
    return WorkspaceClient()


class LakebaseFeatureProvider(FeatureProvider):
    """Lakebase Autoscaling (Postgres) provider. Connection settings come from env vars set on
    the endpoint: LAKEBASE_HOST, LAKEBASE_DATABASE, LAKEBASE_ENDPOINT (projects/.../endpoints/...),
    LAKEBASE_USER. The credential comes from `credential_fn` (default: the SDK's
    postgres.generate_database_credential). On the endpoint the SDK authenticates as the scoring
    service principal from FRAUD_DEMO_HOST / FRAUD_DEMO_SP_CLIENT_ID / FRAUD_DEMO_SP_CLIENT_SECRET
    (secret references, R3) and LAKEBASE_USER is its application id."""

    def __init__(self, host=None, database=None, endpoint=None, user=None, credential_fn=None, min_size=None, max_size=None):
        from psycopg_pool import ConnectionPool
        # Pool per serving worker; LAKEBASE_POOL_MIN/MAX let the T1 deploy size it without a code change (R2, Genie P3).
        min_size = int(os.environ.get("LAKEBASE_POOL_MIN", 2)) if min_size is None else min_size
        max_size = int(os.environ.get("LAKEBASE_POOL_MAX", 8)) if max_size is None else max_size
        self.host = host or os.environ["LAKEBASE_HOST"]
        self.database = database or os.environ.get("LAKEBASE_DATABASE", "fraud_online")
        self.endpoint = endpoint or os.environ["LAKEBASE_ENDPOINT"]
        self._credential_fn = credential_fn or self._sdk_credential
        self.user = user or os.environ.get("LAKEBASE_USER") or self._current_user()
        self.prepare = prepared_statements()
        self._kwargs = connection_kwargs(self.host, self.database, self.user, self._credential_fn(), prepare=self.prepare)
        self.pool = ConnectionPool(kwargs=self._kwargs, min_size=min_size, max_size=max_size,
                                   max_lifetime=MAX_CONN_LIFETIME_S, open=True, name="lakebase")
        self.pool.wait(timeout=30)
        self._stop = threading.Event()
        threading.Thread(target=self._refresh_loop, daemon=True, name="lakebase-token").start()

    def _sdk_credential(self):
        return _workspace_client().postgres.generate_database_credential(endpoint=self.endpoint).token

    def _current_user(self):
        me = _workspace_client().current_user.me()
        return me.user_name or me.application_id

    def _refresh_loop(self):
        while not self._stop.wait(REFRESH_S):
            for attempt in range(5):
                try:
                    self._kwargs["password"] = self._credential_fn()  # new connections use it
                    break
                except Exception as e:  # noqa: BLE001  retry, keep the current token meanwhile
                    print(f"lakebase credential refresh failed ({attempt + 1}/5): {e}")
                    time.sleep(10 * (attempt + 1))

    def _fetch(self, sql, params=None, prepare=None):
        """(columns, rows) for one query. Idle pooled connections die when the Lakebase compute
        suspends or restarts ('terminating connection due to administrator command'); on such an
        error the pool drops its broken idle connections and the query runs once more on a fresh
        one. A second failure propagates, so an unreachable store is an HTTP error, never a default."""
        import psycopg
        for attempt in (1, 2):
            try:
                with self.pool.connection() as conn:
                    cur = conn.execute(sql, params, prepare=prepare)
                    return [d.name for d in cur.description], cur.fetchall()
            except psycopg.OperationalError as e:
                if attempt == 2:
                    raise
                print(f"lakebase connection lost, retrying on a fresh connection: {e}")
                self.pool.check()

    def replay_lookup(self, authorization_ids, pan_record_ids, account_ids):
        cols, rows = self._fetch(REPLAY_SQL, ([int(x) for x in authorization_ids], [int(x) for x in pan_record_ids],
                                              [int(x) for x in account_ids]), prepare=self.prepare)
        return pd.DataFrame(rows, columns=cols).drop(columns=["ord"])

    def online_lookup(self, pan_record_ids, account_ids):
        cols, rows = self._fetch(LOOKUP_SQL, ([int(x) for x in pan_record_ids], [int(x) for x in account_ids]), prepare=self.prepare)
        out = pd.DataFrame(rows, columns=cols).drop(columns=["ord"])
        for c in D.CARD_STATE + ACCOUNT_COLS[:-1]:
            out[c] = pd.to_numeric(out[c], errors="coerce").astype(float)
        return out

    def routing_table(self):
        cols, rows = self._fetch(ROUTING_SQL)
        return _routing_dict(dict(zip(cols, r)) for r in rows)

    def close(self):
        self._stop.set()
        self.pool.close()


def from_env():
    return LakebaseFeatureProvider()
