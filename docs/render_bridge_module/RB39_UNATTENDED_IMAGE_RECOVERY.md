# RB39 · Unattended multi-image recovery

## Correction model

The user can close the browser immediately after submitting a batch. After a worker restart,
the existing job should finish without a GET, another POST, a new planning pass or another
charge for a completed image. RB38 validates a saved image when called. It does not arrange
the next call.

* V1 keeps a frozen request in SQLite. Startup excludes it from legacy failure handling.
  Before this change a GET supplied the next invocation.
* Lab keeps a durable session and variant identities. A V1 child cannot advance the parent.
  The parent must own recovery and skip successful variants, including their charges.
* V2 queued runs already have a worker, a fenced lease and a frozen task snapshot. Direct
  image jobs have no queue claim. An API process must not steal the worker's job.
* V3 project generation uses an in-process owner queue. A dead runtime loses its executor
  and watchdog. Legacy restart handling closes the attempt even when the image journal
  and the same project plan can safely resume it.

This is auxiliary runtime work, including V3 foundation scheduling. No change to template,
prompt, image quality or price policy. Only the product's durable admission may authorize
work. Never infer permission from old failures, a missing file, an unconfirmed timeout,
a public projection or a displayed count. Restore the original owner, identity, cancellation
checks and product executor. Keep the journal, saved originals and idempotent billing as
the execution authorities. A claimed API request without a verifiable result must not
be issued again.

## Acceptance

Use temporary stores and offline doubles. Stop a worker after the first durable image.
Start a fresh process on those stores. Once restarted, allow only normal application
startup or queue processing and read-only inspection of persisted state. Check the
original first image, per-unit call counts, settlement keys, parent delivery and a second
idle restart. Check unknown execution, cancellation and damaged checkpoints separately.
Do not use any historical task as a live test input.


## V3 settlement boundary

A separate hard exit after the test wallet committed, before the worker persisted its
receipt, left two images and one debit in FINALIZING. The existing read endpoint waits
for the billing cooldown and then starts settlement with the old job key. Startup only
tried to close a failed worker, which correctly cannot own a frozen settlement. The
missing authority is a background wakeup after that cooldown. Keep wallet ownership,
original user, reviewed IDs, price and job key intact. Never send a batch back to
generation from FINALIZING. Before settlement is frozen, a complete set of bound
originals may continue through the existing review-only continuation. A manual review
fixture should yield no charge. Use a separate offline approved-review fixture to
exercise paid delivery and a lost wallet response.


## Isolated process validation

Use one new two-image job for each path and crash point, with a temporary state root.
Keep external sockets closed. Replace image, vision and wallet services with local
fixtures. Use the application lifespan, plus the queue worker for queued V2, in a new
process on the same files. Inspect only persisted records. Start an idle process again
afterward. Compare original pixels and execution IDs across boots. V2 stores the
first response in its private JSON checkpoint until the batch finishes, so compare
decoded pixels there against the delivered image.

| Forced exit | V1 | V2 direct | V2 queue | V3 project | Lab |
| --- | --- | --- | --- | --- | --- |
| First original saved, second not submitted | +1 | +1 | +1 | +1 | +1 |
| Second Bridge task accepted before its reply | lookup | lookup | lookup | lookup | lookup |
| Wallet committed before receipt saved | same key | same key | same key | same key | same key |
| Second API image accepted with no recoverable response | hold | hold | hold | hold | hold |

Each +1 means one new image request after restart. Lookup means reconciliation of the
second Bridge origin with zero new submissions. Every recoverable batch delivered two
distinct outputs. The wallet charged once for two images in V1, V2 and V3. Lab charged
once per completed variant, including the already paid first variant. The idle restart
added no image or debit. Hold means the unknown image was never reissued or charged by
the application. The first original stayed on disk. Product states vary for a held job.

The simulation shortened the V2 queue lease to one second. Production waits for the
configured lease before a different worker can reclaim work. V3 requires its private
executor admission and the original singleton store. A planning operation without an
admitted batch, an older terminal failure or an unverified API execution is outside
automatic continuation. No deployment, external image generation or real debit was used.
