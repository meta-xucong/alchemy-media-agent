# Alchemy original image downloads

The main site authenticates the caller, checks each output's visibility and returns the original bytes from the owning product. Old media acceleration settings are inert. The browser, MCP and developer API use the same download routes.

- V1 and Lab use `/v1/outputs/{output_id}/download`.
- V2 uses `/api/v2/outputs/{output_id}/download`. Old links may include or omit `direct`. The gateway forces `direct=true` even when talking to an older V2 backend and rejects upstream redirects. Key-based downloads and sessions requesting byte verification retain their integrity checks.
- V3 has its own storage and download endpoint.

## Legacy media hostname

Keep the old hostname and its TLS certificate for signed-link compatibility only. Amadeus must validate the original signature and expiry before redirecting an eligible V1 or V2 path to its canonical HTTPS URL. Never forward the query string or send the signed URL as a referrer. The caller still needs access to the output on the main site. Invalid signatures return 403 and expired links return 410. Use the download action in the signed-in history to get a fresh original.

## Operations

Keep `alchemy-media-sync.timer` disabled and its service inactive. This is separate from the V2 resource sync worker. Do not delete the existing copies or make the mirror a fallback for missing or withdrawn originals. Before retiring any storage, verify each active history and output record against its native file, compare the bytes, check other consumers and preserve the rollback configuration. Verify production downloads using existing works only.
