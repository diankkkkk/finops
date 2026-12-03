from fastapi import APIRouter
from ..lakehouse import sql, f, i
from ..scenarios import TOKENIZED_STEPS, NOVA_STEPS, NOVA_CHAIN
from .transaction360 import transaction_360
from .aml import aml_center

router = APIRouter()


@router.get("/demo/tokenized")
def demo_tokenized():
    """RUN TOKENIZED PAYMENT — 10 deterministic scripted steps + the live 360 proof."""
    proof = transaction_360("0xc88f6344cb90653686787279cdafc114e6acaecfb685ab1a69660a7b6579507f")
    return {"steps": TOKENIZED_STEPS, "proof": proof}


@router.get("/demo/suspicious")
def demo_suspicious():
    """SIMULATE SUSPICIOUS ACTIVITY — walk Nova's chain, end on alert + Lakebase case."""
    center = aml_center()
    return {
        "steps": NOVA_STEPS,
        "chain": NOVA_CHAIN,
        "alert": center.get("nova"),
        "case": center.get("nova_case"),
    }
