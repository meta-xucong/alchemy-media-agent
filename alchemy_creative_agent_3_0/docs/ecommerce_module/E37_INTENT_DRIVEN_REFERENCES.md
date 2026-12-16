# E37 — Intent-driven E-Commerce references and planning failures

## Correction model

A two-output request stopped before creative planning. One visual observation
was rejected because the client forced a sampling parameter. The remaining
observation could not satisfy a fixed front/rear pair. The project retained
the source-analysis state, but the asynchronous planning receipt lost it.

* Shared source transport owns optional request parameters. Use the endpoint's
  native sampling defaults for image observations and source selection.
  Keep one attempt per source, bounded timeouts and strict output validation.
* E-Commerce owns product evidence. Fresh projects use E31's verified, ordered
  upload pool and per-image observations. Output count is cardinality only.
  E36's existing creative planner decides each output's view and sources from
  the user instruction and the observations. Support compositions of two
  complementary originals within the existing physical budget. Preserve the
  user's explicit view requests. Keep General and Photography independent.
  The compact planning payload bypasses the long selection instructions.
  Both encoders must include the same short binding guidance when selection
  is delegated to the planner. Test the serialized payload as well as the
  resulting physical reference plan.
* Keep Doc263 admission, Doc269 freeze, identity, continuation and billing
  authority unchanged. Reject missing evidence, invalid selections and
  over-budget combinations before provider handoff. Do not infer a back view
  from position or synthesize an unseen product surface.
* The original planning operation owns its terminal status. Keep the stable
  planning_failed envelope and add only allowlisted codes. Preserve E32 holds,
  avoid automatic resubmission and keep provider text and identifiers private.

## Compatibility and verification

Existing jobs keep their frozen references. The bundled count policy and
legacy file-based count tables are superseded for new commands. Server tests
that inject an explicit, trusted view contract still exercise legacy receipt
verification. No schema migration, image request or deployment is required.
Clients can keep polling the original operation. Desktop and mobile show the
same localized failure reason, without claiming that a service fault is an
invalid upload.

Direct (non-background) calls also need the same reason after a reload.
The E31 project marker previously rebuilt an empty outage status, losing the
direct response's failure class. Preserve only the allowlisted code on that
marker and check its exact shape and job count before reading it. Historical
receipts without a trustworthy cause retain their generic wording.

For offline browser regression, open the collapsed desktop reference panel
before reading its rendered text. The active generation poll follows a job
to terminal state. Exercise simultaneous gallery reads explicitly while it
is still planned, then deliver stale reads and verify session isolation.

Use offline transport doubles for rejected sampling, timeouts, invalid replies,
complementary sources, alternate views and reuse. Check the final physical
selection and fail-closed paths, exact polling, project reopen and legacy
projections. No live provider traffic or account writes.
