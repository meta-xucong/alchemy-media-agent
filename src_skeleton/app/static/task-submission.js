function alchemyTaskId() {
  if (crypto.randomUUID) return crypto.randomUUID();
  // Older WebViews may expose only getRandomValues.
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 15) | 64;
  bytes[8] = (bytes[8] & 63) | 128;
  return Array.from(bytes, (value, index) =>
    ([4, 6, 8, 10].includes(index) ? "-" : "") + value.toString(16).padStart(2, "0")
  ).join("");
}

// One user action owns one immutable request. Only recover a lost transport receipt.
globalThis.postAlchemyTask = async function postAlchemyTask(send, path, options, getToken) {
  const { taskSubmission, ...args } = options;
  const owner = getToken();
  const key = alchemyTaskId();
  if (taskSubmission === "v1") args.body = { ...args.body, idempotency_key: key };
  else args.headers = { ...args.headers, "Idempotency-Key": key };
  const snapshot = JSON.stringify(args.body);
  for (let attempt = 0; ; attempt++) {
    try {
      return await send(path, { ...args, body: JSON.parse(snapshot) });
    } catch (error) {
      const lostReceipt = error?.name === "TypeError" || [502, 503, 504].includes(error?.status);
      if (attempt || !lostReceipt || args.signal?.aborted || getToken() !== owner) throw error;
    }
  }
};
