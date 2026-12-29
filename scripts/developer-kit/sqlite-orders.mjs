// Reference adapter for a NEW, private receipt table. Pass a synchronous
// SQLite handle (e.g. DatabaseSync). Never seed this from a browser request.
export function sqliteOrders(db) {
  db.exec('CREATE TABLE IF NOT EXISTS alchemy_orders (' +
    'tenantId TEXT NOT NULL, customerId TEXT NOT NULL, orderId TEXT NOT NULL, ' +
    'version INTEGER NOT NULL DEFAULT 1, origin TEXT NOT NULL, product TEXT NOT NULL, ' +
    'owner INTEGER, taskId TEXT, parentId TEXT, operationId TEXT, kind TEXT, ' +
    'submissionKey TEXT, proof TEXT, PRIMARY KEY(tenantId,customerId,orderId))');
  // Keep the original Lab alias in the record. Both forms occupy one claim.
  const task = "CASE WHEN product='lab' AND taskId GLOB 'ses_lab_?*' " +
    "THEN substr(taskId,5) ELSE nullif(taskId,'') END";
  const submission = "CASE WHEN product IN ('v2','v3','lab') THEN lower(submissionKey) ELSE submissionKey END";
  db.exec("CREATE UNIQUE INDEX IF NOT EXISTS alchemy_task_claim ON alchemy_orders(origin,product,(" + task + "))");
  db.exec("CREATE UNIQUE INDEX IF NOT EXISTS alchemy_submission_claim ON alchemy_orders(" +
    "origin,product,coalesce(parentId,''),(" + submission + "))");
  const where = " WHERE tenantId=? AND customerId=? AND orderId=?";
  const scope = s => [s.tenantId,s.customerId,s.orderId];
  const find = db.prepare("SELECT * FROM alchemy_orders" + where);
  const claims = "SELECT tenantId, customerId, orderId FROM alchemy_orders WHERE origin=? AND product=? AND ";
  const byTask = db.prepare(claims + "(" + task + ")=?");
  const bySubmission = db.prepare(claims + "coalesce(parentId,'')=? AND (" + submission + ")=?");
  // Unique indexes and a conditional update commit together in one SQLite statement.
  // Every business-side change must increment version. Do not recycle local order IDs.
  const guard = where + " AND version=? AND origin=? AND product=?";
  const owner = db.prepare("UPDATE alchemy_orders SET owner=?,version=version+1" +
    guard + " AND owner IS NULL AND (" + task + ")=?");
  const restore = db.prepare("UPDATE alchemy_orders SET taskId=?,operationId=coalesce(operationId,?),version=version+1" +
    guard + " AND owner=? AND (" + task + ") IS NULL AND (operationId IS NULL OR operationId=?)");
  return {
    load: s => find.get(...scope(s)),
    ownersOf: link => byTask.all(link.origin,link.product,link.taskId),
    ownersOfSubmission: row => bySubmission.all(row.origin,row.product,row.parentId ?? "",
      row.product === "v1" ? row.submissionKey : row.submissionKey.toLowerCase()),
    bindOwner: (s,v,user,link) =>
      owner.run(user,...scope(s),v,link.origin,link.product,link.taskId).changes === 1,
    bindTask: (s,v,user,link,op) =>
      restore.run(link.taskId,op ?? null,...scope(s),v,link.origin,link.product,user,op ?? null).changes === 1,
  };
}
