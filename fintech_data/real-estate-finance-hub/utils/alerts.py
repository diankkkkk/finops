"""Slack + email dispatch helpers.

In the demo these log the intended message and return success. In production
wire SLACK_BOT_TOKEN / an email provider. Never raises.
"""
import os
import requests


def send_slack(channel, text):
    token = os.environ.get("SLACK_BOT_TOKEN")
    if not token:
        print(f"[slack:{channel}] {text}")
        return {"ok": True, "simulated": True}
    try:
        r = requests.post(
            "https://slack.com/api/chat.postMessage",
            headers={"Authorization": f"Bearer {token}"},
            json={"channel": channel, "text": text}, timeout=15)
        return r.json()
    except Exception as e:  # noqa
        print(f"[slack error] {e}")
        return {"ok": False, "error": str(e)}


def send_email(to, subject, body):
    # Placeholder: log only. Wire Gmail MCP / SMTP for production.
    recipients = to if isinstance(to, str) else ", ".join(to)
    print(f"[email -> {recipients}] {subject}\n{body[:200]}")
    return {"ok": True, "simulated": True}
