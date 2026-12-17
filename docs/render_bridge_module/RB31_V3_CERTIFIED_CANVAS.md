# RB31 · V3 native canvas routing and one-slot recovery

The workbench asked for 9:16 and the Codex image attempt returned 887x1774 (1:2). The Bridge journal already verified and rejected that receipt. Do not broaden its tolerance, stretch or crop the image. The fix for future strict 9:16 work is to send a numeric size to a certified native Images route **before** generation, not to hope that Codex interprets a second prompt correctly.

## Scope and contract

- V3 only. With no certificate configured the existing routes are unchanged. A valid primary policy with strict ratios never sends a newly admitted matching unit to the prompt-only Bridge when the operation/size cannot be certified. Do not enable this policy for a ratio until the exact production route has passed the staged proof below.
- A size supported by the local adapter is necessary but insufficient. The certificate must be for the actual endpoint, configured model, transport profile, and separate generation/edit route, with an observed maximum reference count for the listed edit sizes. If a gateway serves multiple providers, pin the route or verify every eligible route independently before issuing a certificate. A model label, HTTP 200, or API passthrough alone is not evidence.
- With only a ratio requirement, verified native bytes are delivered unchanged. For an explicit pixel size the adapter prefers exact native output. It can resize an exactly proportional, certified native raster if the established delivery contract allows resizing. A strict native-pixel requirement is not resized. A nonproportional image is never normalized.
- Recovery mode is optional and not the end-state for targeted ratios. Only a newly admitted first attempt opted into recovery can get the one sibling. It requires a verified wrong-canvas Bridge receipt, an intact original failure, and no original registration, cancellation or existing image. The original remains terminal. The sibling lives under the same job/slot, uses the existing durable single-use API claim, and does not replay if the provider's result is unknown. A published candidate keeps the same V3 review/settlement flow; recovery spends the same additional-attempt budget as quality retry. Existing jobs are not migrated or restarted; the V3 status endpoint never submits.
- A decoded certified API result is durably stored before product publication. Restart can resume its original checkpoint. An ambiguous response cannot be reconstructed from a timeout; fail closed rather than sending again. No new image checksum or third-party credentials are introduced.

## Operator configuration

Set `ALCHEMY_V3_CERTIFIED_CANVAS` in the V1/V3 server process environment only after the acceptance below. The following is an **illustration**, not a real certificate:

```json
{
  "mode": "primary",
  "endpoint": "https://certified-gateway.example/v1",
  "model": "gpt-image-2",
  "profile": "openai_standard",
  "generation_sizes": ["864x1536"],
  "edit_sizes": ["864x1536"],
  "max_references": 1,
  "strict_ratios": ["9:16"]
}
```

Match endpoint, model and profile to the running provider. Do not apply the example to a pooled route without confirming its resolved upstreams. Omit unproven sizes and operations. A missing certificate does not certify Codex; it leaves the previous behavior intact. Changing or removing a certificate blocks new claims for prepared certified attempts; images already returned are recoverable without sending again. Use protected environment configuration; do not commit secrets.

## Release acceptance

1. Offline: replay the original 1:2 case; prove a strict fresh request goes straight to the certified path with `size=864x1536` on both SDK routes, not a Codex prompt; verify actual bytes, exact-pixel delivery and unchanged ratio-only bytes. Exercise duplicate polling, concurrent claims, output-store interruption, lost HTTP response, bad response dimensions, and an existing failed job.
2. On an inactive candidate, use the authorized V3 QA credential (`V3_CANDIDATE_AUTH_TOKEN` in the guarded workflow). Test one neutral 9:16 generation and one neutral one-reference edit with a synthetic source image. Test exact-pixel delivery from the verified native raster. Save request ID, resolved gateway upstream, outbound size, decoded original/delivered dimensions, and QA wallet ledger movement. For failed operations do not resubmit a new job solely because the status is unknown. Use isolated fixtures for decline/cancel/recovery and compare debit ledger IDs, not call counters alone. Browser status should show a canvas recovery only while a claimed call is active.
3. Activate only after the actual runtime path passes. Start with one pinned, observed ratio and keep the regular deployment guards. The certificate does not promise upstream uptime. Any route/key/version change affecting capabilities needs re-verification.

References: [Images generation size documentation](https://developers.openai.com/api/reference/resources/images/methods/generate), [Images edit size documentation](https://developers.openai.com/api/reference/resources/images/methods/edit). These describe OpenAI's API, not the actual Aiself gateway route.

## RB32: pass native 9:16 back to the Bridge

Optional field: add "bridge_exact_profile":"alchemy-exact-image" to the
existing certified V3 canvas configuration after the dedicated Bridge worker
passes real generation and edit. This uses the existing Bridge endpoint and
workspace but durably selects a distinct profile for newly admitted certified
864x1536 V3 requests. When the exact profile is unavailable before submission,
the existing native API path remains available. Never route an already
submitted or uncertain Bridge task to the API. Preserve old units and receipts.

A Bridge success has execution_profile_id=alchemy-exact-image and
executor_kind=openai_images_api in its image provenance, plus the Bridge
task/receipt and native versus final delivery dimensions. This identifies a
Bridge-managed image API backend, not native Codex or an Alchemy direct call.
Do not change V1, V2, Lab, 404token, or other canvas routing. For rollback,
remove the new field first; keep resolving and acknowledging frozen units.
