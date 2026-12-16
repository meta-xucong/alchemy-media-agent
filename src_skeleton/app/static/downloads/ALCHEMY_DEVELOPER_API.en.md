# Alchemy API integration and troubleshooting

Connect your own website, backend, or automation with an [Alchemy API key](https://alchemy.aiself.vip/api-access). MCP is optional. The [examples online](https://alchemy.aiself.vip/api-access#developer-guide) and [downloadable starter kit](https://github.com/meta-xucong/alchemy-media-agent/raw/refs/heads/main/src_skeleton/app/static/downloads/alchemy-developer-kit.zip) use the same request code.

## Try it safely

1. Extract the ZIP and run `node check.mjs` in that directory with Node.js 18 or later. The offline demo simulates a lost response and finds the original task. No key, network access or dependencies are needed.
2. Set the `ALCHEMY_API_KEY` environment variable on your server. Run `node check.mjs --live` for a read-only check of your product access. It never creates projects or images.
3. Import functions from `v2.mjs` or `v1-lab.mjs` into your backend. Running these two modules directly makes no requests. See the offline demo for an example of handling a lost response.
4. Only run `node v3.mjs --generate` if you intend to generate a **billable** image. Keep the task file and both receipt files to resume. The separate V3 script copied from the website's key dialog runs immediately without this command-line guard.

## Connect and check access

Use HTTPS and a single `Authorization: Bearer YOUR_API_KEY` header. Never include keys in browser bundles, app binaries, logs, screenshots, URLs or shared files. Only send authenticated downloads to the trusted Alchemy origin. No browser cookie is required.

```http
GET /api/access/capabilities
Authorization: Bearer YOUR_API_KEY
```

Use `surfaces` to determine access. Save the account's `user_id` to check ownership during recovery. Keys grant product access, not administrative permissions. The request counter includes reads and does not measure images or charges.

## Submit once and track progress

Before each new operation, persist the business ID, origin, account, product, a single UUID v4 generated with `crypto.randomUUID()` and the exact JSON string. Store each returned ID immediately. Avoid generating a fresh key on every click.

| Product | Submission | Read progress |
| --- | --- | --- |
| V1 | POST `/v1/sessions` with the `Idempotency-Key` header. POST `/v1/image/jobs` with the session ID and a separate `idempotency_key` in JSON. | GET `/v1/image/jobs/{id}` using the image job ID. |
| V2 | POST `/api/v2/creative/runs/async` with `Idempotency-Key`. Set `template_case_id` to select a template. | GET `/api/v2/creative/runs/{run_id}?view=compact`. Download `generation_jobs[].outputs[].url` with your key. Use `?view=full` for prompts and execution details. |
| V3 | POST `/api/v3/creative-agent/projects` and then `/api/v3/creative-agent/projects/{project_id}/jobs`, each with its own `Idempotency-Key`. | Follow this operation's `metadata.current_operation.operation_id` at GET `/api/v3/creative-agent/projects/{project_id}/planning-operations/{operation_id}`. Once you have a job ID, GET `/api/v3/creative-agent/jobs/{job_id}`, then append `/export` for the delivery. |
| Lab | POST `/api/lab/rare-style-explorer/sessions` with `Idempotency-Key`. | GET `/api/lab/rare-style-explorer/sessions/{session.id}`. |

Upload and confirm assets under the same product and account. Check for the `ready` state. A path like `body.assets[1].asset_id` refers to the second asset. A planning task can have no outputs yet.

## Recover after a timeout

1. Query the original ID if available. With only a saved key, use GET `/api/v2/creative/submissions/{uuid}` for a V2 run ID or GET `/api/lab/rare-style-explorer/submissions/{uuid}` for a Lab session ID. Both are read-only.
2. An early 404 can occur before a receipt exists. Check the account, origin and key. Wait before querying again, respect `Retry-After` and bound the polling time. Never infer the result from the newest job.
3. Only replay a documented idempotent operation with the same account, key and exact request body. For other routes check history first. Changes to the prompt, references or count require an explicitly confirmed new task. Never automatically restart generation or settlement.

## Show useful errors

Display `error.message` as plain text. Use `error.diagnostic` for product, stage, HTTP status, code, field paths and reasons, next action, hint and request ID. Localize using the code. HTTP 200 can still mean a failed or partial job. Keep available outputs in `error.result` private. A review flag alone does not mean generation failed.

- **401 or 403** — check the key, authorization header, product and resource owner.
- **400, 413 or 422** — inspect `fields`, types, limits, asset readiness and the UUID format.
- **404 or 409** — check the original resource or receipt and compare the saved key and body.
- **429 or 503** — respect the wait interval and look up the original task.
- **502, 504, timeout, interrupted or invalid responses** — distinguish a failed read from an uncertain submission. Recover first. Check the content type, received bytes, proxy limits and timeouts.
- **check_settlement or check_account** — check the existing bill, delivery and balance. Never regenerate automatically.

Report the product, time zone, route pattern, error code, original task ID and `X-Request-ID` if present. A client timeout may have no request ID. A request ID is for support and cannot replace an idempotency key. Never share credentials, raw responses, source assets or complete task files.
