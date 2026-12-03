"""Add the meridian_documents corpus table to a Genie space definition.

Idempotent: re-running replaces the previously added entries (matched by id).
Used two ways:
  python3 genie/add_meridian_documents.py genie/genie_space.json   # curated file (source schema)
  python3 genie/add_meridian_documents.py live.json <catalog.schema> # a live serialized_space dump
The table itself is built by src/deploy/build_meridian_documents.sql.
"""
import json
import sys

SRC_PREFIX = "proserv.knowledge_intelligence_hub"

INSTRUCTION_ID = "30000000000000000000000000000002"
INSTRUCTION = """MERIDIAN DOCUMENTS ({P}.meridian_documents) — the actual document corpus: one row per PDF in the Meridian volume, with metadata plus the FULL extracted text (body_text) and a one-sentence AI summary. Use this table for any question about what documents SAY or CONTAIN, specific clients, engagements, frameworks, topics, owners/SMEs, or the intake inbox. Use the gold_/silver_ tables only for lifecycle/health analytics.
- collection: 'inbox' = 100 raw intake documents captured from source systems and awaiting sanitization (status 'pending_triage', sensitivity_tier 'Unclassified', titles end '(UNSANITIZED DRAFT)'); 'knowledge_base' = 155 published firm-knowledge documents (status 'active' or 'stale'). 'Inbox', 'intake', 'raw', 'unsanitized', 'new captures' mean collection = 'inbox'. 'Published', 'knowledge base', 'KB' mean collection = 'knowledge_base'.
- content_type values: inbox = intake_record, clinical_summary, engagement_notes, case_study, proposal_sow, engagement_deliverable; knowledge_base = thought_leadership, case_study, engagement_deliverable, methodology, proposal_sow, expert_bio, benchmark.
- sensitivity_tier (knowledge_base): Green = public/cleared for reuse, Yellow = firm-internal, Blue = client-confidential, Purple = privileged/partner approval. Inbox docs are 'Unclassified'.
- practice: Strategy & Corporate Finance, Data & AI, Technology & Digital, Risk & Regulatory, Customer & Growth, People & Organization, Sustainability & ESG, Operations. region: North America, EMEA, APAC, LATAM. industry: Healthcare & Life Sciences, Consumer Goods & Retail, Financial Services, TMT, Industrial & Manufacturing, Energy & Utilities, Public Sector.
- framework is the Meridian proprietary method (e.g. 'Horizon Growth Model', 'Intelligence Stack', 'LeanBridge', 'RiskLens', 'Data Trust Framework'). owner/sme are Meridian people; client_name is the client (NULL for anonymized docs).
- has_pii / has_phi / has_financials / has_client_name flag sensitive content that sanitization must remove.
TEXT SEARCH RULES: for 'which documents mention/discuss/cover X' or 'what do we have on X', search case-insensitively across title, topic, summary and body_text, e.g. WHERE (title ILIKE '%x%' OR topic ILIKE '%x%' OR summary ILIKE '%x%' OR body_text ILIKE '%x%'); split multi-word ideas into separate ILIKE terms joined with OR. Always return doc_id, title, collection, client_name, practice, industry and summary (never SELECT body_text in full — use substr(body_text, 1, 400) if an excerpt is needed). For 'what does document X say / summarize X', select summary and substr(body_text, 1, 2000) for that doc_id or title and answer from that text. Mention the doc_id of every document you cite."""

SAMPLE_QUESTIONS = [
    ("1000000000000000000000000000000c", "What's in the intake inbox, by industry and document type?"),
    ("1000000000000000000000000000000d", "Which inbox documents contain PHI or PII that must be sanitized?"),
    ("1000000000000000000000000000000e", "Which documents discuss cloud migration, and what do they say?"),
    ("1000000000000000000000000000000f", "Which frameworks have the most published knowledge-base documents?"),
]

EXAMPLES = [
    (
        "20000000000000000000000000000011",
        "How many documents are in the intake inbox versus the knowledge base?",
        """SELECT collection, COUNT(*) AS documents,
       SUM(CASE WHEN has_pii OR has_phi THEN 1 ELSE 0 END) AS with_pii_or_phi
FROM {P}.meridian_documents
GROUP BY collection
ORDER BY collection""",
    ),
    (
        "2000000000000000000000000000000d",
        "What's in the intake inbox, by industry and document type?",
        """SELECT industry, content_type, COUNT(*) AS documents
FROM {P}.meridian_documents
WHERE collection = 'inbox'
GROUP BY industry, content_type
ORDER BY documents DESC""",
    ),
    (
        "2000000000000000000000000000000e",
        "Which inbox documents contain PHI or PII that must be sanitized?",
        """SELECT doc_id, title, client_name, industry, content_type, has_pii, has_phi, has_financials, summary
FROM {P}.meridian_documents
WHERE collection = 'inbox' AND (has_pii OR has_phi)
ORDER BY has_phi DESC, industry, doc_id""",
    ),
    (
        "2000000000000000000000000000000f",
        "Which documents discuss cloud migration, and what do they say?",
        """SELECT doc_id, title, collection, client_name, practice, industry, summary
FROM {P}.meridian_documents
WHERE title ILIKE '%cloud migration%' OR topic ILIKE '%cloud migration%'
   OR summary ILIKE '%cloud migration%' OR body_text ILIKE '%cloud migration%'
ORDER BY collection, last_updated DESC""",
    ),
    (
        "20000000000000000000000000000010",
        "Which frameworks have the most published knowledge-base documents?",
        """SELECT framework, COUNT(*) AS documents, SUM(reuse_count) AS total_reuse
FROM {P}.meridian_documents
WHERE collection = 'knowledge_base'
GROUP BY framework
ORDER BY documents DESC""",
    ),
]


def apply(space: dict, prefix: str) -> dict:
    table_id = f"{prefix}.meridian_documents"
    tables = space.setdefault("data_sources", {}).setdefault("tables", [])
    if not any(t["identifier"] == table_id for t in tables):
        tables.append({"identifier": table_id})
    tables.sort(key=lambda t: t["identifier"])

    instr = space.setdefault("instructions", {})
    texts = [t for t in instr.setdefault("text_instructions", []) if t.get("id") != INSTRUCTION_ID]
    # Genie allows a single text instruction: append our section to it.
    body = INSTRUCTION.format(P=prefix)
    if texts:
        content = [c for c in texts[0]["content"] if not c.startswith("\nMERIDIAN DOCUMENTS")]
        texts[0]["content"] = content + ["\n" + body]
    else:
        texts.append({"id": INSTRUCTION_ID, "content": [body]})
    instr["text_instructions"] = texts

    ids = {q[0] for q in SAMPLE_QUESTIONS}
    sq = [q for q in space.setdefault("config", {}).setdefault("sample_questions", []) if q["id"] not in ids]
    sq += [{"id": i, "question": [q]} for i, q in SAMPLE_QUESTIONS]
    space["config"]["sample_questions"] = sorted(sq, key=lambda q: q["id"])

    ids = {e[0] for e in EXAMPLES}
    ex = [e for e in instr.setdefault("example_question_sqls", []) if e["id"] not in ids]
    for i, q, s in EXAMPLES:
        lines = s.format(P=prefix).split("\n")
        ex.append({"id": i, "question": [q], "sql": [l + "\n" for l in lines[:-1]] + [lines[-1]]})
    instr["example_question_sqls"] = sorted(ex, key=lambda e: e["id"])
    return space


if __name__ == "__main__":
    path = sys.argv[1]
    prefix = sys.argv[2] if len(sys.argv) > 2 else SRC_PREFIX
    with open(path) as f:
        space = json.load(f)
    with open(path, "w") as f:
        json.dump(apply(space, prefix), f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(f"updated {path} ({prefix})")
