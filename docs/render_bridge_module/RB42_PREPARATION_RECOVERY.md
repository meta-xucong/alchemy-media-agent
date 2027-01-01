# RB42. Recovery before a node starts

This shared transport rule applies to ordinary V1, V2 direct and queue,
V3 foundation and Lab images. Each product keeps its original request, ordered
references, execution key, cancellation checks, checkpoints and settlement.
It leaves the native opt-in trial, manual tasks and provider pool unchanged.

## Who can act

Only a live product worker can ask for withdrawal. A status read, historical
reconciliation, a failed poll, elapsed local wait budget and a healthy heartbeat
grant no authority to switch routes. Older servers with no preparation report
continue through normal same-task reconciliation.

1. Bridge counts increases in saved input bytes per pinned reference. Progress
   on one reference keeps the whole attempt alive. The current policy signals
   a stall after 120 seconds without progress, with a 150-second preparation
   lease. The execution lease starts at the actual start grant. Neither
   lease expiry nor reassignment establishes that execution was impossible.
2. Alchemy checks a queued, non-canceled, receipt-free frozen unit, its scope,
   task, attempt and canonical payload digest. It journals a stable withdrawal
   key and sends `withdraw-before-start` with `require_stalled=true`. Bridge
   serializes the final progress check and permanent withdrawal with start.
   A newer byte report or a granted start wins if it committed first.
3. If a reply is lost, the owner reads the proof with the same key. A proven
   absence allows the same guarded withdrawal. On an indeterminate response
   the unit remains Bridge-owned. User cancellation supersedes the handoff.
4. The proof must match the task, origin, attempt, digest and withdrawal key.
   Only an unchanged unit with this proof can become `api_ready`. The ordinary
   atomic API claim permits a single executor. Lost API results remain unknown
   until a matching output or a definitive failure is found. Never replay a
   generation to resolve an unknown result.

## Offline contract check

Run `python scripts/verify_render_bridge_primary_contract.py --bridge-checkout <path> --require-codex-adapter --require-preparation`
with a compatible Bridge checkout. It uses temporary stores, local ASGI, a
simulated clock and synthetic bytes. It checks all four products, the progress
race, a lost withdrawal reply, restart, exclusion of a late start and a single
API claim. No renderer, model or payment service is contacted.
