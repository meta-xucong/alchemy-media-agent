# V2 task queries for external integrations

## Decision and scope

Two successful single-image menu jobs returned 173,565 and 173,589 bytes on
the last poll. The application reported an invalid response before attempting
a download. The exact client failure is unknown. The full creative plan,
provider traces and storage metadata explain the size. Shrinking the response
cannot guarantee that a client with an overall timeout will finish polling.

The queue snapshot and the existing repository fallback remain authoritative.
Only project the response at the V2 GET handler after authentication and
snapshot selection. Keep the original record, output order, status, review,
retry decisions, authorizations, billing keys and error HTTP responses intact.
Creating, polling and downloading remain separate operations.

## Calling the API

Use the original account's bearer token on each request. Save the returned
`run_id` as soon as the asynchronous POST succeeds.

```http
GET /api/v2/creative/runs/RUN_ID?view=compact
Authorization: Bearer YOUR_API_KEY
```

- A single explicit `view=compact` or `view=full` overrides the key for this
  read. Unknown, empty and repeated values return HTTP 422.
- Without an override the gateway uses the authenticated key's V2 preference.
  Existing keys stay full. New V2 keys default to compact. Browser sessions
  default to full. MCP 1.1 workbench polling requests compact with a read-only
  full fallback for older compatible servers. A standalone full read is still available.
- If the async acknowledgement is lost, GET
  `/api/v2/creative/submissions/{original_uuid_v4}` with the original account.
  A 200 returns the existing run_id only. A 404 is not proof the POST never arrived.
  For key integrations see `/api-access#developer-guide` for request diagnostics.
- The owner can change the default without rotating the key. Choose full if
  the application needs creative prompts, case profiles or detailed traces.
- A compact response retains `run_id`, `status`, `mode`, timestamps, `trace_id`,
  `progress_summary`, `next_actions`, the safety verdict, selected case IDs and
  titles, and ordered `generation_jobs` with their status, errors and outputs.
  The status of a planning stage is separate from the overall run status.
- Read `generation_jobs[].outputs[].url` relative to the Alchemy service
  origin. Check `review.decision` for the review verdict. An empty output list
  can be normal during planning. On transport errors, query the same run again.
  A read never reopens generation or retries a debit.
- The target for a typical one-image result is under 5 KiB. Multi-image
  responses can be larger. No output or error is dropped to fit a byte limit.

## Compatibility checks

Compare the two representations of the same saved record, including historical
runs, partial outputs, billing holds and review in progress. Verify that
switching the default affects only that key's V2 run queries. Test old
databases, owner sessions, UI and MCP separately. Switching back to full
requires no data conversion or task replay.
