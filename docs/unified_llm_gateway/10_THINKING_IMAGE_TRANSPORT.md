# Visual planning transport

## Correction model

The original upload owns the asset identity, dimensions, evidence handle, OCR, and render input.
Only a model's visual planning request needs a transport rendition. Previously V3 sent
entire files as base64. A 30 s recognition budget split three ways left 10 s for
the first model, and the HTTP client's individual inactivity timers did not bound
the whole exchange. An upstream rate limit can consume part of this window but
is a separate failure. V2 checkpoint stages and Lab also reread and encoded
uploads on failover. V1 planning uses local asset descriptions and needs no
additional visual request.

This is a shared inference transport correction, including the V3 foundation.
Keep the existing selection, intent, reference binding, Claude continuation,
retry classification and Claude → Kimi → GPT policy authoritative. Never
change a source asset, substitute a preview for the generator, drop difficult
images, or add inference attempts in response to a local image failure.

Prepare a full-frame, orientation-correct, bounded in-memory representation per
bound input. Preserve input order, transparency, and fine detail within a
per-image and aggregate encoded budget. Reuse it within the same operation
across protocols. Include preparation in a monotonic budget. Reserve time
for later candidates, reclaim unused time on fast failures, and cancel the
HTTP exchange on wall-clock expiry. Keep explicit shorter limits effective.
No preview cache on disk or across users. Output review, OCR and delivery
retain their source-of-truth inputs.

## Operational limits

- Keep up to 2048 pixels on the long edge without upscaling. The base64
  image payload is bounded at 512 KiB per image and 2 MiB per batch,
  excluding the envelope and text. Small supported stills can pass unchanged.
- General selection and each e-commerce source observation default to 120 s
  total. The first model has at most 40 s. After a fast 429, the next two
  can each use nearly 60 s. Existing explicit limits still apply up to 120 s.
  V3 logs counts, transport sizes, budgets, elapsed times and status codes.
- V2 visual checkpoints reserve half their stage for fallback within the
  configured relay ceiling. Text-only checkpoint timing is unchanged.
  Lab retains its two-window API and shares the whole budget across preparation
  and all attempts. A call without an explicit image window defaults to 120 s
  total, and the existing intent director still uses 150 s.
- Some Lab callers build the reference plan after intent analysis. The upload
  policy owns the maximum count. Enforce it before reading any image so a
  request exceeding that limit cannot send an incomplete or unbounded set.

## Offline acceptance

Exercise large and small inputs, transparent and rotated images, multi-image
limits, invalid inputs, delayed responses, early rate limits, exhaustion and
a fallback succeeding with identical bound pixels. Check the original bytes
at generation boundaries independently. Use synthetic data or existing local
fixtures, with external traffic and real rendering disabled.
