# RB38 · Confirmed failure and same-unit recovery

## Correction model

The target is one execution per frozen image unit and one normal product settlement. This is a shared transport recovery change, including V3 foundation transport. It does not change creative planning, templates, review, image content or pricing.

The Bridge may start a Codex turn that fails before any image operation. The server and worker already verify this particular failure. Only V3 consumed the resulting evidence. V1 and Lab would fail the job and V2 would end the queue item. Also, the primary API claim is written before the external call. V1, Lab and V3 could leave it pending even on a definitive API rejection. Recovery should distinguish a rejected call, an interrupted response and a result already on disk.

## Authority and boundaries

* RB14 owns the execution journal. A timeout, offline node, HTTP status poll failure, stale observation or free queue slot never establishes non-execution. Keep the original task and attempt when a handoff is allowed.
* Narrow the original post-admission rule only for a Bridge-confirmed `codex_workspace_routing_failed` on the same frozen unit, endpoint, workspace, profile, task and attempt. Require a terminal failure, pending delivery acknowledgement, explicit null receipt and no image, registration or cancellation. A legacy task with no matching frozen digest remains ineligible.
* Only the product's live generation path can request the transfer after checking existing results and cancellation. Preserve V2 queue fencing, V1/Lab terminal status-only recovery and the V3 batch gate. All API execution still requires the same atomic one-use claim. Concurrent workers and delayed Bridge responses cannot restore an older route.
* Use positive provider evidence to close definitive API failures without resending. Keep a lost response, ambiguous timeout or conflicting evidence non-replayable. The API execution key identifies a claim. It does not establish upstream success or failure.
* Native output storage and each product's existing finalization remain the authorities for delivery and billing. Reuse only a matching durable result. Never create a replacement job, publish a partial batch or debit on an error.
* Existing journals and frozen requests are read in place. No automatic replay or rewrite of historical failures. The four old V2 unknown outcomes have no attached Bridge task, receipt or native output. Leave them unchanged pending attributable upstream evidence.

## Provider attempt ownership

A single claim did not always mean a single image POST. The OpenAI adapter shared by V1, Lab and V3 can retry an HTTP 502 up to three total attempts on a direct connection. A 5xx does not prove that the image was never started. V2 already passes the claim ID and limits the adapter to one attempt.

Pass only the opaque execution key in the current async task while the claimed provider call runs. A claimed generation or edit has one POST budget, including optional parameter negotiation, and sends that key as the client request ID for reconciliation. Clear it on every exit. Ordinary calls without an execution claim keep their own retry and compatibility policy. Keep frozen input, public schemas, and prompt content unchanged.

## Recovery from saved outputs

A predictable output ID, a cache filename or an execution key on its own does not prove that a particular output belongs to a live claim. V1 and Lab could skip a unit based on the ID alone and acknowledge a batch after a missing original. V2 could load a different unit's cached response. V3 could reuse a record after the corresponding API claim had failed. A missing execution row must not turn a stored checkpoint into new work.

Use the existing frozen identity and journal to verify the execution, origin and route. For a Bridge image require the same task and receipt. For an API result allow a pending claim only with a matching saved product result, covering an interruption just before completion. Reject terminal failure and cancellation. Validate the product's own ordered outputs and readable originals before moving on. Finalization must inspect existing rows only and validate the whole set before any ACK or completion. Keep incomplete or mismatched evidence for reconciliation. No new pixel archive, new generation, replacement job, or extra debit.

## Acceptance boundaries

Use temporary stores with simulated Bridge and API responses. Cover first admission, late confirmation, invalid evidence, cancellation, concurrency, lost replies, interrupted persistence, multi-image continuation and billing. Keep V2 isolated from the V1 runtime. Read-only production observations and offline tests do not demonstrate a new live generation.

## Offline verification, 2026-12-15

The focused regression passed 891 distinct cases. Windows covered 645 shared, V1, Lab, V3 and cutover checks, 186 isolated V2 checks and 54 desktop and mobile JavaScript checks. Six platform-specific cases skipped on Windows passed under an unprivileged Ubuntu account. A saved V3 API output survived interruption before claim completion with one simulated provider call. A missing earlier output prevented a later debit in the batch test.

Production rollout and live acceptance remain separate. Verify the deployed revision and normal task completion before testing a controlled interruption. No historical unknown outcome is an acceptance input for a new render.
