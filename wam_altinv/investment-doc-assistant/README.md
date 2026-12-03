# Investment Doc Knowledge Assistant

A Databricks-powered RAG (Retrieval-Augmented Generation) application that helps investment analysts upload deal documents (e.g. Articles of Incorporation, Loan docs, etc) and query them using natural language. The system indexes documents using Vector Search and provides accurate answers with citations using Databricks Agent Bricks.

## Architecture

Investment Doc Assistant Architecture: https://drive.google.com/drive/folders/1QCDZjePxv1HpNQRGDmhb8pgIF0hwNWTC?usp=drive_link

## Project Structure

```
dbx-loan-knowledge-assistant/
├── app/                  # Streamlit web application
│   ├── main.py          # Application entry point
│   ├── components/      # UI components (chat, sidebar)
│   └── utils/           # Helper modules (config, API clients)
├── notebooks/           # Databricks notebooks for data processing
│   └── ingestion.py    # Document parsing, chunking, and Delta writes
├── data/               # Test documents (gitignored)
└── docs/               # Project documentation
```

**Key directories:**
- `app/` - Streamlit interface for analysts to upload docs and ask questions
- `notebooks/` - Databricks notebooks that process documents and write to Delta tables
- `data/` - Synthetic demo documents

## Setup

For how to install and setup the customer demo, please reference Installation_README.md.

## Usage

For instructions on how to use the customer demo, please see Business_README.md. 

## Enablement

Google drive with pitch deck (pitch deck includes the demo script in the slide notes) and demo video.

https://drive.google.com/drive/folders/1QCDZjePxv1HpNQRGDmhb8pgIF0hwNWTC?usp=drive_link

## Data collection

To measure this demo's adoption, the app reports a usage event when a page is opened, through [dbdemos-tracker](https://github.com/databricks-field-eng/dbdemos-tracker): the page, the workspace id and, for @databricks.com users only, a SHA-256 hash of the email; nothing else. It shows who uses it by team on its go/buildpad page, and is used for that only, not for marketing. To disable it, set the environment variable `DBDEMOS_TRACKER_DISABLED=1` (in the app's environment).
