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

## Acceptance boundaries

Use temporary stores with simulated Bridge and API responses. Cover first admission, late confirmation, invalid evidence, cancellation, concurrency, lost replies, interrupted persistence, multi-image continuation and billing. Keep V2 isolated from the V1 runtime. Read-only production observations and offline tests do not demonstrate a new live generation.
