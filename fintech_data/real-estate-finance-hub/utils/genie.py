"""Shared Genie helper — query the governed Vantage Genie space with a hard deadline.

Returns Genie's text/rows grounding as a string, or None on timeout/failure so
callers can gracefully fall back to a Claude-only path.
"""
import os
import json

import config


def ask(question, deadline=7.0):
    """Ask the Vantage Genie space a NL data question. Returns a grounding string or None."""
    from concurrent.futures import ThreadPoolExecutor, TimeoutError as FTimeout

    def _call():
        from datetime import timedelta
        from databricks.sdk import WorkspaceClient
        p = os.environ.get("DATABRICKS_CONFIG_PROFILE")
        w = WorkspaceClient(profile=p) if p else WorkspaceClient()
        sid = config.GENIE_SPACE_ID
        msg = w.genie.start_conversation_and_wait(sid, question, timeout=timedelta(seconds=deadline))
        m = w.genie.get_message(sid, msg.conversation_id, msg.message_id)
        parts = []
        for a in (getattr(m, "attachments", None) or []):
            if getattr(a, "text", None) and a.text.content:
                parts.append(a.text.content)
            elif getattr(a, "query", None):
                res = w.genie.get_message_attachment_query_result(
                    sid, msg.conversation_id, msg.message_id, a.attachment_id)
                data = (res.statement_response.result.data_array
                        if res.statement_response and res.statement_response.result else None)
                if data:
                    parts.append("Rows: " + json.dumps(data[:12]))
        return " ".join(parts).strip() or None

    try:
        with ThreadPoolExecutor(max_workers=1) as ex:
            return ex.submit(_call).result(timeout=deadline + 1)
    except (FTimeout, Exception):  # noqa — timeout or Genie/SDK error → caller falls back
        return None
