import json, subprocess, sys

with open("genie/genie_space.json") as f:
    space = json.load(f)

payload = {
    "warehouse_id": "d9cffc17706c30bc",
    "title": "Meridian Firm Knowledge — Leadership Analytics",
    "description": ("Meridian Advisory turned 20 years of scattered engagement work into a governed "
                    "knowledge lifecycle. This room measures its health: reuse rate, % stale, sanitization "
                    "throughput, search-success and entitlement-block rates. Start with the suggested questions "
                    "in order — headline health, then which practices carry the most stale Tier-2 content "
                    "(Risk & Regulatory leads), then throughput, discovery, coverage gaps, and what to retire."),
    "parent_path": "/Workspace/Users/<your-databricks-username>/firm_knowledge_demo/genie_spaces",
    "serialized_space": json.dumps(space),
}
r = subprocess.run(["databricks", "genie", "create-space", "--json", json.dumps(payload)],
                   capture_output=True, text=True)
print("STDOUT:", r.stdout[-1500:])
print("STDERR:", r.stderr[-1500:])
