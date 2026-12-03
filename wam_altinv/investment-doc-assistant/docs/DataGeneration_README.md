# Sample Data

## Overview

The demo uses synthetic incorporation documents representing a fictional company
(Acme Corporation). These documents are uploaded through the app UI during
the demo to showcase the ingestion pipeline and cross-document reasoning.

## Documents

- **Acme_Certificate_of_Incorporation_Original.pdf** — Original certificate with founding terms, capital structure, and governance provisions
- **Acme_Corporation_Amended_Restated_Certificate_of_Incorporation.pdf** — Amended and restated version that modifies original terms that adds an additional layer of capital within Acme's capital stack.

## Purpose

These two documents demonstrate the app's core capability: temporal reasoning
across related documents. When both are uploaded, the Knowledge Assistant
correctly identifies that the amended certificate supersedes the original
and synthesizes current terms with citations to both sources.

## How to Use

1. Launch the app
2. Upload the original certificate first (Acme_Certificate_of_Incorporation_Original.pdf)
   - Issuer: "Acme Corporation"
   - Document Type: "Certificate of Incorporation"
3. Upload the amendment second (Acme_Corporation_Amended_Restated_Certificate_of_Incorporation.pdf)
   - Issuer: "Acme Corporation"
   - Document Type: "Amended and Restated Certificate of Incorporation"
4. Query the assistant to see cross-document reasoning in action
   - Example question: "What is the liquidation preference for Series B Equity and what do the Series B holders get paid before the Series A holders receive any distributions?"

## Data Generation

The sample PDFs are already provided in the `data/` directory and are ready to
use, so no generation step is required for the standard demo flow.

If you need to regenerate them from scratch (for example, to tweak the terms or
to avoid relying on the committed binary files), run the generator:

```bash
pip install reportlab   # only needed for data generation, not by the app
python generate_sample_data.py            # writes into data/ by default
python generate_sample_data.py --output-dir /tmp/sample_docs
```

The generator recreates both documents deterministically:

- **Acme_Certificate_of_Incorporation_Original.pdf** — Series A only, with a
  1.0x Series A liquidation preference.
- **Acme_Corporation_Amended_Restated_Certificate_of_Incorporation.pdf** —
  adds a Series B Preferred that ranks senior to Series A with a 1.5x
  liquidation preference, which drives the cross-document temporal reasoning
  the demo showcases.

These documents are fully synthetic and contain no real customer data, company
names, or proprietary information.
