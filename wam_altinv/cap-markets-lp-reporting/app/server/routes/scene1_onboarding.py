"""SCENE 1 -- LP onboarding and accreditation.

Built LAST by design (master plan cycle-2 finding #10): this is the least
differentiated scene in the PRD -- generic KYC/sanctions machinery that exists in
many products -- so if time runs short it should be what is missing, not the
payoff. Kept deliberately thin: it establishes that side-letter terms BECOME
structured data, which is the part that matters downstream.
"""
from __future__ import annotations

import sys
from pathlib import Path

from fastapi import APIRouter

REPO = next((p for p in Path(__file__).resolve().parents
             if (p / "config" / "demo_config.py").exists()),
            Path(__file__).resolve().parents[3])
sys.path.insert(0, str(REPO))
from server.config import SCHEMA, PERIOD                    # noqa: E402
from server.sql_client import query                          # noqa: E402

router = APIRouter(tags=["scene1"])


@router.get("/onboarding/{account_id}")
def onboarding(account_id: str):
    """Document queue + the risk checks resolved, per LP."""
    docs = query(f"""SELECT side_letter_id AS document_id, document_name,
                            execution_date, page_count, 'side_letter' AS document_type,
                            'parsed' AS status
                     FROM {SCHEMA}.lp_side_letters WHERE account_id = '{account_id}'""")
    terms = query(f"""SELECT COUNT(*) AS extracted_terms,
                             ROUND(MIN(extraction_confidence), 2) AS min_confidence
                      FROM {SCHEMA}.lp_side_letter_terms WHERE account_id = '{account_id}'""")
    obligations = query(f"""SELECT obligation, jurisdiction, status
                            FROM {SCHEMA}.lp_regulatory_obligations
                            WHERE account_id = '{account_id}' ORDER BY obligation""")
    inv = query(f"""SELECT i.investor_name, i.investor_type, i.domicile
                    FROM {SCHEMA}.lp_commitments c
                    JOIN {SCHEMA}.lp_investors i USING (investor_id)
                    WHERE c.account_id = '{account_id}'""")
    conf = (terms[0].get("min_confidence") if terms else None)
    return {
        "account_id": account_id,
        "investor": inv[0] if inv else {},
        "documents": docs,
        "extraction": terms[0] if terms else {},
        "checks": [
            {"check": "accreditation", "status": "cleared"},
            {"check": "sanctions_screening", "status": "cleared"},
            {"check": "pep_screening", "status": "cleared"},
            {"check": "fatca_crs", "status": "cleared" if any(
                o["obligation"] == "FATCA/CRS" for o in obligations) else "n/a"},
            {"check": "side_letter_extraction",
             "status": "review_required" if (conf is not None and float(conf) < 0.80) else "cleared",
             "detail": f"min extraction confidence {conf}"},
        ],
        "regulatory_obligations": obligations,
    }
