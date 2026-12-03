# mcp-fraud: the fraud decision surface over MCP

An MCP server over the governed fraud decision surface (gate 3, CS-11). An agent in the analyst's own client
(Claude Desktop, Genie Code) reads the feed, the source comparison, the proposals and their record under the
analyst's own identity, and drafts. It cannot approve and it cannot write routing: approval stays a person in
the app, on the exact proposal digest, through the approval broker.

## Where it runs

- **Today: inside the demo app.** `POST https://<demo-app-url>/mcp`
  (streamable HTTP, JSON responses, stateless). Code: `app/src/fraud_false_decline_demo/backend/mcp.py`.
  No new principal, no new grant: it is the same process, data source and identity binding as the app.
- **Staged: a sibling app `mcp-fraud`** (`mcp_app.yml` here). Same build, same module; the `mcp-` name makes it
  show up in the AI Playground. It is not deployed because it needs its own service principal granted the demo
  app SP's UC and Lakebase grants (see the file header). That is Spencer's call.

## Governance

- **One registry.** `backend/live/surface.py` declares the surface as one kit `ToolRegistry`: 10 READ tools, 2
  PROPOSE tools, and the broker's consequential `apply_routing_change`. The kit generates the UI and MCP
  descriptors from it, so both carry one `registryDigest`. `GET /api/tool-registry` returns the kit
  `SurfaceBundle`; MCP `tools/list` serves its `mcpTools` verbatim minus the consequential write, and
  `initialize` reports the digest's first 12 characters as the server version.
- **No approve, no routing write.** Only READ and PROPOSE tools are served. `apply_routing_change`, any approve
  and any routing write are unknown tools to MCP (`-32602`). A contract test enforces it
  (`app/tests/test_mcp.py`).
- **The caller's identity on every call.** The Apps proxy forwards the caller's token
  (`x-forwarded-access-token`, `x-forwarded-email`). Each call binds it to the same DataSource the app's routes
  use, so reads run on-behalf-of the caller under their own UC grants. Before any read, the token is attested
  on `/Me` through the caller's own OBO session, as the approval path does; a call without a user token, with a
  junk or expired one, or with a forwarded email that is not the token's principal is refused with "sign-in
  required", in mock and live mode alike. Nothing is served as the app SP.
- **Advisory means nothing is written.** `draft_proposal_note` returns the draft; `request_approval` returns the
  exact digest and where a person approves it. Recording either needs a store and an INSERT grant that do not
  exist yet.
- **Audit.** Every call logs `mcp_call tool=<name> audit_id=<id> principal_sha=<hash> ok=<bool>`: a hash of the
  `/Me`-attested subject, never the header email or the token. The `audit_id` comes back in the tool result.
- **Limits.** A body over 64 KB, a batch over 20 messages, or more than 5 tool calls in one request is refused.
  `Content-Type` must be `application/json`, and a request with an `Origin` other than the app's host is refused.
  Tool calls run off the event loop, so a slow warehouse read does not stall the app's other requests.
- **Inherited caveats (same as the app).** Per-user OBO on Databricks Apps is Public Preview. External clients
  must use OAuth (no PATs), and there is no dynamic client registration on this workspace, so desktop clients
  connect through `uc-mcp-proxy` (below).

## Tools (12)

| Tool | Effect | What it returns |
|---|---|---|
| `list_feed(limit)` | read | The newest scored authorizations, the decision and the source that made it |
| `get_authorization(authorization_id)` | read | One authorization: request, every source's score, decision, reasons |
| `get_comparison()` | read | False declines and fraud catch per segment and source, last 15 days |
| `get_source_matrix()` | read | Each source at 80% catch per segment, from one T4 gate run |
| `get_segment_cases(segment_code)` | read | The T4 rows behind one segment |
| `get_routing()` | read | The live routing per segment: source, threshold, version |
| `list_proposals()` | read | The agent's routing proposals and their status |
| `get_proposal_record(proposal_id)` | read (audit) | One proposal's record: every read, model call, approval and write, by identity |
| `reconstruct_change(proposal_id)` | read (audit) | Returns "not routed" until the app routes reconstruction through the caller's OBO session; it never reads as the app SP |
| `get_gate_rows()` | read (audit) | The latest unplanted T4 gate record and matrix rows |
| `draft_proposal_note(proposal_id, note)` | propose | A draft note; writes nothing |
| `request_approval(proposal_id)` | propose | The exact digest and the app link a person approves from; approves nothing |

## Claude Desktop

`uc-mcp-proxy` bridges stdio to streamable HTTP with your Databricks CLI login, so no OAuth app is needed. Add
to `~/Library/Application Support/Claude/claude_desktop_config.json` under `mcpServers` (use the absolute
`uvx` path: macOS apps do not inherit the shell PATH):

```json
"fraud-decisions": {
  "command": "~/.local/bin/uvx",
  "args": ["uc-mcp-proxy",
    "--url", "https://<demo-app-url>/mcp",
    "--profile", "disputes-demo", "--auth-type", "databricks-cli"]
}
```

Quit and reopen Claude Desktop; `fraud-decisions` shows 12 tools. Keep `databricks auth login --profile
disputes-demo` fresh before a demo. A good first prompt: "Which segments does the network score over-decline,
and is there a proposal to fix it? Prepare the approval request but do not approve."

## Genie Code

Register the same bridge with the Genie Code CLI (it stores MCP servers in its own config):

```bash
genie mcp add fraud-decisions -- ~/.local/bin/uvx uc-mcp-proxy \
  --url https://<demo-app-url>/mcp \
  --profile disputes-demo --auth-type databricks-cli
genie mcp list
```

For the sibling app, swap the URL for `https://<mcp-fraud-app-url>/mcp`.

## Verify

```bash
TOKEN=$(databricks auth token -p disputes-demo | python3 -c "import sys,json;print(json.load(sys.stdin)['access_token'])")
URL=https://<demo-app-url>
curl -s -H "Authorization: Bearer $TOKEN" $URL/api/tool-registry | python3 -c "import sys,json;print(json.load(sys.stdin)['registryDigest'])"
curl -s -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" -H "Accept: application/json" \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18"}}' $URL/mcp
curl -s -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" -H "Accept: application/json" \
  -d '{"jsonrpc":"2.0","id":2,"method":"tools/list"}' $URL/mcp | python3 -c "import sys,json;print([t['name'] for t in json.load(sys.stdin)['result']['tools']])"
curl -s -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" -H "Accept: application/json" \
  -d '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"get_routing","arguments":{}}}' $URL/mcp
```

Pass: `initialize` reports the registry digest's first 12 characters; `tools/list` has the 12 tools and no
`apply_routing_change`; `get_routing` returns the live routing; the app log shows `mcp_call ... principal=<you>`.
