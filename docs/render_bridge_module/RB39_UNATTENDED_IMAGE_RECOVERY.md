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
