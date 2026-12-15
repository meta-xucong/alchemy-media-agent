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
