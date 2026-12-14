# RB40 · Recovery after a local worker exits

## Correction model and acceptance

The first image in each of the five RB39 probes was durable. V2 took 959 s
(queue) and 982 s (direct) to send the missing image. A dead worker's
900 s queue claim and independent 960 s generation slot looked indistinguishable
from a healthy worker between heartbeats. The existing fencing tokens,
checkpoint binding, attempt limit, queue priority and upstream ledger must
remain authoritative. Shortening the timeouts would also affect live work.

On the production Linux host, bind each new opaque claim and slot token to
the local boot, PID namespace and PID. Inside the existing SQLite write
transaction, allow early takeover only on positive evidence the process no
longer exists. Preserve the old expiry path for legacy tokens, unrecognized
hosts, live or reused PIDs and inconclusive probes. No database migration.
This is auxiliary scheduling. An expired owner never authorizes replay of
an unknown provider execution. Test actual process death separately from
ambiguous, concurrent, checkpointed and exhausted claims.

V3's first inspection recorded 429, 502, 503. Its sibling recorded 429 and
a successful second route. The batch already has a working reviewer after
the parallel inspections join. Before sealing the package, allow one
additional inspection of the failed original on that proven candidate
only when all original routes explicitly failed transiently. Keep the
original evidence and independent verdicts. No retry on uncertain timeouts,
malformed output, refusal, permissions, missing evidence or a quality
verdict. No re-entry from a sealed package. This belongs to shared V3
review, with no template or rendering change.

The previous harness incorrectly required two billable outputs. The
product freezes reviewed IDs, which can be a subset. Validate the exact
frozen set, amount and key, including a held image. Exercise a transient
wallet failure without a second boot or GET. Only the original settlement
may continue. Never redo the review or rendering from a frozen charge.

The offline wallet test reproduced a separate missed wakeup. When the
worker returned a pending charge, only startup and a status GET could
advance it. Notify the lifespan scheduler from the original generation
worker after releasing its slot. The stored generation attempt, owner,
approved IDs and wallet cooldown remain authoritative. Permit a single
continuation for wallet unavailability. A settlement worker does not own
the original generation attempt and cannot schedule itself again. Do not
schedule payment for insufficient balance or missing deliverables.

Use the original queue configuration from first admission. Run offline
regressions before a guarded release. Then use fresh isolated two-image
batches, one browser submission each, interrupt after the first saved
original, allow startup only, and compare hashes, execution receipts and
charges after another idle boot. Exclude historical jobs.
