# Databricks notebook source
# ruff: noqa: F821
# pyright: reportUndefinedVariable=false
# Note: dbutils, spark, and display are Databricks runtime globals (not available locally)
"""
Document Ingestion Notebook

Parses uploaded PDF documents, chunks by sections (for legal documents) or
paragraphs (general documents), and writes to Delta table for Vector Search indexing.

Parameters:
- file_path: Full path to PDF in Unity Catalog volume
- issuer: Borrower/company name
- doc_type: Document type (e.g., "Credit Agreement", "Certificate of Incorporation")

Output: Chunks written to `<catalog>.<schema>.loan_chunks`
"""

# COMMAND ----------
# DBTITLE 1,Setup Parameters
# These widgets work both interactively (UI text boxes) and via Job parameters
dbutils.widgets.text("file_path", "", "1. File Path")  # type: ignore[name-defined]
dbutils.widgets.text("issuer", "", "2. Issuer Name")  # type: ignore[name-defined]
dbutils.widgets.text("doc_type", "", "3. Document Type")  # type: ignore[name-defined]
dbutils.widgets.text("catalog", "", "4. Catalog")  # type: ignore[name-defined]
dbutils.widgets.text("schema", "", "5. Schema")  # type: ignore[name-defined]

# Get parameter values
file_path = dbutils.widgets.get("file_path").strip()  # type: ignore[name-defined]
issuer = dbutils.widgets.get("issuer").strip()  # type: ignore[name-defined]
doc_type = dbutils.widgets.get("doc_type").strip()  # type: ignore[name-defined]
catalog = dbutils.widgets.get("catalog").strip()  # type: ignore[name-defined]
schema = dbutils.widgets.get("schema").strip()  # type: ignore[name-defined]

# Validate required parameters
if not file_path:
    raise ValueError("file_path parameter is required")
if not issuer:
    raise ValueError("issuer parameter is required")
if not doc_type:
    raise ValueError("doc_type parameter is required")
if not catalog:
    raise ValueError("catalog parameter is required")
if not schema:
    raise ValueError("schema parameter is required")

print("Processing document:")
print(f"  File: {file_path}")
print(f"  Issuer: {issuer}")
print(f"  Doc Type: {doc_type}")

# COMMAND ----------
# DBTITLE 1,Install Dependencies
# Install pypdf for PDF parsing (this cell should be run first in Databricks)
# In Databricks, run: %pip install pypdf --quiet
# The import below assumes pypdf is available after cluster initialization
import subprocess
import sys

try:
    from pypdf import PdfReader  # type: ignore[import-unresolved]
    print("[OK] pypdf already installed")
except ImportError:
    print("[INFO] Installing pypdf...")
    subprocess.check_call([sys.executable, "-m", "pip", "install", "pypdf", "--quiet"])
    from pypdf import PdfReader  # type: ignore[import-unresolved]
    print("[OK] pypdf installed")

# COMMAND ----------
# DBTITLE 1,Imports
import os
import re
from datetime import datetime
from pyspark.sql import Row  # type: ignore[import-unresolved]
from pyspark.sql.types import StructType, StructField, StringType, TimestampType  # type: ignore[import-unresolved]

# COMMAND ----------
# DBTITLE 1,Helper Functions

def to_snake_case(text: str) -> str:
    """Convert text to snake_case for chunk IDs."""
    text = re.sub(r'[^a-zA-Z0-9\s]', ' ', text)
    text = re.sub(r'\s+', '_', text.strip().lower())
    return text


def extract_text_from_pdf(file_path: str) -> str:
    """
    Extract text from a PDF file in Unity Catalog volume.

    Args:
        file_path: Full path to PDF (e.g., /Volumes/catalog/schema/volume/file.pdf)

    Returns:
        Extracted text as a single string

    Raises:
        FileNotFoundError: If file doesn't exist
        ValueError: If PDF cannot be parsed (e.g., scanned image)
    """
    # Unity Catalog Volumes are FUSE-mounted, so the /Volumes/... path is
    # readable with standard file operations (the PdfReader call below relies
    # on this too), keeping all file access within Unity Catalog.
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"File not found: {file_path}")

    try:
        reader = PdfReader(file_path)
        text_parts = []

        for page_num, page in enumerate(reader.pages, 1):
            page_text = page.extract_text()
            if page_text:
                text_parts.append(page_text)

        full_text = "\n\n".join(text_parts)

        if not full_text.strip():
            raise ValueError(
                f"No text extracted from PDF. This may be a scanned document (image-based). "
                f"OCR is required for scanned PDFs."
            )

        return full_text

    except Exception as e:
        if "No text extracted" in str(e):
            raise
        raise ValueError(f"Failed to parse PDF: {str(e)}")


def chunk_by_paragraphs(text: str, min_chunk_length: int = 50) -> list:
    """
    Split text into paragraph-based chunks. Works well for documents that have
    clear paragraph breaks (double newlines) in extracted text.

    Args:
        text: Full document text
        min_chunk_length: Minimum characters for a valid chunk

    Returns:
        List of paragraph strings
    """
    paragraphs = re.split(r'\n\s*\n', text)

    chunks = []
    for para in paragraphs:
        cleaned = ' '.join(para.split())
        if len(cleaned) >= min_chunk_length:
            chunks.append(cleaned)

    return chunks


# Patterns that mark the start of a new section in legal documents.
# Order matters: we check these top-down and split on the first match.
LEGAL_SECTION_PATTERNS = [
    r'^ARTICLE\s+[IVXLC]+',                # ARTICLE I, ARTICLE IV, etc.
    r'^Section\s+\d+\.\d+',                 # Section 4.1, Section 5.2, etc.
    r'^\([a-z]\)\s+[A-Z]',                  # (a) Original Issue Price, (b) Dividends
    r'^\([ivx]+\)\s+',                       # (i) Senior Preference, (ii) Participation
]


def _is_section_boundary(line: str) -> bool:
    """Check whether a line marks the start of a new legal section."""
    stripped = line.strip()
    for pattern in LEGAL_SECTION_PATTERNS:
        if re.match(pattern, stripped):
            return True
    return False


def chunk_by_sections(text: str, min_chunk_length: int = 50, max_chunk_length: int = 3000) -> list:
    """
    Split legal document text into chunks based on section boundaries
    (Articles, Sections, subsections). Falls back to paragraph-based
    chunking if no section boundaries are detected.

    For legal documents like Certificates of Incorporation, the extracted
    PDF text typically has single newlines between lines with no blank-line
    paragraph breaks, so standard paragraph splitting produces one giant chunk.
    This function instead splits on structural markers in the text.

    If a chunk exceeds max_chunk_length, it is split further at sentence
    boundaries to keep chunks within a reasonable size for embedding.

    Args:
        text: Full document text
        min_chunk_length: Minimum characters for a valid chunk
        max_chunk_length: Maximum characters before splitting further

    Returns:
        List of chunk strings
    """
    lines = text.split('\n')

    # First pass: group lines into sections based on legal headings.
    sections = []
    current_lines = []

    for line in lines:
        if _is_section_boundary(line) and current_lines:
            section_text = ' '.join(l.strip() for l in current_lines if l.strip())
            if section_text:
                sections.append(section_text)
            current_lines = [line]
        else:
            current_lines.append(line)

    # Flush the last section
    if current_lines:
        section_text = ' '.join(l.strip() for l in current_lines if l.strip())
        if section_text:
            sections.append(section_text)

    # If we only got one section (no boundaries found), fall back to paragraphs.
    if len(sections) <= 1:
        return chunk_by_paragraphs(text, min_chunk_length)

    # Second pass: enforce size constraints.
    # Drop chunks that are too short, split chunks that are too long.
    chunks = []
    for section in sections:
        if len(section) < min_chunk_length:
            # Merge trivially short sections into the previous chunk if possible.
            if chunks:
                chunks[-1] = chunks[-1] + " " + section
            continue

        if len(section) <= max_chunk_length:
            chunks.append(section)
        else:
            # Split oversized sections at sentence boundaries.
            sub_chunks = _split_at_sentences(section, max_chunk_length)
            chunks.extend(sub_chunks)

    return chunks


def _split_at_sentences(text: str, max_length: int) -> list:
    """
    Split a long text block at sentence boundaries, trying to keep
    each resulting chunk under max_length characters.
    """
    # Split on sentence-ending punctuation followed by a space and uppercase letter.
    # This avoids splitting on abbreviations like "U.S." or "Inc."
    sentences = re.split(r'(?<=\.)\s+(?=[A-Z\("])', text)

    sub_chunks = []
    current = ""

    for sentence in sentences:
        candidate = (current + " " + sentence).strip() if current else sentence
        if len(candidate) <= max_length:
            current = candidate
        else:
            if current:
                sub_chunks.append(current)
            current = sentence

    if current:
        sub_chunks.append(current)

    return sub_chunks


def generate_chunk_id(issuer: str, doc_type: str, index: int) -> str:
    """Generate unique chunk ID."""
    issuer_snake = to_snake_case(issuer)
    doc_type_snake = to_snake_case(doc_type)
    return f"{issuer_snake}_{doc_type_snake}_{index:04d}"

print("[OK] Helper functions defined")

# COMMAND ----------
# DBTITLE 1,Read and Extract Text from PDF

print(f"Reading PDF: {file_path}")

try:
    raw_text = extract_text_from_pdf(file_path)
    print(f"[OK] Extracted {len(raw_text):,} characters from PDF")
    print(f"  Preview (first 500 chars):\n  {raw_text[:500]}...")
except FileNotFoundError as e:
    print(f"[ERROR] FILE NOT FOUND: {e}")
    dbutils.notebook.exit(f"ERROR: File not found - {file_path}")  # type: ignore[name-defined]
except ValueError as e:
    print(f"[ERROR] PDF PARSING ERROR: {e}")
    dbutils.notebook.exit(f"ERROR: Could not parse PDF - {str(e)}")  # type: ignore[name-defined]

# COMMAND ----------
# DBTITLE 1,Chunk Document

print("Chunking document...")

# Try section-based chunking first. It will fall back to paragraph-based
# automatically if no section boundaries are found in the text.
chunks = chunk_by_sections(raw_text, min_chunk_length=50, max_chunk_length=3000)

print(f"[OK] Created {len(chunks)} chunks")

if len(chunks) == 0:
    print("[WARNING] No chunks created. Document may be too short or poorly formatted.")
    dbutils.notebook.exit("WARNING: No chunks created from document")  # type: ignore[name-defined]

# Show chunk distribution
chunk_lengths = [len(c) for c in chunks]
print("  Chunk length stats:")
print(f"    Min: {min(chunk_lengths)} chars")
print(f"    Max: {max(chunk_lengths)} chars")
print(f"    Avg: {sum(chunk_lengths) // len(chunk_lengths)} chars")

# Preview first few chunks
print("\n  First 3 chunks preview:")
for i, chunk in enumerate(chunks[:3]):
    preview = chunk[:100] + "..." if len(chunk) > 100 else chunk
    print(f"  [{i}] {preview}")

# COMMAND ----------
# DBTITLE 1,Prepare Chunk Records

print("Preparing chunk records...")

# Extract just the filename from the path
source_file = file_path.split("/")[-1]
created_at = datetime.now()

# Create chunk records
chunk_records = []
for i, chunk_text in enumerate(chunks):
    chunk_records.append(Row(
        chunk_id=generate_chunk_id(issuer, doc_type, i),
        chunk_text=chunk_text,
        issuer=issuer,
        doc_type=doc_type,
        source_file=source_file,
        doc_uri=file_path,
        created_at=created_at
    ))

print(f"[OK] Prepared {len(chunk_records)} records")

# Preview first record
print("\n  Sample record:")
print(f"    chunk_id: {chunk_records[0].chunk_id}")
print(f"    issuer: {chunk_records[0].issuer}")
print(f"    doc_type: {chunk_records[0].doc_type}")
print(f"    source_file: {chunk_records[0].source_file}")
print(f"    doc_uri: {chunk_records[0].doc_uri}")
print(f"    chunk_text length: {len(chunk_records[0].chunk_text)} chars")

# COMMAND ----------
# DBTITLE 1,Write to Delta Table

print("Writing chunks to Delta table...")

# Define schema explicitly for clarity
table_schema = StructType([
    StructField("chunk_id", StringType(), False),
    StructField("chunk_text", StringType(), False),
    StructField("issuer", StringType(), False),
    StructField("doc_type", StringType(), False),
    StructField("source_file", StringType(), False),
    StructField("doc_uri", StringType(), True),
    StructField("created_at", TimestampType(), True)
])

# Create DataFrame
df = spark.createDataFrame(chunk_records, table_schema)  # type: ignore[name-defined]

# Target table
target_table = f"{catalog}.{schema}.loan_chunks"

try:
    # Append to Delta table
    df.write.format("delta").mode("append").saveAsTable(target_table)

    print(f"[OK] Successfully wrote {len(chunk_records)} chunks to {target_table}")

except Exception as e:
    print(f"[ERROR] DELTA WRITE ERROR: {str(e)}")
    dbutils.notebook.exit(f"ERROR: Failed to write to Delta table - {str(e)}")  # type: ignore[name-defined]

# COMMAND ----------
# DBTITLE 1,Verify Write and Summary

print("Verifying write...")

# Query to verify the chunks were written
verification_df = spark.sql(f"""
    SELECT chunk_id, issuer, doc_type, source_file, LENGTH(chunk_text) as chunk_length
    FROM {target_table}
    WHERE source_file = '{source_file}'
    ORDER BY chunk_id
    LIMIT 5
""")  # type: ignore[name-defined]

print("\n  Sample of written chunks:")
verification_df.show(truncate=False)

# Count total chunks for this document
total_chunks = spark.sql(f"""
    SELECT COUNT(*) as count
    FROM {target_table}
    WHERE source_file = '{source_file}'
""").collect()[0]['count']  # type: ignore[name-defined]

# Trigger Vector Search index sync
index_name = f"{catalog}.{schema}.loan_chunks_index"
try:
    from databricks.sdk import WorkspaceClient  # type: ignore[import-unresolved]
    client = WorkspaceClient()
    client.vector_search_indexes.sync_index(index_name)
    print(f"[OK] Triggered Vector Search index sync: {index_name}")
except Exception as e:
    print(f"[WARNING] Could not trigger index sync: {e}")

print(f"""
==============================================================
                    INGESTION COMPLETE
==============================================================
  Source File:  {source_file}
  Issuer:       {issuer}
  Doc Type:     {doc_type}
  Chunks:       {total_chunks}
  Table:        {target_table}
==============================================================

Vector Search index sync has been triggered.
The document will be queryable within a few minutes.
""")

# Exit with success message (useful for job status)
dbutils.notebook.exit(f"SUCCESS: Ingested {total_chunks} chunks from {source_file}")  # type: ignore[name-defined]
