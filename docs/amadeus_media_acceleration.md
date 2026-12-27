# Alchemy original image downloads

The main site authenticates the caller, checks each output's visibility and returns the original bytes from the owning product. Old media acceleration settings are inert. The browser, MCP and developer API use the same download routes.

- V1 and Lab use `/v1/outputs/{output_id}/download`.
- V2 uses `/api/v2/outputs/{output_id}/download`. Old links may include or omit `direct`. The gateway forces `direct=true` even when talking to an older V2 backend and rejects upstream redirects. Key-based downloads and sessions requesting byte verification retain their integrity checks.
- V3 has its own storage and download endpoint.

## Legacy media hostname

The public media DNS record has been retired. Compatibility covers the main site's historical download routes and query parameters. A bookmark pointing directly at the old media hostname may no longer resolve. Open the signed-in history on the main site and use the download action for the same work.

While cached DNS entries still reach Amadeus, its legacy handler validates the signature and expiry before redirecting to the main site. It omits the old query string and suppresses the referrer. The caller still needs access to the output on the main site. Invalid signatures return 403 and expired links return 410. The handler has no file alias and can be retired with the old server.

## Operations

Keep `alchemy-media-sync.timer` disabled and its service inactive. This is separate from the V2 resource sync worker. Do not delete the existing copies or make the mirror a fallback for missing or withdrawn originals. Before retiring any storage, verify each active history and output record against its native file, compare the bytes, check other consumers and preserve the rollback configuration. Verify production downloads using existing works only.
