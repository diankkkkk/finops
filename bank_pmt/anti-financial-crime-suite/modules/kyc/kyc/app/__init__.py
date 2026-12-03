"""The KYC conversational intake app — FastAPI + slim dev UI over the CDD agent.

``main.app`` is the ASGI entrypoint (a Databricks App runs it via uvicorn). It streams the
conversational graph as SSE and persists the live verdict to the governed cdd_records table.
"""
