from pathlib import Path

app_name = "agent-ledger"
app_entrypoint = "agent_ledger.backend.app:app"
app_slug = "agent_ledger"
api_prefix = "/api"
dist_dir = Path(__file__).parent / "__dist__"