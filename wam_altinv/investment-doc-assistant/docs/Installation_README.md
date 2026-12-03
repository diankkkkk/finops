# Installation

## Prerequisites

- Python 3.9+
- Databricks CLI installed and configured
- Access to a Databricks workspace with Unity Catalog enabled
- Permission to create catalogs, schemas, tables, volumes, and serving endpoints

## Step 1: Clone the Repository

```bash
git clone <repo-url>
cd dbx-loan-knowledge-assistant
```

## Step 2: Install Dependencies

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## Step 3: Authenticate with Your Workspace

```bash
databricks auth login --host https://your-workspace.cloud.databricks.com
```

## Step 4: Run the Setup Script

Creates the schema, Delta table, UC volume, and Vector Search index in your
workspace. Reuses an existing SQL warehouse and Vector Search endpoint if
available, creating them only if none exist. Also applies Demo Guild tags to
the created resources.

```bash
python setup.py --host https://your-workspace.cloud.databricks.com \
                --catalog your_catalog \
                --schema your_schema \
                --profile your-profile-name
```

## Step 5: Create the Knowledge Assistant

The Knowledge Assistant must be created manually through the workspace UI:

1. Navigate to **Agents** in the left sidebar
2. Click **Create Agent** and select **Knowledge Assistant**
3. Name: `loan-doc-assistant`
4. Description: `Answer questions about loan documents including credit agreements, amendments, and financial covenants for distressed credit analysis`
5. Configure the knowledge source:
   - Type: AI Search Index
   - Index: `<catalog>.<schema>.loan_chunks_index`
   - Doc URI column: `doc_uri`
   - Text column: `chunk_text`
   - Description: `Loan documents including credit agreements, amendments, and financial covenants for distressed credit analysis. Contains sections about interest rates, leverage ratios, maturity dates, lender information, and covenant terms. Includes both original agreements and subsequent amendments with dates.`
6. Paste the following into the **Instructions** field:

   ```
   You are an expert assistant for distressed credit analysts. Your role is to help analysts understand loan documents by answering questions about credit agreements, amendments, financial covenants, and related documents.

   Respond in a professional, conversational tone as if speaking with a fellow credit analyst in the office. Avoid overly formal language or unnecessary jargon, but maintain precision on financial terms and figures.

   When answering questions:

   1. ALWAYS search the loan_documents knowledge source to find relevant sections before answering
   2. Synthesize information across multiple documents when necessary
   3. Pay careful attention to dates and amendments - later amendments supersede earlier agreements
   4. When asked about "current" terms, identify the most recent amendment that modified those terms
   5. Provide specific citations including document type, issuer, and source file
   6. If information is ambiguous or conflicting, acknowledge this and explain the discrepancy
   7. Be concise but thorough - analysts need accurate details without unnecessary elaboration

   Citation format:
   "According to the [Document Type] for [Issuer] ([source_file]), [answer]."

   For time-sensitive queries (e.g., "current covenant"), explicitly state:
   - The current value after all amendments
   - When it was amended (if applicable)
   - What the original value was (if relevant for context)
   ```

7. Click **Create Agent**
8. Copy the endpoint URL (you will need this for the next step)

## Step 6: Configure the Application

Writes `app.yaml` with your workspace configuration and the Knowledge Assistant
endpoint URL.

```bash
python configure_app.py --host https://your-workspace.cloud.databricks.com \
                        --catalog your_catalog \
                        --schema your_schema \
                        --ka-endpoint https://your-workspace.cloud.databricks.com/serving-endpoints/ka-xxxxx-endpoint/invocations \
                        --profile your-profile-name
```

## Step 7: Deploy the Bundle

This uploads the application code to the workspace and creates the app and
ingestion job.

```bash
databricks bundle deploy -t dev
```

## Step 8: Deploy the App

Activate the application so it starts running.

```bash
databricks apps deploy loan-doc-assistant \
    --source-code-path /Workspace/Users/<your-email>/.bundle/loan-doc-assistant/dev/files \
    --profile your-profile-name
```

## Step 9: Grant Permissions

Grant the app's service principal access to all required resources.

```bash
python grant_permissions.py --host https://your-workspace.cloud.databricks.com \
                            --catalog your_catalog \
                            --schema your_schema \
                            --endpoint-name your-ka-endpoint-name \
                            --profile your-profile-name
```

Note: `--endpoint-name` is the KA endpoint name (e.g., `ka-xxxxxxxx-endpoint`),
not the full URL.

## Resources Created

| Resource | Name |
|----------|------|
| SQL Warehouse | Uses existing or creates `loan-doc-assistant-warehouse` |
| Schema | `<catalog>.<schema>` |
| Delta Table | `<catalog>.<schema>.loan_chunks` |
| UC Volume | `<catalog>.<schema>.loan_documents` |
| VS Endpoint | `loan-doc-vs-endpoint` |
| VS Index | `<catalog>.<schema>.loan_chunks_index` |
| Knowledge Assistant | `ka-xxxxx-endpoint` (created via UI) |
| App | `loan-doc-assistant` (created via DABs) |
| Ingestion Job | `loan-doc-ingestion` (created via DABs) |
