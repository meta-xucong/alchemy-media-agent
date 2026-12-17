# Thinking model order across products

This amendment supersedes the optional extra candidate in 07 and the
independent vision route in earlier specifications. It applies to inference
before and after rendering, including inputs containing images.

## Failure and correction model

The previous order put Claude first and left separate routes for some
compatibility calls. V1, V2, V3 and Lab now use the same order for text,
reference analysis, planning, repair and visual review.

1. GPT-6.3 Astra (`gpt-6.3-astra`) uses Responses. For HTTPS requests to
   `aiself.vip`, the transport sends `gpt-6.3-astra-alchemy-structured`.
2. Claude Sonnet 5.5 uses Messages, with the
   `claude-sonnet-5-5-alchemy-structured` alias on the aiself gateway.
3. Kimi K3 (`kimi-k3`) uses Chat Completions.

### Dedicated Astra route

The public Astra pool can dispatch identical model names to different
providers. To isolate structured inference, provision the dedicated alias
before activating this client. Pass the alias unchanged through aiself,
with Astra pricing, and map it to `gpt-6.3-astra` on the Wokey GPT account
only. Check the effective account mappings after scheduler refresh. Removing
Wokey from the set of available accounts must leave zero eligible accounts
for this alias. Keep the general Astra route unchanged.

Product settings, stored decisions and the candidate order continue to use
the canonical model. Check the effective provider using the request and
upstream records. A retryable failure advances to Claude and then Kimi.
The public Astra route must never become an extra attempt. Roll back the
client before retiring the alias. Image rendering uses independent routes.

The shared transport policy owns these three slots. Existing settings
may choose a Claude variant only. Legacy model lists, historical
workspace metadata and vision-specific credentials cannot reorder the slots.
An unconfigured gateway cannot silently activate an independent route.
Feature enablement, mock adapters and explicit no-inference modes stay local.

Each product keeps its protocol, bounded time budget, validation and
continuation semantics. Transport failures, temporary unavailability,
model-scoped denials and unusable model output may advance. Explicit refusals,
shared authentication failures, invalid local inputs and cancellation stop.
An HTTP 400 normally stops the operation. The gateway also uses 400 for a
generic provider failure. Only its known opaque `upstream_error` envelope
with no error code, field, or additional details can advance to the next
model. Neither the status nor the message alone permits another attempt.
Keep this classification inside planning and review. It never authorizes
another render, a new job or a payment retry.
Keep the same references, order and authority for each eligible attempt.
Never fall through to text-only when pixels are required.

V3 uses this as foundation infrastructure. Specialized modules retain their own
view and body contracts. V2 retains its own checkpoints, selected template
and reference assets. Legacy Claude configuration names identify the V2
controller. Each new stage starts with Astra. Once Claude takes over a
stage, its compressed continuation stays within that stage's time budget
and leaves time for Kimi. Report the actual model for each attempt.
No image request, storage, billing or task recovery policy belongs to the
thinking route. Offline acceptance uses stubbed transports and covers first
success, each failure boundary, exhaustion, terminal errors, reference
preservation and the normal rendering handoff.

## Offline checks

- V1 and Lab use `tests/test_strict_thinking_order.py` for the shared order,
  overrides and failure simulations.
- V2 uses `custom_media_agent_2_0/tests/test_strict_thinking_gateway.py`
  for planning and compatibility paths. The adjacent
  `test_real_visual_review.py` covers visual review.
- V3 uses `alchemy_creative_agent_3_0/tests/test_v3_strict_thinking_route.py`
  for reference selection, structured decisions and review.

Run each product suite with its own test settings. Before a future rollout,
verify the unified gateway key and base URL in each runtime. A legacy
vision key alone no longer enables a real inference call.
