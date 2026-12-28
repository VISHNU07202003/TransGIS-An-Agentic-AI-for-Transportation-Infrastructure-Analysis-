# Opt-in authenticated Snowflake snapshot chat

The original GIS map/chat remains the default. A separate optional
`snowflake_snapshot` provider routes explicit historical requests through the
Phase 2 guarded Cortex planner and read-only SQL. It is a public-snapshot
prototype, not the canonical PostGIS layer or live traffic. A map click or
intersection ID is **never** treated as a snapshot source ID. The frontend
sends only the typed question in this mode.

## Local setup (no real cloud calls by default)

1. From `backend/`, install the original requirements. For the optional live
   snapshot provider only, also install:
   `python -m pip install -r requirements-snowflake.txt`.
2. Configure a Snowflake **connector profile** on the server using Snowflake's
   supported connections.toml and authentication method. Use a least-privilege
   role with access to the dedicated Phase 2 public snapshot views, the existing
   Cortex Search service, model invocation and the dedicated demo warehouse.
   Do not use an account admin, grant broad write privileges or commit profiles,
   key files, credentials, or raw bearer tokens.
3. Generate a random local API token and SHA-256 digest locally (keep the raw
   token private). For instance, Python's `secrets.token_urlsafe(32)` and
   `hashlib.sha256(token.encode()).hexdigest()`. Put only the digest into the
   existing access-token config with role `analyst`. Set the following in the
   private server environment (not Vite or the browser):

   ```dotenv
   AUTH_MODE=required
   AUTH_TOKENS_JSON=[{"subject":"local-analyst","sha256":"REPLACE_WITH_64_HEX_DIGEST","role":"analyst"}]
   SNOWFLAKE_SNAPSHOT_ENABLED=true
   SNOWFLAKE_SNAPSHOT_PROFILE=YOUR_PROFILE_NAME
   SNOWFLAKE_SNAPSHOT_PER_MINUTE=2
   SNOWFLAKE_SNAPSHOT_PER_DAY=20
   SNOWFLAKE_SNAPSHOT_STATEMENT_TIMEOUT=30
   ```

   The snapshot provider refuses all calls unless the flag, profile, required
   auth mode and an analyst/admin token are configured. These controls protect
   this **new route**, not a claim that the original prototype's other routes
   are production-authenticated. Bind locally (or use properly secured HTTPS).
4. Use the existing repo-root Phase 2 procedure to verify the dedicated
   snapshot and Cortex service. The app never creates or resumes the Search
   service and never issues account-level changes. Any live request can incur
   credits; if Search serving is suspended, the request will be unavailable.
   Resume only the authorized service when deliberately validating it, then
   suspend indexing and serving and the dedicated warehouse after work.
5. Start the original app from `backend/`:
   `uvicorn app.main:app --host 127.0.0.1 --port 8000`. From `frontend/`, run
   `npm ci` and `npm run dev`. In Ask TransGIS, select **Snowflake snapshot
   (Cortex)**, paste the local analyst token into the password field, and use
   one of the historical prompts. The token exists only in frontend component
   memory and is cleared on switching to Original GIS; it is not stored in
   localStorage or sent on legacy requests.

Docker Compose now builds the backend from the repository root, so the bundled
warehouse helper and immutable public snapshot data are available. The default
build omits the optional Snowflake connector; set `INSTALL_SNOWFLAKE=true` only
for the live-provider image. Mount your existing private connector profile and
credentials as read-only runtime files (e.g. using a local untracked Compose
override with a mount to a private `SNOWFLAKE_HOME`), never into the build
context. The Compose default persistent `backend_state` volume retains the
SQLite budget counters; custom multi-instance deployments should use a shared
operational database and HTTPS. The backend Dockerfile uses root context
(`docker build -f backend/Dockerfile .`).

## Query and safety contract

- `GET /api/chat/providers` reports availability without exposing the profile,
  account or credentials. Omitted provider and `provider: "legacy"` retain
  the original behavior.
- `POST /api/chat` with `provider: "snowflake_snapshot"`, bearer analyst token
  and a 1–500 character question accepts one explicit source-specific ID and
  metric/year, source/provenance lookup, exact Gainesville street/block, or
  Gainesville-to-FDOT proximity candidates within 100 metres. Examples:
  `What is the AADT for FDOT object 13166 in 2025?`,
  `What was Gainesville's 2014 ADT for the 900 block of N MAIN ST?`,
  `Which FDOT segments are within 100 meters of Gainesville station 1000?`.
- Named lookup requires a single exact street/block in the hash-verified
  bundled metadata; the validated plan must also match the actual Cortex
  Search result, filtered to the pinned snapshot. The typed model plan must
  match the explicit request before any grounded SQL. The original V2 prompt
  and default CLI guard behavior are unchanged.
- All model/Search text is untrusted. The only executed data statements are
  the frozen allowlisted parameterized queries, with unchanged snapshot ID.
  Missing values stay null; proximity is not entity matching. No free-form
  SQL, live traffic, estimation, arbitrary addresses, silent provider fallback,
  or model-generated numerical results.
- HTTP results contain typed evidence, official source hyperlink, source
  feature ID and content SHA-256 (when found). Raw provider responses, query
  IDs, account, credentials, and connector errors are never returned. Source
  values are warehouse records; the local metadata only constrains identity.
- The fixed global per-minute and UTC-day budgets count reservations prior to
  cloud work, including network failures, and fail closed when the budget
  store is unavailable. One concurrent request per server process; not a
  global distributed semaphore. A bounded connector login/network/statement
  timeout is configured, with no application retry. These are request limits,
  **not a guaranteed monetary ceiling** or an exact end-to-end wall-clock
  deadline. The Search service can incur separate serving/index/storage costs.
- This uses Snowflake SEARCH_PREVIEW for the bounded prototype, not a
  production low-latency search serving architecture.

## Offline verification and optional UI smoke

From `backend/`: `python -m pytest -q`. All new provider API tests inject a
fake connection (actual route, planner, SQL allowlist, rate counters, schema
and output guard) and cannot spend cloud credits. The original live tests
remain skipped unless explicitly enabled. From `frontend/`: `npm ci` then
`npm run build`.

To exercise the UI against the real FastAPI HTTP entrypoint with a **fake**
connector and fake legacy response:

- From `backend/`, run `python -m tests.snapshot_smoke_server` (loopback port
  18100; no cloud profile or network calls needed by the backend fixture).
- From `frontend/`, optionally install `jsdom` for the DOM harness without
  changing the lockfile:
  `npm install --no-save --package-lock=false jsdom@26`.
  Run `node tests/snapshot-ui-smoke.mjs`. The harness loads actual React
  components, stubs the external map and uses HTTP to the above test server.
  It checks provider selection, token gating, source/hash rendering, absence
  of map IDs in snapshot requests and absence of bearer tokens in legacy
  requests. This is a DOM integration test, not a real browser or live
  Snowflake test. Stop the fixture server when done.
