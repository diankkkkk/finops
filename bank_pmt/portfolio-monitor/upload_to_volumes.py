#!/usr/bin/env python3
"""
Upload generated parquet files to UC Volume landing zones and PDFs to document volumes.

This stages the data so the Lakeflow Declarative Pipeline's Auto Loader can pick it up.

Usage:
    python upload_to_volumes.py [--profile ironshore-capital] [--pdfs] [--data] [--all]

Prerequisites:
    - `databricks auth token --profile ironshore-capital` must work
    - Volumes must exist:
        /Volumes/ironshore_capital_catalog/bronze/landing/
        /Volumes/ironshore_capital_catalog/document_intelligence/quarterly_packages/
"""

import argparse
import os
import subprocess
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "generated_data")
DOCS_DIR = os.path.join(BASE_DIR, "generated_docs")

CATALOG = "ironshore_capital_catalog"
LANDING_VOL = f"/Volumes/{CATALOG}/bronze/landing"
DOC_VOL = f"/Volumes/{CATALOG}/document_intelligence/quarterly_packages"

# Map parquet files to landing zone subdirectories
PARQUET_MAP = {
    "01_sei_fund_accounting.parquet": "sei_fund_accounting",
    "02_bloomberg_reference.parquet": "bloomberg_reference",
    "03_addepar_portfolios.parquet": "addepar_portfolios",
    "04_goldensource_securities.parquet": "goldensource_securities",
    "05_salesforce_deals.parquet": "salesforce_deals",
    "06_charles_river_positions.parquet": "charles_river_positions",
    "07_charles_river_orders.parquet": "charles_river_orders",
    "08_charles_river_compliance.parquet": "charles_river_compliance",
    "09_extracted_financials.parquet": "extracted_financials",
    "10_extracted_covenants.parquet": "extracted_covenants",
    "11_extracted_commentary.parquet": "extracted_commentary",
    "12_document_ingestion_log.parquet": "document_ingestion_log",
    "13_quarterly_documents.parquet": "quarterly_documents",
    "14_seismic_content.parquet": "seismic_content",
}

# PDF doc types to upload
PDF_DIRS = [
    "compliance_certificates",
    "credit_agreements",
    "financial_statements",
    "investment_memos",
    "management_letters",
]


def run_cmd(cmd: list[str], profile: str) -> bool:
    """Run a databricks CLI command."""
    full_cmd = ["databricks", "--profile", profile] + cmd
    print(f"  $ {' '.join(full_cmd)}")
    result = subprocess.run(full_cmd, capture_output=True, text=True, timeout=120)
    if result.returncode != 0:
        print(f"  ERROR: {result.stderr.strip()}")
        return False
    return True


def ensure_volume_dir(path: str, profile: str):
    """Create a directory in a UC Volume (mkdir -p equivalent)."""
    run_cmd(["fs", "mkdir", f"dbfs:{path}"], profile)


def upload_file(local_path: str, remote_path: str, profile: str) -> bool:
    """Upload a single file to UC Volume."""
    return run_cmd(["fs", "cp", local_path, f"dbfs:{remote_path}", "--overwrite"], profile)


def upload_data(profile: str):
    """Upload parquet files to landing zone subdirectories."""
    print("\n=== Uploading Parquet Data to Landing Zones ===\n")

    for filename, subdir in PARQUET_MAP.items():
        local_path = os.path.join(DATA_DIR, filename)
        if not os.path.exists(local_path):
            print(f"  SKIP: {filename} not found")
            continue

        remote_dir = f"{LANDING_VOL}/{subdir}"
        ensure_volume_dir(remote_dir, profile)

        remote_path = f"{remote_dir}/{filename}"
        print(f"  Uploading {filename} -> {remote_path}")
        upload_file(local_path, remote_path, profile)

    print("\nData upload complete.")


def upload_pdfs(profile: str):
    """Upload PDF documents to quarterly_packages volume."""
    print("\n=== Uploading PDFs to Document Intelligence Volume ===\n")

    for doc_type in PDF_DIRS:
        local_dir = os.path.join(DOCS_DIR, doc_type)
        if not os.path.exists(local_dir):
            print(f"  SKIP: {doc_type}/ not found")
            continue

        remote_dir = f"{DOC_VOL}/{doc_type}"
        ensure_volume_dir(remote_dir, profile)

        pdfs = [f for f in os.listdir(local_dir) if f.endswith(".pdf")]
        print(f"  Uploading {len(pdfs)} PDFs from {doc_type}/")

        for pdf in pdfs:
            local_path = os.path.join(local_dir, pdf)
            remote_path = f"{remote_dir}/{pdf}"
            upload_file(local_path, remote_path, profile)

    print("\nPDF upload complete.")


def main():
    parser = argparse.ArgumentParser(description="Upload demo data to Databricks UC Volumes")
    parser.add_argument("--profile", default="ironshore-capital", help="Databricks CLI profile")
    parser.add_argument("--data", action="store_true", help="Upload parquet files only")
    parser.add_argument("--pdfs", action="store_true", help="Upload PDFs only")
    parser.add_argument("--all", action="store_true", help="Upload everything")
    args = parser.parse_args()

    if not any([args.data, args.pdfs, args.all]):
        args.all = True

    if args.all or args.data:
        upload_data(args.profile)
    if args.all or args.pdfs:
        upload_pdfs(args.profile)


if __name__ == "__main__":
    main()
