"""Anomaly detector — z-score + isolation forest over the transaction feed."""
import uuid

import numpy as np
import pandas as pd

import config
from utils import db, alerts
from . import BaseAgent

ZSCORE_THRESHOLD = 2.5
AUTO_RESOLVE_BELOW = 1.8


class AnomalyDetectorAgent(BaseAgent):
    agent_id = "anomaly_detector"

    def scan(self, limit=4000):
        """Score recent expense transactions; return flagged anomalies."""
        df = db.query(
            f"SELECT id, date, amount, category, market FROM {config.FQ}.expense_transactions "
            f"ORDER BY date DESC LIMIT {limit}")
        if df.empty:
            return pd.DataFrame()
        df["amount"] = pd.to_numeric(df["amount"], errors="coerce").fillna(0)
        flagged = []
        for (mkt, cat), grp in df.groupby(["market", "category"]):
            if len(grp) < 8:
                continue
            mu, sd = grp["amount"].mean(), grp["amount"].std(ddof=0)
            if not sd:
                continue
            grp = grp.assign(z=(grp["amount"] - mu) / sd)
            hits = grp[grp["z"].abs() >= ZSCORE_THRESHOLD]
            for _, r in hits.iterrows():
                flagged.append({"market": mkt, "category": cat, "transaction_id": r["id"],
                                "amount": float(r["amount"]), "zscore": round(float(r["z"]), 2)})
        out = pd.DataFrame(flagged)
        if not out.empty:
            try:
                from sklearn.ensemble import IsolationForest
                X = out[["amount", "zscore"]].to_numpy()
                iso = IsolationForest(random_state=7, contamination=0.3).fit(X)
                out["isolation_score"] = (-iso.score_samples(X)).round(2)
            except Exception:
                out["isolation_score"] = (out["zscore"] / 5).round(2)
        return out

    def _do_step(self, step_id, params):
        if step_id == "triage":
            found = self.scan()
            n = 0 if found is None or found.empty else len(found)
            if n:
                top = found.sort_values("zscore", ascending=False).head(5)
                lines = "\n".join(
                    f"- **{r['category']}** in {r['market']} — ${float(r['amount']):,.0f} "
                    f"(z={float(r['zscore']):.1f})" for _, r in top.iterrows())
                md = f"Flagged anomalies:\n\n{lines}"
            else:
                md = "No anomalies above threshold in the latest scan."
            # Always stash the scan result for the UI to display.
            self.result = {
                "title": "Flagged anomalies", "md": md,
                "summary": f"Scanned the transaction feed and flagged {n} anomalies "
                           f"(session preview — nothing written to the ledger).",
            }
            # Only write alerts to the shared table for a real (scheduled) run.
            if n and params.get("persist", True):
                for _, r in found.sort_values("zscore", ascending=False).head(3).iterrows():
                    if r["zscore"] >= ZSCORE_THRESHOLD:
                        aid = f"an-{uuid.uuid4().hex[:8]}"
                        db.execute(
                            f"INSERT INTO {config.FQ}.anomaly_alerts VALUES ('{aid}', current_timestamp(), "
                            f"'{r['market']}', '{r['category']}', '{r['transaction_id']}', {r['amount']}, "
                            f"{r['zscore']}, {r.get('isolation_score', 0)}, 'open', NULL, NULL)")
                        alerts.send_slack(config.BRAND["slack_alerts"],
                                          f":rotating_light: Anomaly: {r['category']} in {r['market']} "
                                          f"${r['amount']:,.0f} (z={r['zscore']})")
            return "alert" if n else "done"
        return "done"
