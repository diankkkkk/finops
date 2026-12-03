"""AWM Advisor — document ingestion (Lakeflow Declarative Pipeline).

Reads synthetic SEC filings (PDF), earnings-call transcripts (text), and
trust/estate documents (PDF) from the demo.awm.files UC Volume, parses +
chunks them, and publishes Vector Search source tables in demo.awm:

  - sec_filing_chunks        (from PDF filings, parsed with ai_parse_document)
  - bronze_transcript_chunks (from .txt transcripts, split by call section)
  - trust_doc_chunks         (from trust/estate PDFs, parsed with ai_parse_document)

All are STREAMING TABLES (not materialized views): Vector Search Delta Sync can
only index a Delta table with Change Data Feed, not an MV. Streaming tables are
append-only Delta tables, so every transform below is map-only (select / explode
/ withColumn) — no groupBy or window aggregation, which would force an MV and
break the Delta Sync index. Each parsed filing element becomes one chunk; each
transcript is split into prepared_remarks / qa and then into paragraph chunks.

This is a Lakeflow Declarative Pipeline — module `pyspark.pipelines` (aliased
`dp`), NOT the legacy `dlt` module. Runs on serverless compute; checkpoints and
schema locations are managed by the pipeline runtime.
"""
from pyspark import pipelines as dp
from pyspark.sql import functions as F

VOLUME = f'{spark.conf.get("wa.volume_path", "/Volumes/demo/wealth_advisor/files")}/source_docs'
FILINGS_PATH = f"{VOLUME}/filings"
TRANSCRIPTS_PATH = f"{VOLUME}/transcripts"
TRUST_PATH = f"{VOLUME}/trust_estate_pdf"  # PDFs live here; trust_estate/ holds the .md source

# Filenames encode metadata: {SYMBOL}_{FORM}_{FY}[_Qn].{pdf,txt}
#   TCPC_8-K_2025_Q4.pdf      -> symbol=TCPC form=8-K fy=2025 q=Q4
#   AAPL_10-K_2025.pdf        -> symbol=AAPL form=10-K fy=2025 q=<null>
#   UNH_transcript_2025_Q3.txt-> symbol=UNH fy=2025 q=Q3
_FILE = F.element_at(F.split(F.col("file_path"), "/"), -1)
_STEM = F.regexp_replace(_FILE, r"\.[^.]+$", "")
_PARTS = F.split(_STEM, "_")

_CDF = {"delta.enableChangeDataFeed": "true"}


# ---------------------------------------------------------------------------
# 1. Raw ingestion — Auto Loader over the UC Volume (streaming)
# ---------------------------------------------------------------------------
@dp.table(comment="Raw PDF filings ingested from the UC Volume via Auto Loader.")
def filings_raw():
    return (
        spark.readStream.format("cloudFiles")
        .option("cloudFiles.format", "binaryFile")
        .option("pathGlobFilter", "*.pdf")
        .load(FILINGS_PATH)
        .withColumn("file_path", F.col("_metadata.file_path"))
    )


@dp.table(comment="Raw earnings-call transcripts ingested from the UC Volume via Auto Loader.")
def transcripts_raw():
    return (
        spark.readStream.format("cloudFiles")
        .option("cloudFiles.format", "text")
        .option("wholeText", "true")
        .option("pathGlobFilter", "*.txt")
        .load(TRANSCRIPTS_PATH)
        .withColumn("file_path", F.col("_metadata.file_path"))
    )


# ---------------------------------------------------------------------------
# 2. SEC filing chunks — parse each PDF, emit one chunk per parsed element.
#    Streaming + map-only: ai_parse_document + explode are per-row (stateless),
#    so this publishes as a streaming table with CDF (a valid Delta Sync source).
# ---------------------------------------------------------------------------
@dp.table(
    comment="SEC filing chunks for Vector Search (Delta Sync source).",
    table_properties=_CDF,
)
def sec_filing_chunks():
    elements = (
        spark.readStream.table("filings_raw")
        .withColumn("parsed", F.expr("ai_parse_document(content)"))
        .withColumn("file_path", F.col("file_path"))
        .select(
            "file_path",
            F.posexplode(
                F.expr("try_variant_get(parsed, '$.document.elements', 'array<variant>')")
            ).alias("pos", "el"),
        )
        .select(
            "file_path",
            "pos",
            F.expr("try_variant_get(el, '$.type', 'string')").alias("el_type"),
            F.expr("try_variant_get(el, '$.content', 'string')").alias("content"),
        )
        .filter(F.col("content").isNotNull() & (F.length(F.trim("content")) > 0))
    )
    return (
        elements.withColumn("symbol", F.element_at(_PARTS, 1))
        .withColumn("form_type", F.element_at(_PARTS, 2))
        .withColumn("fiscal_year", F.element_at(_PARTS, 3).cast("int"))
        .withColumn(
            "section_name",
            F.when(F.col("el_type").isin("section_header", "title"), F.col("content")).otherwise(
                F.lit("body")
            ),
        )
        .withColumn("chunk_text", F.trim("content"))
        .withColumn("doc_uri", F.col("file_path"))
        .withColumn("chunk_id", F.concat_ws(":", _FILE, F.col("pos").cast("string")))
        .select(
            "chunk_id", "symbol", "form_type", "section_name",
            "chunk_text", "fiscal_year", "doc_uri",
        )
    )


# ---------------------------------------------------------------------------
# 3. Transcript chunks — split on the QUESTION AND ANSWER marker, then explode
#    paragraphs. Streaming + map-only (no groupBy) -> streaming table with CDF.
# ---------------------------------------------------------------------------
@dp.table(
    comment="Earnings-call transcript chunks for Vector Search (Delta Sync source).",
    table_properties=_CDF,
)
def bronze_transcript_chunks():
    # Build a 2-element array of {call_section, body} per file, then explode.
    sectioned = spark.readStream.table("transcripts_raw").select(
        "file_path",
        F.split(F.col("value"), r"QUESTION AND ANSWER").alias("_parts"),
    ).select(
        "file_path",
        F.array(
            F.struct(
                F.lit("prepared_remarks").alias("call_section"),
                F.element_at(F.col("_parts"), 1).alias("body"),
            ),
            F.struct(
                F.lit("qa").alias("call_section"),
                F.coalesce(F.element_at(F.col("_parts"), 2), F.lit("")).alias("body"),
            ),
        ).alias("sections"),
    )
    exploded = sectioned.select(
        "file_path", F.explode("sections").alias("s")
    ).select(
        "file_path",
        F.col("s.call_section").alias("call_section"),
        F.posexplode(F.split(F.col("s.body"), r"\n\s*\n")).alias("pos", "chunk_text"),
    ).filter(F.length(F.trim("chunk_text")) > 40)
    return (
        exploded.withColumn("symbol", F.element_at(_PARTS, 1))
        .withColumn("fiscal_year", F.element_at(_PARTS, 3).cast("int"))
        .withColumn("quarter", F.element_at(_PARTS, 4))
        .withColumn(
            "chunk_id",
            F.concat_ws(":", _FILE, F.col("call_section"), F.col("pos").cast("string")),
        )
        .withColumn("doc_uri", F.col("file_path"))
        .withColumn("chunk_text", F.trim("chunk_text"))
        .select(
            "chunk_id", "symbol", "call_section", "chunk_text",
            "doc_uri", "fiscal_year", "quarter",
        )
    )


# ---------------------------------------------------------------------------
# 4. Trust/estate document raw ingestion
# ---------------------------------------------------------------------------
@dp.table(comment="Raw trust/estate PDFs ingested from the UC Volume via Auto Loader.")
def trust_docs_raw():
    return (
        spark.readStream.format("cloudFiles")
        .option("cloudFiles.format", "binaryFile")
        .option("pathGlobFilter", "*.pdf")
        .load(TRUST_PATH)
        .withColumn("file_path", F.col("_metadata.file_path"))
    )


# ---------------------------------------------------------------------------
# 5. Trust/estate document chunks — parse each PDF, emit one chunk per element.
#    Filenames: {HOUSEHOLD}_{DOCTYPE}.pdf  e.g. MILLER_TrustAgreement.pdf
#    Streaming + map-only -> streaming table with CDF (valid Delta Sync source).
# ---------------------------------------------------------------------------
@dp.table(
    comment="Trust/estate document chunks for Vector Search (Delta Sync source).",
    table_properties=_CDF,
)
def trust_doc_chunks():
    elements = (
        spark.readStream.table("trust_docs_raw")
        .withColumn("parsed", F.expr("ai_parse_document(content)"))
        .select(
            "file_path",
            F.posexplode(
                F.expr("try_variant_get(parsed, '$.document.elements', 'array<variant>')")
            ).alias("pos", "el"),
        )
        .select(
            "file_path",
            "pos",
            F.expr("try_variant_get(el, '$.type', 'string')").alias("el_type"),
            F.expr("try_variant_get(el, '$.content', 'string')").alias("content"),
        )
        .filter(F.col("content").isNotNull() & (F.length(F.trim("content")) > 0))
    )
    return (
        elements.withColumn("household", F.element_at(_PARTS, 1))
        .withColumn("doc_type", F.element_at(_PARTS, 2))
        .withColumn(
            "section_name",
            F.when(F.col("el_type").isin("section_header", "title"), F.col("content")).otherwise(F.lit("body")),
        )
        .withColumn("chunk_text", F.trim("content"))
        .withColumn("doc_uri", F.col("file_path"))
        .withColumn("chunk_id", F.concat_ws(":", _FILE, F.col("pos").cast("string")))
        .select("chunk_id", "household", "doc_type", "section_name", "chunk_text", "doc_uri")
    )
