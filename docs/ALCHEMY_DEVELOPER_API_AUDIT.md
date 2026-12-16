# Alchemy developer API audit · 2026-12-16

## Scope and correction model

The goal is actionable integration failures, account isolation and safe recovery across V1, V2, V3 and Lab. This is an API delivery and compatibility change. Generation, provider decisions, visual review and wallet execution remain with the existing products.

* The historical V2 menu receipts in V2_COMPACT_RUN_VIEW.md describe successful final reads of 173,565 and 173,589 bytes. The downstream application showed a generic error. There is no evidence to distinguish client timeout, response limits or parsing. Keep the compact read and show transport, HTTP, JSON, schema and task states separately.
* HTTP errors currently use string, list and object detail. Some carry no message, validation can echo input, and async failures can have HTTP 200. A job marked for review can still have a valid image. The public gateway owns safe diagnostics and request correlation. A failure must not initiate a new job or debit. Keep native response paths for existing clients and exclude binary and streaming bodies from inspection.
* The V2 run lookup authenticates but lacks the ownership check used by job reads. Use the submitted account from the queue or stored run, check consistency with persisted job and output evidence, and fail closed on conflicts. An optional read-only lookup by original UUID should return only the existing account's receipt. Queue admission remains the only write authority.
* Broad route prefixes and admin privileges inherited from a key owner are unsuitable for delegated access. Restrict methods to product operations, preserve browser administration and the separate workbench catalog grant. Do not leak account cookies or user-supplied internal headers across the signed V2 bridge.
* The two website examples parse JSON before checking the HTTP envelope. One takes the newest project job instead of following the accepted operation. Both request an export outside the key contract. Use one implementation, bind the receipt, keep secrets server-side, and expose an actionable read-only recovery path.
* Verification starts with failing synthetic contracts, followed by local HTTP and UI integration, old client and retry regressions. Use test stores, stubbed services and no real image, payment, credential creation or production writes.

## Concurrent verification finding

The unchanged baseline failed both H5 cold-page checks under a slow V3 read. Thread sampling pointed at serial stat/open/read/hash calls for each referenced asset while a CPU-heavy API read held the interpreter. This is a shell loading issue. Keep the two-second requirement, the exact content hashes, and mtime invalidation. Use a small separate pool for independent cold reads only, without taking any generation, planning or history workers. A local in-memory trial passed both original tests.

## Diagnostic compatibility review

The first diagnostic pass overwrote the workbench grant's exact no-store header. Preserve that response contract. Treat user-supplied validation locations and provider reasons as untrusted as well as messages. Keep the error code and safe state needed by legacy recovery clients. Handle nested Lab board/progress errors and V3 operation failures, while leaving a completed image with an unfavorable review available. Check all four settlement states without invoking workers.

## Downloadable examples

Two UI entry points formerly built separate programs and one followed the last project job. They now share one source. The original standalone recovery fixture read JavaScript source directly from HTML, mocked only response.json(), and expected the confirmed project POST to repeat. The fixture must execute the actual composed examples with Fetch Response semantics. Keep the original saved-key and exact-body assertions for lost acknowledgements, require zero repeated writes after confirmation, and check that no secret is copied into example code or persisted. Timeouts should be reported by category without printing arbitrary transport exceptions.

## Public code fidelity

A final check against real schema definitions found that template_requires_creative_run is a Pydantic list entry and the older workbench reads a specific V2 attention code. A generic conversion would obscure the corrective endpoint and the difference between not submitted and execution unknown. Map those service-defined values explicitly, preserve native fields and never infer a safe automatic retry from a transport error. Retain the original V3 planning failure category when available.

## Delegated references

Authenticated key traffic should accept references only when their source product can confirm the owner and upload state. The old browser compatibility path admits legacy unowned uploads, and V2 resolves creative references after admission. For delegated reads and new writes, verify account ownership, readiness and array index before capacity, queue, or provider work. Keep the established browser/public gallery behavior separate. For a keyed replay, the original receipt must win before checking mutable upload state. Never trust an external URL in place of the stored asset. Use stubbed entry points and temporary queues to verify no new provider work or admission on invalid input.

A valid Lab fixture reached the existing permission check with no consent method. Tracing the service showed that an extra upload validator was redundant. Keep the existing reference policy authoritative, move its admission check just after original receipt recovery, and require an attributed upload for delegated requests there. Check ownership before readiness and use a typed upload with real consent in the fixture. The planner keeps its own check at time of use.

## Response handoff

The original generic failure followed a successful HTTP read. An error-only log cannot correlate that case. At the key gateway log the response status, byte count and time sent for task operations at INFO with the generated request ID. Preserve the body byte for byte. Do not record the request path, query, credential, prompt or raw payload. The client reports its received bytes independently. A completed server send does not prove the proxy or client received the body.

## Offline acceptance and release boundary

- V2 isolated suite, 307 passed. Includes queued and direct requests, owner agreement across jobs and outputs, ACK recovery, compact status, invalid uploads, and a single retained receipt even after the source was removed.
- Combined application suite, 486 passed and 30 subtests passed. Includes service and account boundaries, the real portal UI against local HTTP fixtures on phone and desktop sizes, workbench compatibility, product adapters, isolated admission, recovery, billing and smoke cases.
- Subsequent gateway, frontend and shell suite after adding response-size logging, 193 passed and 30 subtests passed. This overlaps the combined suite and adds the 174 KB correlation fixture. Counts should not be added together.
- Node suites, 98 passed. Tests run the composed public examples, inject response interruptions and validate read-only recovery, persisted keys and bodies, operation binding and ordinary UI behavior. The static troubleshooting guide and recovery schema are exercised by the HTTP suite.
- No production cutover, provider generation or real debit. A live third-party client still needs to preserve diagnostic details in its catch handler. Historic response loss cannot be attributed more precisely without that client's gateway or transport evidence.

Release the V2 service and gateway together before advertising the new receipt lookup. Key clients using internal management paths or unowned legacy uploads should move to the authorized operations and upload using their own account. Keep older clients on the original detail and task paths. Check successful handoff telemetry with the app.developer_api logger enabled at INFO. Large successful task responses over 1 MiB bypass the additive JSON diagnostic projection, so integrations must keep their native task-state checks. The client can always diagnose its own HTTP response without raw body logging.

## Follow-up audit of cc374221 · offline phase 2

The first phase covered issues 01, 02 and 13. This phase covers 03, 04 and 09. The shared contract is one user action per key within its owner and product scope. Only an explicit new action can authorize a new submission. Recovery must work when the original upload expires or the client loses its response.

- **03** V1 checks immutable session fields inside the session write transaction. V3 verifies the original creation digest under the project lock. Session and project receipts, scoped V1 image jobs and V3 planning operations have GET lookups. Match the original command before validating uploads for a new task. Historical projects without a digest allow receipt lookup and reject replay with 409.
- **03** The kit restores missing receipts in an existing order directory by GET. The MCP accepts the original workbench selection ID in place of the run ID. V3 recovery uses `read_only=true` on job status to bypass timeout processing and the automatic handoff of planned work. Ordinary V3 polls keep both behaviors. If the original background worker is down, recovery can report a pending task without moving it forward.
- **04** V2 admission and execution own database initialization. Run reads use the persisted snapshot, normalize stale terminal progress on projection and share compact response selection with replay. Busy storage returns 503 with a retry delay.
- **09** V2 desktop and mobile keep the accepted ID in the original tab, scoped to the account. Access errors stop polling. A new receipt can tolerate two initial misses. Five consecutive temporary failures or a 20-minute polling window pause the client. Checking again reads the same run. If session storage is disabled, the in-memory guard lasts only for the loaded page.

The V2 suite passed 479 tests with two Linux-only checks skipped on Windows. The integrated application suite passed 407 tests and 30 subtests. All 410 Node tests and 20 browser recovery cases passed. Tests used isolated data and simulated transports and charges. These results cover local behavior only.

Deploy the backend routes before distributing the updated kits. Older clients can still poll their recorded IDs. Without an original key or ID, verify history manually. The next phase covers Lab partial delivery, pending settlement across clients and V3 output matching in issues 05 through 07. Production rollout and live billing acceptance remain separate.


## Follow-up audit of cc374221 · offline phase 3

The objective for issues 05–07 is to recover what an accepted order has already delivered without triggering generation or authorizing another payment. This phase covers the public projections, clients and the existing settlement handlers. It leaves rendering, creative planning, review criteria and prices unchanged.

- **05** Lab session status controls completion. A failed sibling can coexist with work in progress. Keep per-variant errors separate from session failure. The developer kit persists a recovered receipt, saves successful variants and reports partial failure without filling missing slots. The workbench retains review flags and item errors.
- **06** A saved image awaiting a funding decision suspends polling. Preserve the original status and use the native payment state even when the gateway passes through a large body. Only a confirmed action may invoke the original settlement. The Lab action binds the active child and publishes only its result. Ordinary unattended recovery owns pending siblings. V2 exposes a settlement-only guard on the existing direct and queued resume route. The unqualified legacy reconciliation route remains available. A CLI reopen uses only reads. A missing or inconsistent identity gives no payment action.
- **07** Resolve the original project, operation and job before consulting the authenticated job export. Project-wide recency and sibling jobs have no authority over this list. The optional review projection is scoped to the same job and kept separate from formal delivery. A client must stop on an empty or conflicting manifest before downloading any file. For legacy responses the kit can verify a missing operation ID using the original submission key and resolve a missing output ID from the canonical job-scoped export path.

### Offline evidence and release boundary

- V2 native regression passed 479 tests. Two local process identity tests require Linux and were skipped on Windows.
- Transport and unattended recovery passed 148 tests. The final focused wallet run passed all six cases including the two additional multi-variant cases. Suites overlap.
- Application, HTTP, workbench, public kit and access regressions passed 448 tests and 30 subtests. All 411 Node tests and 28 Chromium recovery scenarios passed. Browser tests exercised desktop and mobile viewports with intercepted traffic. The original zip files were rebuilt from source, checked for integrity and tested independently.
- The tests use isolated storage, simulated providers, synthetic output records and simulated billing. They establish no additional render or duplicate charge in the covered cases. They do not verify production billing, device networks or a deployed release.

Release the backend support before distributing these clients. An older deployment may lack the job-scoped review list or ignore the additional settlement guards. Existing IDs, legacy routes and the read-only CLI mode remain supported. Deployment and real generation are outside this phase. Next address 08 (new application permissions and spend controls), then 10 (file integrity), 11 (usage accounting contention) and 12 (public contract and diagnostics). Issue 09 was covered in phase 2.

## Follow-up audit of cc374221 · offline phase 4

Issue 08 is closed by product decision. Keep the existing key creation, permissions, revocation and management UI. No additional key controls are required.

### 10 · Original download integrity

A 200 response containing only the eight PNG signature bytes can satisfy the existing client checks, even with an accurate transport length. The clients also write directly to the destination, exposing incomplete files on disk errors. This is a delivery and local persistence defect. Generation, settlement, key permissions and the creative pipeline remain unchanged.

- The authenticated original route owns the encoded file. Decode the original in a bounded worker before returning its byte count and SHA-256 over exactly the bytes served. A MIME label, magic prefix or transport length alone cannot establish readability. Keep redirects out of this path. Preserve ordinary browser previews and legacy non-image delivery.
- The clients must validate the response and the file written to a private sibling temporary path. Publish a complete file atomically without replacing an existing path. An identical regular file can be reused. Corruption, missing proof, a full disk or a different existing file must leave the original order recoverable. Recovery reads the existing original only.
- Exercise all four products with isolated HTTP transports and files, including partial, corrupt and mismatched bodies and failed local writes. No deployment, provider calls or real payments are part of this phase.

### Offline results and release boundary

- The authenticated original routes verify PNG, JPEG and WebP files, return the bytes they checked, and supply `X-Alchemy-Original-Bytes` and `X-Alchemy-Original-SHA256`. The new clients require both headers. The workbench can request the same response using its existing account session. Ordinary browser previews keep their prior behavior.
- The integrated Python and browser run passed 476 tests plus 36 subtests. The Node suite passed 418 tests. Covered truncated files, a corrupt PNG with a valid chunk checksum, range responses, lost or inconsistent metadata, disk failures, a silent short write, partial delivery, conflicting destinations and read-only recovery. The client mocks observed only GET requests during retries of an existing download.
- In an additional isolated compatibility check, both ZIPs from `cc374221`, `fac9601d` and the rebuilt packages read the four original routes with synthetic accounts and byte-identical files. All three checks passed. The packages passed ZIP integrity checks and the two languages of the bundled guides matched their sources.
- Update the server first and preserve both response headers through any proxy. Use a local filesystem supporting hard links for atomic, no-replace publication. Existing task IDs and earlier clients remain usable on the updated server. No live billing, real generation or production rollout was performed. Production overhead from decoding originals has not been measured.

Next address issue 11, which concerns blocking usage updates during authorization. Keep the key management feature set unchanged. Issue 12 on public API documentation and diagnostics remains open.

## Follow-up audit of cc374221 · offline phase 5

### 11 · API key access under concurrent polling

The objective is responsive API access with trustworthy usage counts. This phase covers SQLite calls from the HTTP access layer. The key management feature set, credential formats, database schema, billing, and product behavior stay unchanged.

- The asynchronous middleware currently opens SQLite connections and waits for writes on the event loop. All traffic on that loop can stall behind one key even during an unrelated session read. The catalog grant and account management handlers do the same work inline. Waiting for a writer after sampling the clock can also admit a key or grant that expired during the wait.
- The initial lookup establishes scope for the route and account check. After that check the database decides whether the request can proceed. Use current time after acquiring the write lock, include a temporary catalog grant when one was used, and commit the authenticated request counter in that same transaction. Preserve immediate counts, including authenticated requests with a later product error. Never count a rejected credential or proceed on a database failure.
- Move complete store operations, including opening and closing their own connections, off the event loop. Bound concurrency separately from product workers. Keep a path for revocation and management while polling is busy. Avoid detached writes, stale credential caches and background flushes. There is no need to change the UI or introduce a second usage ledger.
- Use a temporary database and synthetic accounts. Hold a real SQLite writer lock, observe a timer and unrelated requests on the same loop, expire credentials during the wait, revoke amid concurrent polling, and reconcile per-key and aggregate counts. No production calls or live generation.

### Sustained lock finding

An extended writer lock left the event loop responsive but exposed a second wait in the first implementation. Three concurrent polls reached the existing safe 503 response sequentially after 5.54, 11.10 and 16.66 seconds. Each request was waiting for the previous SQLite timeout before starting its own. This is an admission problem in the API adapter. Bound time waiting for worker capacity to the existing SQLite wait window. A timed-out waiter must never start later or increment a counter. Let an operation that has already acquired capacity finish its own transaction under SQLite's existing timeout. Do not cancel a running credential change, issue a retry or grant access on timeout.

### Offline results and release boundary

- The combined access, API, MCP, client, browser and SQLite regression run passed 537 tests and 36 subtests. Ten targeted tests cover the new access boundary, including rejection of expired keys, catalog grants and tickets, failed writes, revocation and recovery of worker capacity.
- Five isolated runs per version compared the key modules from `5841a112` with the final patch. Each run held a real SQLite writer lock for 240 ms with 13 poll requests across three keys. The median elapsed time to a scheduled 15 ms timer fell from 265.1 ms to 19.5 ms. The unrelated account read completed after a median of 20.9 ms, down from 312.5 ms. It finished before release in all five patched runs.
- Under a sustained lock, three simultaneous polls returned `key_service_unavailable` after 5.01, 5.05 and 5.55 seconds. No poll reached the product handler or counted as a use after timing out. The admission limit bounds the wait for capacity. An admitted operation still has its own SQLite timeout.
- Twenty concurrent clients issued 200 read-only requests using five synthetic keys across two accounts. Four keys had 40 successes each. The fifth had four successes before revocation and 36 refusals. All 164 authenticated uses matched the durable counters. The statistics remain separate from generation and charging.
- These timings describe the isolated test host. No live credentials, deployment, image generation or real billing were used. The change needs only a normal server release. No migration, new service, client upgrade or UI change is required.

Next address issue 12 on the public API contract, allowed operations and recovery guidance.

## Follow-up audit of cc374221 · offline phase 6

### 12 · Public contract, diagnostics and original task recovery

The objective is one reliable integration path for V1, V2, V3 and Lab. The previously linked V2 service document includes private operations and omits important public calls. The gateway's regex list also admitted a nonexistent V3 templates route and an unsupported Lab thumbnail variant. The capability response used fixed tool names for all products, regardless of the key. The recovery examples were scattered, and a default V3 job or full project read can revive an authorized operation.

- Use an explicit, method-specific public route inventory as the access policy. Generate the downloadable OpenAPI description from that policy and the two separately loaded applications. Verify it against both route sets, project only reachable schemas, and derive the MCP index from the distributed tools. Never infer grants from internal OpenAPI documents. Keep existing public aliases. Preserve the narrow workbench catalog grant.
- Use service-owned error messages, field rules and next steps for both languages. Keep legacy response shapes, stable codes and request IDs. Never echo raw requests, provider prose or credentials into a support report.
- Let the signed-in user choose their product and the original ID or submission key. Follow only explicit receipt bindings via fixed same-origin reads. Check every ID before continuing. Never load the latest job as a substitute, poll automatically, submit, resume payment or trigger generation. For V1 and V3 use a passive job snapshot. Distinguish independent background work, reads that may reconcile authorized work, and new billable submissions.
- Exercise isolated accounts, stale and mismatched IDs, partial and paused tasks, missing permissions, malicious error fields and localized layouts. Use synthetic data only. Keep production and live image generation outside this phase.

### Public contract and diagnostics

- A positive list of 107 method and path pairs now drives both delegated access and the downloadable OpenAPI document. Hidden upload aliases remain available. The workbench ticket catalog has its own narrower policy. No administrative rights were added.
- Run `python scripts/build_alchemy_public_api.py --check` in the web environment with both app environments installed. To republish after an intentional change, build the MCP archive first if its tools changed, rebuild the schema without `--check`, then run `python scripts/build_alchemy_developer_kit.py`. The public file and the ZIP contain the same contract. Gateway access never depends on paths read from that file.
- The diagnostic projection localizes safe error details and keeps legacy fields. The V1 recovery command requests a passive snapshot, as V3 already did. A regular status read remains compatible.
- Offline checks passed for 290 access, receipt, kit and MCP tests plus 35 JavaScript example tests. Next verify the signed-in lookup and local diagnostic panel, including the integrated browser and delivery suites. No deployment or live generation in this phase.

### Passive lookup and large responses

A generated V3 job with a pending debit and a required confirmation appeared complete in the first browser simulation when the optional diagnostic was absent. The gateway streams successful responses larger than 1 MiB without rewriting them. The native job and billing state own the decision, and the delivery status alone cannot indicate settlement. Use the same paused-settlement interpretation as the examples and never act on its write target. Display an unpaused pending debit as finalizing. On an ambiguous target, stop at identity verification. No payment or generation action belongs in the panel.

### Lost connection diagnostics

An isolated browser read received headers and a request ID, then failed while reading the body. The lookup classified that as a connection failure, losing the distinction already made by the kit. Only the response reader can distinguish these cases. Keep the confirmed HTTP status and request ID, classify an interrupted body separately from a timeout or a connection failure, and never retry automatically. Reject stale responses on input or account changes.

### Issue 12 · integrated offline acceptance

The public API, kit and signed-in recovery panel pass offline acceptance. The scope covers API, MCP and developer integrations across all four products. The existing simple key-management design remains unchanged.

- The public contract contains 102 paths and 107 distinct operations. V1 has 27 operations, V2 has 38, V3 has 22, Lab has 18 and shared access has 2. The downloadable copy and ZIP entry match byte for byte. The 118 diagnostic codes have English and Simplified Chinese descriptions. The internal V2 service document now points external readers to the public contract.
- Both receipt and direct-ID queries use the current signed-in session and fixed same-origin GET requests. V1 and V3 job snapshots explicitly request passive reads. A missing receipt, conflicting ID, expired session, delayed response or timeout never triggers another submission or payment. Browser-local error analysis uses the public catalog, with a restricted report that excludes prompts, raw messages, resource IDs, keys and download URLs.
- The browser followed persisted V1 and V3 receipts after reopening isolated stores. The original account saw its original task or operation, the other account received 404, and the scheduler stub recorded no additional call. Synthetic V2 run and job receipts, Lab partial results, native settlement states, missing diagnostic fields and account changes were tested separately.
- Passed 518 main application tests plus 36 subtests, 39 platform and access browser tests, 40 browser submission and recovery tests, 181 V2 service tests and 418 JavaScript tests. The targeted 83-test recheck is included in the application count. The builder's offline check passed. FastAPI's existing internal catch-all proxy warning does not affect the generated operation IDs.
- No deployment, live image generation or live debit. Production acceptance remains outside this phase. Release the server, static files, public specification and ZIP together. No database migration, reissued key or MCP upgrade is required.
