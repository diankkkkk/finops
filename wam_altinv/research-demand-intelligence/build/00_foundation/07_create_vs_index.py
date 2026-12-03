#!/usr/bin/env python3
"""Create a delta-sync Vector Search index over filing_chunks."""
import sys, os
from databricks.sdk import WorkspaceClient
from databricks.sdk.service.vectorsearch import (
    DeltaSyncVectorIndexSpecRequest, EmbeddingSourceColumn, EndpointType,
    PipelineType, VectorIndexType,
)

PROFILE = os.environ.get("APP_PROFILE", "DEFAULT")
ENDPOINT = os.environ.get("APP_VS_ENDPOINT", "research-vs-endpoint")
CATALOG = os.environ.get("APP_CATALOG", "ray_serverless_catalog")
SCHEMA = os.environ.get("APP_SCHEMA", "research_demand_intelligence")
SOURCE = f"{CATALOG}.{SCHEMA}.filing_chunks"
INDEX = f"{CATALOG}.{SCHEMA}.filing_chunks_vs_index"
EMBED = "databricks-gte-large-en"

w = WorkspaceClient(profile=PROFILE)

# Ensure the Vector Search endpoint exists (create + wait for ONLINE if missing),
# so a fresh workspace doesn't need a manual pre-step.
endpoints = [e.name for e in (w.vector_search_endpoints.list_endpoints() or [])]
if ENDPOINT not in endpoints:
    print("Creating Vector Search endpoint:", ENDPOINT, "(this can take a few minutes)")
    w.vector_search_endpoints.create_endpoint_and_wait(
        name=ENDPOINT, endpoint_type=EndpointType.STANDARD
    )
    print("Endpoint online:", ENDPOINT)
else:
    print("Endpoint already exists:", ENDPOINT)

existing = [i.name for i in w.vector_search_indexes.list_indexes(endpoint_name=ENDPOINT)]
if INDEX in existing:
    print("Index already exists:", INDEX)
else:
    w.vector_search_indexes.create_index(
        name=INDEX,
        endpoint_name=ENDPOINT,
        primary_key="chunk_id",
        index_type=VectorIndexType.DELTA_SYNC,
        delta_sync_index_spec=DeltaSyncVectorIndexSpecRequest(
            source_table=SOURCE,
            pipeline_type=PipelineType.TRIGGERED,
            embedding_source_columns=[
                EmbeddingSourceColumn(name="content", embedding_model_endpoint_name=EMBED)
            ],
        ),
    )
    print("Created index:", INDEX)

idx = w.vector_search_indexes.get_index(INDEX)
_st = idx.status
print("status:", (getattr(_st, "detailed_state", None) or getattr(_st, "message", "unknown")) if _st else "unknown",
      "| ready:", getattr(_st, "ready", "?") if _st else "?")
