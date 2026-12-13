// One user action owns one immutable request. Only recover a lost transport receipt.
globalThis.postAlchemyTask = async function postAlchemyTask(send, path, options, getToken) {
  const { taskSubmission, ...args } = options;
  const owner = getToken();
  const key = crypto.randomUUID();
  args.headers = { ...args.headers, "Idempotency-Key": key };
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
