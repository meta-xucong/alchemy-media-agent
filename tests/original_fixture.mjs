import { createHash } from "node:crypto";

export const png = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=", "base64");

export function originalResponse(body = png, overrides = {}) {
  return new Response(body, { headers: {
    "Content-Type": "image/png",
    "X-Alchemy-Original-Bytes": String(body.length),
    "X-Alchemy-Original-SHA256": createHash("sha256").update(body).digest("hex"),
    ...overrides,
  } });
}
