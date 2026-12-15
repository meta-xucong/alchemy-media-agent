# RB41 · Unattended delivery correction model

V1, Lab children, V2 direct and queue, and the V3 foundation share a recovery
contract. Keep product stores independent. Preserve planning, templates,
provider selection, prices and review policy. Use temporary stores, offline
providers and test wallets. Protect terminal and unknown historical executions.

1. The execution journal proves which call owns a slot. A decoded file with
   the right dimensions alone does not prove it is the file initially written.
   Offline replacement of a saved API original passed V1 and V3. Replacing a
   cache entry also passed V2. Bind the local file version at write time
   independently of mutable bytes, alongside the private checkpoint. Compare
   exact bytes when available. Preserve RB33 without image hashing, a new
   pixel archive or transfer changes. Check the prefix before advancing,
   billing and finishing. A mismatch cannot authorize another render or debit.
2. The frozen settlement owns user, amount, eligible outputs and the debit
   key. Currently polling, timers and queue retries disagree about insufficient
   balance. Stop automatic work on refusal. Allow one bounded continuation
   after temporary wallet failure using the same settlement. Persist the bound
   across restarts. Explicit owner action after top-up can settle the existing
   originals. Reading status must not retry a debit.
3. Success can become durable before history and registration. Existing ACK
   maintenance needs an intent. Record it by the time success is visible.
   Resume missing history and acknowledgements from verified published
   originals. Respect deletion, cancellation, queue fencing and Lab parent
   ownership. Completion repair cannot start generation, review or settlement.

Use counterexamples before each change. Cover damaged and missing evidence,
verified interrupted batches, queue and direct paths, user reads, continued
wallet failure, successful idempotent settlement and a second idle startup.
No live acceptance or release in this phase.

The first compatibility run exposed two ownership errors. The file writer
alone can bind the native version. An ID-only adapter has no file. PR38 and
PR39 frozen fixtures predate both adapter and cache version fields, so their
replay must use the old binding rules. New snapshots require their version
record and may not infer one from a file on recovery.

Crash tests distinguish the publication boundary from billing. V1 and V2
committed ready/completed before the first registration intent. The recovery
worker therefore saw no work. Lab already follows its current child, and must
not lose its specialized history when a generic acknowledgement is replayed.
A V3 debit receipt proved payment but a missing original still passed closure.
Keep the publication intent with the ready write (V1/Lab) or register it before
publication in the existing cache queue (V2). Only a full matching set of
durable native outputs can advance that intent. Insert missing indexed rows
without overwriting a newer projection. V3 must recheck the frozen set on
charged recovery, without entering the wallet again.

The older cache retirement fixture constructed a newly versioned request
but bypassed the writer with a raw JSON write. Use the real checkpoint
writer in that fixture as well. Never backfill an absent version on read.

For the stand-alone V2 process a maintenance pass with zero successes can
mean a registration outage. The durable pending queue, not the success count,
is authoritative for the next wakeup. Keep maintenance outside the generation
slot budget.
