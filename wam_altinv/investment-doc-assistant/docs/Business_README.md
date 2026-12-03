# Business Context

## Use Case

Private investing is document-intensive. A single investment deal can accumulate
dozens of documents over its life — e.g. original credit agreements, articles of incorporation, amendments,intercreditor agreements, financial statements, and side letters. Answering
a straightforward question like "what is the current leverage covenant?"
requires reading multiple documents, identifying which terms have been
amended, and synthesizing the current state.

This application enables investment analysts to upload deal documents and query
them in natural language. The system retrieves relevant passages across the
full document set, reasons about temporal precedence (amendments supersede
originals), and returns answers with citations linking back to source PDFs.

## Target Audience

- Equity investors
- Investors providing bridge financing
- Investment Banks
- Distressed credit analysts
- Loan workout and restructuring teams
- Portfolio managers monitoring covenant compliance
- Limited Partner investment vehicles investing in private side-pockets along a General Partner

## Key Capabilities

- Natural language Q&A across multi-document investment portfolios
- Cross-document temporal reasoning (identifies current terms vs. superseded ones)
- Source citations with clickable links to originating PDFs and quoted passages
- Document upload with automatic ingestion, chunking, and indexing
- Section-aware chunking optimized for legal document structure

## Why This Matters

- Questions that take 30-45 minutes of manual searching answered in seconds
- Every query searches the full document set, reducing risk of missed information
- Citations close the trust gap — analysts verify any answer with one click
- Junior and senior analysts get the same retrieval quality
- Data never egresses to Frontier Models and remains within Databricks
- Data access is governed centrally via Unity Catalog providing one permission surface

## Slide Deck

The slide deck below covers the value prop of the demo to customers, investment personas the demo is applicable to, as well as a script with screenshots on how account teams can demo the app to customers.

https://drive.google.com/drive/folders/1QCDZjePxv1HpNQRGDmhb8pgIF0hwNWTC?usp=drive_link

## Related Content

A blog for the application is provided via the link below:

https://medium.com/@financedataguy/ai-document-analysis-for-private-investors-with-databricks-2f2b4a9fcd0d
