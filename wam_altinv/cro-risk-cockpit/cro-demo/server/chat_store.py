"""Chat history persistence layer (Lakebase / Postgres).

Connects to the `risk-cockpit-db` Lakebase instance and provides
save/load primitives backed by the `risk_cockpit.chat_conversations`
and `risk_cockpit.chat_messages` tables.

Auth model:
- The app's M2M OAuth token is used to mint a short-lived Lakebase credential
  via /api/2.0/database/credentials. This credential serves as the Postgres
  password for the SP. Tokens last ~60 minutes; we cache and refresh.
- Each connection is opened, used, and closed (no persistent pool needed for
  this low-traffic chat surface).
"""
from __future__ import annotations
import json
import os
import time
import uuid
from typing import Optional

import psycopg2
import psycopg2.extras
import urllib.request
import urllib.parse

import server.db as _db

INSTANCE_NAME   = "risk-cockpit-db"
PG_HOST         = "ep-royal-unit-d2hgwrxd.database.us-east-1.cloud.databricks.com"
PG_PORT         = 5432
PG_DB           = "databricks_postgres"
SCHEMA          = "risk_cockpit"

_cred_cache: dict = {"token": "", "expires_at": 0.0}


def _mint_credential() -> str:
    """Get a Lakebase password.

    Two-tier strategy:
      1. Use the SDK's database client to mint a per-instance credential. This
         works in apps where the SP has CAN_CONNECT on the instance.
      2. If the SDK call isn't available, fall back to the M2M bearer token
         itself — Lakebase native login accepts OAuth tokens directly.
    """
    global _cred_cache
    now = time.time()
    if _cred_cache["token"] and now < _cred_cache["expires_at"]:
        return _cred_cache["token"]

    # Tier 1: SDK-mediated credential
    try:
        from databricks.sdk import WorkspaceClient
        w = WorkspaceClient()
        cred = w.database.generate_database_credential(
            request_id=str(uuid.uuid4()),
            instance_names=[INSTANCE_NAME],
        )
        token = getattr(cred, "token", None) or cred.as_dict().get("token", "")
        if token:
            _cred_cache = {"token": token, "expires_at": now + 1500}
            return token
    except Exception as e:
        print(f"[chat_store] SDK credential mint failed: {e}")

    # Tier 2: raw bearer token (Lakebase accepts OAuth tokens as the PG password)
    api_token = _db._get_token()
    if not api_token:
        raise RuntimeError("No Databricks token available for Lakebase login")
    _cred_cache = {"token": api_token, "expires_at": now + 1500}
    return api_token


def _connect():
    """Open a Postgres connection.

    User selection:
      - In a Databricks App: DATABRICKS_CLIENT_ID is the SP's UUID, which is
        the Postgres role name auto-provisioned by Lakebase.
      - Local dev: fall back to PG_USER env or the developer's email.
    """
    pw = _mint_credential()
    user = os.environ.get("DATABRICKS_CLIENT_ID") or os.environ.get(
        "PG_USER", "suresh.sethuramaswamy@databricks.com"
    )
    return psycopg2.connect(
        host=PG_HOST, port=PG_PORT, dbname=PG_DB,
        user=user, password=pw, sslmode="require",
        connect_timeout=10,
    )


def ensure_conversation(conv_id: str, user_email: str, fund_id: str, title: Optional[str] = None) -> None:
    """Idempotent: insert the conversation row if it doesn't exist; bump last_msg_at otherwise."""
    with _connect() as conn, conn.cursor() as cur:
        cur.execute(
            f"""
            INSERT INTO {SCHEMA}.chat_conversations (conv_id, user_email, title, fund_id_last, last_msg_at)
            VALUES (%s, %s, %s, %s, NOW())
            ON CONFLICT (conv_id) DO UPDATE
              SET last_msg_at = NOW(),
                  fund_id_last = EXCLUDED.fund_id_last
            """,
            (conv_id, user_email, title, fund_id),
        )


def save_message(
    conv_id: str,
    user_email: str,
    fund_id: str,
    role: str,
    content: str,
    sql_used: Optional[str] = None,
    source: Optional[str] = None,
    is_error: bool = False,
) -> None:
    """Insert a single message row. role ∈ {'user','assistant'}."""
    with _connect() as conn, conn.cursor() as cur:
        cur.execute(
            f"""
            INSERT INTO {SCHEMA}.chat_messages
              (conv_id, user_email, fund_id, role, content, sql_used, source, is_error)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (conv_id, user_email, fund_id, role, content, sql_used, source, is_error),
        )


def list_conversations(user_email: str, limit: int = 30) -> list[dict]:
    """Return user's most recent conversations (newest first)."""
    with _connect() as conn, conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
        cur.execute(
            f"""
            SELECT conv_id, title, fund_id_last,
                   created_at, last_msg_at,
                   (SELECT COUNT(*) FROM {SCHEMA}.chat_messages m WHERE m.conv_id = c.conv_id) AS msg_count
            FROM {SCHEMA}.chat_conversations c
            WHERE user_email = %s
            ORDER BY last_msg_at DESC
            LIMIT %s
            """,
            (user_email, limit),
        )
        return [dict(r) for r in cur.fetchall()]


def load_history(user_email: str, conv_id: str, limit: int = 100) -> list[dict]:
    """Return messages for a conversation (oldest first), scoped to the user."""
    with _connect() as conn, conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
        cur.execute(
            f"""
            SELECT m.role, m.content, m.fund_id, m.sql_used, m.source, m.is_error, m.ts
            FROM {SCHEMA}.chat_messages m
            JOIN {SCHEMA}.chat_conversations c ON c.conv_id = m.conv_id
            WHERE m.conv_id = %s AND c.user_email = %s
            ORDER BY m.ts ASC
            LIMIT %s
            """,
            (conv_id, user_email, limit),
        )
        return [dict(r) for r in cur.fetchall()]


def latest_conversation(user_email: str) -> Optional[dict]:
    """Return the user's most recent conversation, if any."""
    convs = list_conversations(user_email, limit=1)
    return convs[0] if convs else None
