# Deploying Helix to Databricks Apps — survival guide

> **Historical.** Kept for background only. The current install is `scripts/setup.sh` + `scripts/deploy.sh`
> (see `fresh-workspace.md`); Helix runs with no Multi-Agent Supervisor or Knowledge Assistant and no PAT.


The deploy path is `databricks sync . <workspace-path>` then `databricks apps deploy helix --source-code-path <workspace-path>`. Sounds simple. Isn't. This is the list of every failure mode we've hit, what triggered it, and the fix. Read this before redeploying.

## The working configuration (don't drift from it)

- **`next.config.ts`**: `output: "standalone"`, `distDir: process.env.BUILD_DIR || ".next"` (leave as `.next` — yes it's gitignored, Apps' build phase regenerates it server-side).
- **`app.yaml` command**: `["node", ".next/standalone/server.js"]`. NOT `npm start` — that path lost us hours.
- **`package.json` build script**: must run `next build --turbopack` AND copy `public/` + `.next/static/` into `.next/standalone/` (Next.js standalone is incomplete without them):
  ```json
  "build": "next build --turbopack && cp -r public .next/standalone/ 2>/dev/null || true && cp -r .next/static .next/standalone/.next/ 2>/dev/null || true"
  ```
- **Lockfile**: ship `package-lock.json` ONLY. `pnpm-lock.yaml` MUST be excluded.
- **`.databricksignore`** must include `pnpm-lock.yaml` (and `node_modules/`, `.next/cache/`, `.env.local`).
- **`.npmrc`** required for Apps' install phase — see [Required `.npmrc`](#required-npmrc) below.

## Failure modes (chronological order they appeared)

### 1. `spawn pnpm ENOENT`
**Trigger:** `pnpm-lock.yaml` present in the workspace source. Apps' Node handler auto-detects the package manager from the lockfile and tries pnpm. pnpm is NOT installed on the build container.

**Fix:** Two steps, both required:
1. Add `pnpm-lock.yaml` to `.databricksignore` (excludes future syncs).
2. Manually delete from the workspace if a prior sync put it there: `databricks workspace delete /Workspace/.../helix/pnpm-lock.yaml --profile e2-demo-west`. `databricks sync --full` does NOT delete server-side files that no longer exist in source.

### 2. `npm error EUNSUPPORTEDPROTOCOL: workspace:*`
**Trigger:** Trying to generate `package-lock.json` via `npm install --package-lock-only` when `pnpm install` has previously run — pnpm leaves `workspace:*` refs in sub-`package.json`s inside `node_modules/` that npm can't parse.

**Fix:** Delete `node_modules/` first, then `npm install --legacy-peer-deps`. This produces a clean `package-lock.json`. After that, restore pnpm's node_modules for local dev: `rm -rf node_modules && pnpm install --offline`. The `package-lock.json` stays for Apps; pnpm uses its own lockfile.

### 3. `npm error ENOTEMPTY: rename '.../node_modules/ajv-formats' -> '...-DPyIbFiW'`
**Trigger:** npm 10.9.2's atomic-rename bug, exacerbated by Apps' build container **reusing state across deploys**. The same temp hash (`.ajv-formats-DPyIbFiW`) appears in every deploy because it's a leftover from a prior failed install. Each retry collides with it.

**Fix:** Stop and start the app to flush the container:
```bash
databricks apps stop helix-data-provider-demo --profile e2-demo-west
sleep 15
databricks apps start helix-data-provider-demo --profile e2-demo-west
# wait for compute_status: ACTIVE
databricks apps deploy helix ...
```

### 4. `npm error ETIMEDOUT request to https://npm-proxy.dev.databricks.com/...`
**Trigger:** Apps' internal npm registry mirror is unreliable. With ~600 packages to fetch, the probability that AT LEAST ONE tarball times out is high on each install. By default npm only retries 2 times with short backoffs.

**Fix:** Aggressive retry config in `.npmrc`. See [Required `.npmrc`](#required-npmrc) below. With 8 retries and up to 2-min backoff, a single flaky tarball doesn't kill the install.

### 5. `[Error: spawn pnpm ENOENT]` during `npm build`
**Trigger:** Even with `package-lock.json` shipped, if `pnpm-lock.yaml` is ALSO in the workspace, Apps' build phase invokes pnpm internally for some step. Sometimes `npm install` succeeds (using package-lock.json) and then the build step independently tries pnpm.

**Fix:** Same as #1 — make sure `pnpm-lock.yaml` is GONE from the workspace, not just locally.

### 6. `App process did not start within 10 minutes`
**Trigger:** Install + build both succeeded, but `node .next/standalone/server.js` crashes immediately because `.next/static/` and `public/` aren't next to it. Next.js's standalone build output requires those sibling directories — its build phase does NOT copy them automatically.

**Fix:** Chained copy in the build script (see [The working configuration](#the-working-configuration)). The `|| true` is essential — if the cp fails for any reason, we don't want to fail the whole build, the server may still partially work.

## Required `.npmrc`

```ini
legacy-peer-deps=true
audit=false
fund=false
update-notifier=false
fetch-retries=8
fetch-retry-mintimeout=20000
fetch-retry-maxtimeout=120000
fetch-timeout=300000
maxsockets=4
loglevel=warn
```

Why each setting:
- `legacy-peer-deps` — our dep tree has peer conflicts; npm strict resolution would fail.
- `audit=false`, `fund=false`, `update-notifier=false` — kill extra network calls. Apps' proxy can't afford them.
- `fetch-retries=8`, `fetch-retry-{min,max}timeout`, `fetch-timeout` — survive Apps' flaky npm proxy.
- `maxsockets=4` — limit concurrent fetches so we don't trigger npm's atomic-rename bug (concurrent extraction is the trigger).

## Standard deploy sequence (from a clean local checkout)

```bash
# 1. Make sure local node_modules matches pnpm-lock (NOT package-lock).
pnpm install

# 2. Sync to workspace. .databricksignore excludes pnpm-lock.yaml.
databricks sync . /Workspace/Users/<you>/helix --full --profile e2-demo-west

# 3. CRITICAL: delete pnpm-lock from workspace if a prior sync put it there.
databricks workspace delete /Workspace/Users/<you>/helix/pnpm-lock.yaml --profile e2-demo-west
databricks workspace delete /Workspace/Users/<you>/helix/pnpm-lock.yaml.backup --profile e2-demo-west

# 4. Trigger the deploy.
databricks apps deploy helix \
  --source-code-path /Workspace/Users/<you>/helix \
  --profile e2-demo-west

# 5. If deploy fails with the ENOTEMPTY ajv-formats error, flush compute:
databricks apps stop helix-data-provider-demo --profile e2-demo-west
sleep 15
databricks apps start helix-data-provider-demo --profile e2-demo-west
# wait for compute ACTIVE, then retry step 4.
```

## One-time per workspace: secret scope for DATABRICKS_TOKEN

**STATUS: investigation pending — `valueFrom` did not inject the env var
reliably in our testing.** The scope exists, the App SP has READ ACL on
the scope, the YAML shape below matches the docs, but `process.env.DATABRICKS_TOKEN`
still arrived empty in the running app. Confirmed via `/api/debug/diag`
across multiple deploys. The pragmatic workaround is an inline `value:`
in a non-committed `app.yaml` working tree (the committed version keeps
`valueFrom` so the secret never lands in git). Until an Apps engineer
confirms the right shape, prefer the inline-token workaround for new
deploys.

The setup below is what the committed `app.yaml` expects, and what we'd
go back to once the resolution issue is sorted:

`app.yaml` resolves the PAT via `valueFrom: databricks-token`, which points
at a workspace secret. The secret must exist AND the App's SP must have
READ on the scope. Both steps are required — if the SP can't read the
scope, the env var resolves to empty and every AI agent silently falls
back to the local pattern engine (you'll see "I'm grounded on Helix's
full catalog…" copy where the Profiler/Movers brief should be).

```bash
# 1. Create the scope (idempotent — fails harmlessly if it already exists).
databricks secrets create-scope helix-secrets --profile e2-demo-west

# 2. Put the PAT in. Use a real Databricks PAT here, not the literal token
#    that lived inline in app.yaml in earlier branches — that one has been
#    rotated.
databricks secrets put-secret helix-secrets databricks-token \
  --string-value '<your-PAT>' --profile e2-demo-west

# 3. Get the App's SP client_id (auto-created per app).
databricks apps get helix-data-provider-demo --profile e2-demo-west --output json \
  | python3 -c 'import sys,json; print(json.load(sys.stdin)["service_principal_client_id"])'

# 4. Grant the SP READ on the scope. Without this step the secret is
#    invisible to the running app, even though it exists in the workspace.
databricks secrets put-acl helix-secrets <sp-client-id> READ --profile e2-demo-west

# 5. Restart the app so it re-resolves env vars from the now-readable secret.
databricks apps stop helix-data-provider-demo --profile e2-demo-west
databricks apps start helix-data-provider-demo --profile e2-demo-west
```

Diagnostic: response header `X-Helix-Source` on a `/api/ai/product-qa`
call. `databricks-agent` = MAS path is working; `pattern-fallback` =
token resolution broke. If it's the fallback, walk steps 1–5 above.

## Market-data refresh — manual snapshot

The seed tables `equity_universe_enriched` and `equity_prices_daily` are
populated as a one-time snapshot, not via a live pipeline. We tried the
live-pipeline approach (Spark Declarative Pipeline calling yfinance from
within a Databricks Apps serverless DLT cluster); yfinance was
unreachable from that compute (egress to Yahoo blocked, no error — just
empty results). Rather than fight platform egress, the seed approach is
manual:

1. Pull a snapshot CSV from a machine that CAN reach Yahoo (a local
   laptop with yfinance installed).
2. Upload it to a UC Volume (e.g. `/Volumes/financial_services/helix_data_provider/`).
3. Run a SQL `MERGE INTO equity_universe_enriched` from the CSV.

The `equity_prices_daily` table already holds plausible 2y OHLCV for the
full 503-ticker universe. The enriched table's per-ticker last_close +
return columns should derive from prices_daily so the two stay in sync
(see the MERGE query in this file's git history under commit `2902fa8`).

`UNDROP TABLE WITH ID '<table-uuid>'` recovers a managed table within 7
days if you accidentally drop one (we used this to restore after a DLT
takeover attempt).

## Faster debugging (do this BEFORE another deploy)

When prod misbehaves, do these three things before another deploy cycle:

### 1. Open `/debug` in a workspace-signed-in browser — prod env at a glance

```
https://helix-data-provider-demo-2556758628403379.aws.databricksapps.com/debug
```

Apps' SSO gate means external curl can't authenticate (any request without a
valid OAuth session gets a 401 before reaching your code). The `/debug` page
sidesteps this — open it in a browser tab where you're signed in to the
workspace, and it fetches `/api/debug/diag` client-side using the SSO
cookie, then pretty-prints:

- `auth.hasPat` — DATABRICKS_TOKEN injected at runtime
- `auth.whichWins` — which token the AI route uses (`pat` / `obo` / `none`)
- `mas.hasAgentEndpoint` — HELIX_AGENT_ENDPOINT is set
- `buildSha` — exact git SHA of the deployed build

No curls, no PAT juggling, no SSO-token dance.

### 2. Run `scripts/smoke.sh` — local pre-flight in 5 seconds

```bash
./scripts/smoke.sh                            # localhost (default)
APP_URL=http://localhost:3000 ./scripts/smoke.sh
```

Defaults to localhost because the deployed app sits behind SSO. Hits `/diag`
+ fires a real `/api/ai/product-qa` request with a deliberately bad OBO
header to verify the PAT-wins behavior. Run this BEFORE deploying so prod
regressions are caught at dev-server speed, not deploy speed.

### 3. Simulate OBO locally — no deploy needed for code changes to `/api/ai/*`

Local dev never has an OBO header by default. Send one explicitly to
reproduce prod's auth conditions:

```bash
curl -X POST http://localhost:3000/api/ai/product-qa/ \
  -H "Content-Type: application/json" \
  -H "X-Forwarded-Access-Token: fake-obo-token" \
  -D - --max-time 30 \
  -d '{"grounding":{"kind":"generic","name":"Markets","context":{"label":"Markets","description":"","products":[],"models":[],"useCases":[]}},"messages":[{"role":"user","content":"hello"}]}'
```

Check the `x-helix-source` response header:
- `databricks-agent` → MAS path is active (good)
- `pattern-fallback` → token resolution broke OR upstream call threw

This entire test runs against your hot-reloading dev server. No deploy cycle.

### 4. Apps logs — when all else fails

The Workspace UI exposes app logs at:
**Apps → helix → Logs tab** (filter for `APP`).

`console.warn` from `/api/ai/product-qa` lands here with the full upstream
error message. There is no `databricks apps logs` CLI command in v0.281.

## Things NOT to try (we already tried, they don't work)

- **Pre-build locally and ship `app-server/`** — `databricks sync` respects `.gitignore`, and build dirs (`.next/`, `app-server/`) are typically gitignored. Adding a `!app-server/` negation pattern in `.databricksignore` is NOT supported. Removing from `.gitignore` puts 99MB of build artifacts in git.
- **Ship a minimal `package.json` with zero deps** — sounds clean, but Apps' build container still runs `npm install` against whatever lockfile is there, which still hits the proxy. And it's a Fragile Hack you'll forget about.
- **`command: ["npm", "start"]` instead of `node .next/standalone/server.js`** — works in theory, but Apps' container doesn't have `next` in PATH after install completes, so `next start` fails. Standalone server is self-contained.
- **Forking `databricklabs/firefly` to push to your own account** — blocked by Enterprise Managed User policy.

## Where to look when it fails

- **Build logs**: workspace UI → Apps → helix → **Logs** tab, filter for `BUILD`. Each deployment has its own deployment ID prefix.
- **Runtime logs**: same Logs tab, filter for `APP`. After a successful build, `npm start` or `node .next/standalone/server.js` output lands here.
- **Deployment status**: `databricks apps get helix-data-provider-demo --profile e2-demo-west` → look at `active_deployment.status` and `app_status`.

## When all else fails

The Apps platform itself is the culprit a lot of the time. If install/build phases hit transient errors that look infrastructure-related (`ETIMEDOUT`, container state weirdness, mystery timeouts), the right move is:
1. File a ticket with the Apps platform team.
2. Wait 30 min and retry (proxy flakes are usually transient).
3. Demo from local (`pnpm dev` at `http://localhost:3000`) while waiting.
