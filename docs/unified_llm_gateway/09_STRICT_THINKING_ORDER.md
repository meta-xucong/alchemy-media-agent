# Thinking model order across products

This amendment supersedes the optional extra candidate in 07 and the
independent vision route in earlier specifications. It applies to inference
before and after rendering, including inputs containing images.

## Failure and correction model

The V3 view recognizer borrowed Lab's active vision model, so a configured
Kimi could receive a request before Claude. V3 exploration repair ended
after the second candidate. V2 multimodal and compatibility calls had
different fallback boundaries. V1 and Lab accepted provider overrides.

The shared transport policy owns exactly three slots. Claude is first
(including the structured gateway alias), Kimi second, GPT last. Existing
settings may choose a Claude variant only. Legacy model lists, historical
workspace metadata and vision-specific credentials cannot reorder the slots.
An unconfigured gateway cannot silently activate an independent route.
Feature enablement, mock adapters and explicit no-inference modes stay local.

Each product keeps its protocol, bounded time budget, validation and
continuation semantics. Transport failures, temporary unavailability,
model-scoped denials and unusable model output may advance. Explicit refusals,
shared authentication failures, invalid local inputs and cancellation stop.
Keep the same references, order and authority for each eligible attempt.
Never fall through to text-only when pixels are required.

V3 uses this as foundation infrastructure. Specialized modules retain their own
view and body contracts. V2 retains its own Claude checkpoints and assets.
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
