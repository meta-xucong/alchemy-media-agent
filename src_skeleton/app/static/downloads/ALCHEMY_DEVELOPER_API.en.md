# Alchemy developer quickstart

Get the [latest starter kit](https://alchemy.aiself.vip/downloads/alchemy-developer-kit.zip) from the [Open Platform](https://alchemy.aiself.vip/open-platform#developer). You need Node.js 18 or later. No MCP, browser session or npm packages are required. The [online examples](https://alchemy.aiself.vip/api-access#developer-guide) and the kit share the same request functions.

For programmatic access, read `developer_kit`, `developer_guide`, `developer_guide_en` and `openapi` from `GET /api/access/capabilities`. Use each complete path on the main Alchemy origin, including the version parameter. Omit credentials when downloading these public files.

## 1. Start offline

Extract all files into a new folder. Open a terminal in the folder containing `run.mjs`. On Windows, right-click in the folder and choose Open in Terminal. On macOS or Linux, type `cd `, drag the folder into the terminal and press Enter. Check `node -v` for v18 or later. If node is missing, install [Node.js](https://nodejs.org/) and reopen the terminal.

Run these one at a time or choose your product. They stay offline even with a key configured. No real tasks or charges.

```sh
node check.mjs
node run.mjs v1
node run.mjs v2
node run.mjs v3
node run.mjs lab
```

Look for `Offline OK`. The first command simulates recovering a V2 submission after a timeout. The product demos use simulated responses for upload, confirmation, submission, recovery, polling and download. Temporary files are removed. No real images are produced. For `Cannot find module`, check the working folder and extract all files. Stop here for a fully offline test.

**Billing safeguard**　The CLI and the V3 script copied from this release require `--generate` for billable submissions. Replace older copies that may submit immediately. Running `v1-lab.mjs`, `v2.mjs` or `v3.mjs` by itself only prints a hint. When integrating the functions directly, call submission functions only after the user confirms the cost.

## 2. Check access and find IDs online without generating

Sign in to [API keys](https://alchemy.aiself.vip/api-access) and create or reuse a key for your product. A new key is shown in full only once. Use it only on a trusted server or terminal. Keep it out of client code, bundles, logs, URLs and chats. Run the line for your shell, paste the raw key without `Bearer ` and press Enter. The input stays hidden.

Windows · PowerShell

```powershell
$env:ALCHEMY_API_KEY = [System.Net.NetworkCredential]::new("", (Read-Host "Alchemy API key" -AsSecureString)).Password
```

macOS / Linux · Bash / zsh

```sh
read -rs ALCHEMY_API_KEY && export ALCHEMY_API_KEY
```

Run the first line in **the same terminal**. Run either lookup if needed. None of these commands submits a generation.

```sh
node check.mjs --live
node run.mjs v2 --list "coffee"
node run.mjs lab --list
```

- Expect `Read only · enabled products:` followed by the product names. `node check.mjs --live v2` also checks for V2. For missing access, check the key, its expiry and the account. Close the terminal to clear this session's setting.
- V2 uses `POST /api/v2/prompt-cases/search` for search only. Read `cases[].case_id`. Change or omit the query. The example lists up to 120 cases. For pagination keep the filters and pass `next_cursor` as `cursor` until `has_more` is false.
- Lab uses `GET /api/lab/rare-style-explorer/styles`. Choose an enabled `styles[].id`. An optional word after `--list` filters the list. Both catalogs print IDs first. If empty, change or remove the filter.

Use `https://alchemy.aiself.vip` and a single `Authorization: Bearer YOUR_API_KEY` header. Check `surfaces` and `user_id` from `GET /api/access/capabilities` for product access and task ownership. Keys grant no administrative rights. API counts include reads and do not measure charges.

### Show Chinese V2 template cards

Call `POST /api/v2/prompt-cases/search?lang=zh-CN` on your server. Keep the query parameter for pagination and similarity searches. Leave the request body unchanged and keep the API key on your server. Omit the parameter for the original response.

Render `display.title`, `display.summary`, `display.tags` and `display.category`. The raw `summary` may contain prompt text or JSON. Show a filter's `label`, submit its original `value`, and select templates by `case_id`.

Copy `v2-cards.zh-CN.mjs` from the kit to your frontend. Pass in the original case object. The helper prefers the API's display fields and also works offline with older responses and cached cards. It needs no key or translation service.

```js
import { v2CaseCard } from "./v2-cards.zh-CN.mjs";

// item is one entry in cases, related_cases or first_match_variants
export function renderCard(item, titleEl, summaryEl, tagsEl) {
  const { title, summary, tags } = v2CaseCard(item);
  titleEl.textContent = title;
  summaryEl.textContent = summary;
  tagsEl.textContent = tags.slice(0, 2).join(" · ");
  return item.case_id;
}
```

The same parameter works with `GET /api/v2/templates`, `/api/v2/templates/page`, `/api/v2/structured-templates` and `/api/v2/prompt-cases/{case_id}`. Read `templates[]`, `items[]`, `groups[].cases[]` or the detail object respectively. Use `/api/v2/templates/index` for translated filter labels. New cases without Chinese copy show a category description.

### Read the current balance

After setting `ALCHEMY_API_KEY`, run `node check.mjs --balance`. You can also select **Current account balance** in the [API section](https://alchemy.aiself.vip/open-platform#api) to copy a Bash or PowerShell command.

```sh
curl -sS "https://alchemy.aiself.vip/api/access/balance" -H "Authorization: Bearer $ALCHEMY_API_KEY"
```

`GET /api/access/balance` takes no parameters, body or idempotency key. Any active V1, V2, V3 or Lab API key can read its owner's shared wallet. The request counts toward API usage, incurs no charge and never generates images.

A successful response contains one numeric field, for example `{"balance":12.5}`, in the same units as the account page. A zero balance returns `{"balance":0}`. If the request fails or the amount is missing, display “Balance unavailable” and retry only this read later. The `balance_after` field in a usage record is a historical snapshot.

### Read V1 and Lab history without skipping images

`GET /v1/image/history`, `GET /api/lab/history` and the compatible `GET /api/lab/rare-style-explorer/history` default to 50 items. Set `limit` to 1–1000 and start at `offset=0`. Keep the account, product and filters fixed. **Advance by the number of items received.** An older server may return only 200 of 500 requested items. Continue at 200 even though the page is short. Stop at `total`. If an empty page contradicts the total, pause and check the original query.

This server-side example counts unique images for an authorized merchant without printing customer data. Each `id` identifies an image. One task can deliver several images. A shared account's history cannot establish which customer owns an image. Use `readOrder` in section 5 for customer requests.

```js
import { readHistoryPage } from "./v3.mjs";
const ids = new Set();
let offset = 0;
do {
  const page = await readHistoryPage(process.env.ALCHEMY_API_KEY, "v1", {limit: 500, offset});
  for (const item of page.items) ids.add(item.id);
  offset = page.nextOffset;
} while (offset !== null);
console.log(ids.size);
```

For Lab use `"lab"` instead of `"v1"`. Each request reads its own snapshot. If records change while paging, reconcile from the beginning once the list is stable. On interruption, retry only the same GET and advance after receiving a complete page. Use the separate pagination contracts for V2 and V3.

## 3. Use your own reference image

The example accepts one PNG, JPEG or WebP, up to 8 MiB in the kit. Place it in the extracted folder or quote its path. All four products accept `--image "./reference.png" --rights` on a new task. Pass `--rights` only if authorized. Upload occurs in the paid mode below. Missing consent, mismatched IDs or unready assets stop submission. Never pass local paths, web URLs or IDs from another account or product as generation assets.

| Product | Upload root | Create ticket | Generation input |
| --- | --- | --- | --- |
| V1 | `/v1/assets` | `POST /v1/assets/upload-url` | `asset_ids: [asset_id]` |
| V2 | `/api/v2/uploads` | POST to root | `assets: [asset_id]` or objects below |
| V3 | `/api/v3/creative-agent/uploads` | POST to root | `uploaded_asset_ids: [asset_id]` on both project and job |
| Lab | `/api/lab/uploads` | POST to root | `reference_mode: "guided"` with `reference_assets: [{asset_id,role}]` |

1. Send `filename`, `mime_type`, `size_bytes` and `role`. V1 uses `declared_role` instead. V1 and Lab also take `consent: {user_confirmed_rights: true}`. Save the returned `asset_id`. Verify that `upload_url` points to the `/content` route for that ID, product and origin. On an empty or mismatched URL, stop and check file type, size and rights.
2. Append `/{asset_id}` to the root. PUT JSON with `content_base64` and `mime_type` to its `/content`, without a data URL prefix. Expect `stored`.
3. POST `{}` to the asset's `/complete` and GET the asset. Verify `ready` and matching IDs on both responses. Read `id` on V1 records and `asset_id` elsewhere. See `upload` in `run.mjs`.

V2 `assets` supports string IDs or objects as shown in the [public schema](ALCHEMY_OPENAPI.json). `--mode` defaults to `preserve`. Use `extract_content` for menu details, `style_only` for style guidance or `replace_slot` for slot replacement. The field is `notes`, plural.

```json
{"assets":[{"asset_id":"READY_ASSET_ID","role":"subject_reference","reference_mode":"extract_content","notes":"Keep each item and its price"}]}
```

### V2 references and edits

For a new composition or a template fill, list the references in `assets` and describe their roles. Omit `edit_source_asset_id` even if you want to preserve details from the originals. A selected template still controls the layout.

To edit one existing image, include the ready upload in `assets` and set the top-level `edit_source_asset_id` to its ID. For example, use `{"assets":["BASE_ID","REFERENCE_ID"],"edit_source_asset_id":"BASE_ID"}`. Order never selects a base. The `revision` mode hint also requires an explicit original.

Check the task status even on HTTP 200 or 202. For a failed run, read `diagnostic.code` or `failure_code`. The codes `v2_edit_source_required`, `v2_edit_source_unavailable` and `v2_reference_unavailable` indicate a missing selection, an unavailable original or an unavailable reference, respectively. For `v2_reference_not_bound`, retain the run ID and contact support. These failures stop before image dispatch. Never resubmit automatically. A changed body requires a newly confirmed task with a fresh key.

## 4. Four integration examples, only after confirming charges

**Each line below is a separate paid example. Do not run them as a batch.** Use a new folder name under a writable parent. Pick one product and replace paths and IDs first. Keep one folder per order. If it exists, stop and check the original task in section 5. Each example requests one image. Account billing rules apply.

### Confirm quantity, aspect ratio and charges

Show the product, image count and aspect ratio before running one paid command. The kit defaults to one image and automatic framing. Append `--count 1 --aspect-ratio 3:4` only to a new order. Never pass these flags to `--resume`. Presets are `1:1`, `2:3`, `3:2`, `3:4`, `4:3`, `4:5`, `5:4`, `9:16` and `16:9`. A preset allows the native resolution at that ratio.

| Product | Kit count | Request fragment for one portrait at 3:4 |
| --- | --- | --- |
| V1 | 1 to 10 | `{"count":1,"size":"1152x1536","size_mode":"aspect"}` |
| V2 | 1 to 8 | `{"output":{"count":1,"aspect_ratio":"3:4"}}` |
| V3 | 1 to 4 | Set both `metadata` and `auto_generate.metadata` to `{"require_real_images":true,"requested_image_count":1,"requested_image_size":"1152x1536"}` |
| Lab | 1 to 4 per style | `{"images_per_style":1,"target_count":1,"aspect_ratio":"3:4"}` |

Use the count field for the endpoint you call. V1 image jobs use top-level `count`. For image messages use `target: "image"` and `preferences.count`. Lab uses `target_count` and `images_per_style`. Copying quantity fields between products can return 422. Always specify the intended quantity in the correct location.

V1 image messages reject `preferences.target_count` and `preferences.output.count`. V3 uses `metadata.requested_image_count`. Keep the planned and rendered sizes consistent, including any `auto_generate.image_options.size` or separate render request's `image_options.size`. A ratio of `3:4` matches `1152x1536`. Two explicit pixel sizes must match exactly. On 422, check the reported field and stop automatic resubmission.

These are partial bodies. The multi-style Lab API accepts up to 12 images in total, at most 4 per style. A V2 creative request needs a prompt, a template or an asset. Use `output` for creative runs and revisions, and `prompt_plan.provider_parameters` for low-level image jobs. Avoid top-level `aspect_ratio` and `output.ratio`. Pixel dimensions and aspect ratio must agree. Existing MCP pixel presets remain supported. For exact pixels, use `size_mode: "pixels"` in V1 or `output.size` in V2.

Send positive integers. Zero, negative values, booleans, fractions and counts outside the product range are rejected. Omit the field to keep the product default. Legacy decimal integer strings remain supported. On 422, check `diagnostic.fields[].path`. Confirm that the original task was never accepted. After changing a body, obtain fresh user confirmation and use a new key.

To inspect V2 settings offline, run this inside the extracted kit. It only prepares the request and incurs no charge.

```mjs
import { prepareV2Task } from "./v2.mjs";
const task = prepareV2Task(null, "A coffee menu", [], {count: 1, aspectRatio: "3:4"});
console.log(JSON.parse(task.body).output);
```

### V1 · Single image

```text
node run.mjs v1 --generate order-v1 --prompt "A ceramic mug by a window"
```

Your app assigns `project_id`. The example uses `randomUUID()`. No V3 project is needed. Take `id` from `POST /v1/sessions` as `session_id` for `POST /v1/image/jobs`. Use the `Idempotency-Key` header for the session and a separate JSON `idempotency_key` for generation. Poll `GET /v1/image/jobs/{id}` using the image job ID. At `ready` download `outputs[].url`.

**Legacy messages**　Only an explicit `target="image"` on `POST /v1/sessions/{session_id}/messages` can start a paid task. Omitting target or using auto, video, batch or revise returns guidance and empty `job_ids`. If you relied on automatic routing, confirm payment with the user before setting image. Use `/v1/image/jobs/{job_id}/revise` for revisions.

Send a per-order `idempotency_key` at the top level of the JSON body and put image options in `preferences`. This uses the same session, task key and request content as the standard image endpoint. Check `job_ids[0]` for progress. HTTP 200 alone does not confirm delivery. Legacy requests without a key still work and may reuse identical tasks. If the receipt is lost, follow section 5 before taking any other action. Do not resubmit through another endpoint.

### V2 · Template with a reference

The kit uses the queue by default. For a direct run, append `--direct` to the generation command below. Choose one route and run it once. The kit saves a UUID v4 and the body before submitting. Direct runs use `POST /api/v2/creative/runs`. HTTP 202 confirms acceptance. The kit saves the ID, polls the original task and downloads the result. After a restart, use `node run.mjs v2 --resume order-v2` for read-only recovery.

For your own integration, pass the saved task to `await submitV2Task(baseUrl, apiKey, task, {direct: true})`. Save the returned `run_id`, then call `await waitV2Task(baseUrl, apiKey, runId)`. If the reply is lost, the kit checks `GET /api/v2/creative/submissions/{submission_id}` with the original key. Once you know the ID, poll that resource only. Revisions also use `run_id`. For a low-level image job, follow `job_id` at `GET /api/v2/image/jobs/{job_id}`. Older clients can still receive an inline result for fast operations. If both the key and ID are missing, automatic recovery is impossible. Never resubmit on 404 or `pending_confirmation`.

```text
node run.mjs v2 --generate order-v2 --prompt "Create a coffee menu with drink photos" --case CASE_ID --image "./menu.png" --rights --mode extract_content --notes "Keep all names and prices"
```

Replace `CASE_ID` with a case from section 2 and provide an authorized `menu.png`. Omit `--case CASE_ID` to skip the template. The selected template controls layout and the image supplies content. Send `template_case_id` and the idempotency header to `POST /api/v2/creative/runs/async`. Save `run_id` and poll `GET /api/v2/creative/runs/{run_id}?view=compact`. No images are expected during `planning`. At `completed` read `generation_jobs[].outputs[].url`. Use `?view=full` for complete prompts and execution details.

**Download V2 originals directly from the main site.** The kit handles this automatically. For a custom integration, use `GET /api/v2/outputs/{output_id}/download?direct=true` for both immediate and delayed downloads. Send the original account's bearer key only to the original HTTPS API origin. Never follow redirects, cache temporary signed links or send credentials to a media host.

If you already have a `run_id`, save this read-only example as a separate `.mjs` file alongside the kit. Replace `RUN_ID` with the saved ID. It reads the first image into memory. To save all originals to disk, use `--resume` in section 5.

```js
import { readV2Task, downloadV2Original } from "./v2.mjs";
const base = "https://alchemy.aiself.vip", key = process.env.ALCHEMY_API_KEY;
const run = await readV2Task(base, key, "RUN_ID");
if (run.status === "completed") {
  const [output] = run.generation_jobs.flatMap(job => job.outputs || []);
  const { data, ext } = await downloadV2Original(base, key, output.url, run.run_id);
  console.log(output.output_id, ext, data.length);
}
```

### V3 · Project workflow

Poll an accepted job with `GET /api/v3/creative-agent/jobs/{job_id}?read_only=true&view=compact`. This preserves the job ID, output order, review and pending settlement state without starting or resuming generation. For full details, keep `read_only=true` and omit `view`. After a disconnect, respect `Retry-After` and repeat only the original lookup. Do not submit another generation.

Omit `role` when uploading to let Alchemy determine how to use the image. To set a role explicitly, choose a value from the V3 upload schema in OpenAPI, such as `product_reference` or `style_reference`. Sending `general` or `auto` returns HTTP 400 with `v3_upload_role_invalid`. Fix `body.role` before uploading again. No asset or generation was created.

To edit an existing design or adapt it to several formats, upload the original and include its ID in `uploaded_asset_ids` for this job, or explicitly select the original in your project. The code `source_image_required` means planning stopped before any image request was sent. Keep the receipt and do not resubmit automatically. Supply the original or ask for a new design from scratch, then confirm with the user before starting a new task with a new key. Multiple new images of the same subject need no upload.

```text
node run.mjs v3 --generate order-v3 --prompt "A travel poster with a mountain lake"
```

First call `POST /api/v3/creative-agent/projects` for `project.project_id`. Then call `POST /api/v3/creative-agent/projects/{project_id}/jobs` with `auto_generate`. Keep a separate idempotency header for each step. If only `metadata.current_operation.operation_id` is available, poll `GET /api/v3/creative-agent/projects/{project_id}/planning-operations/{operation_id}` for this operation’s `job_id`. Then use `GET /api/v3/creative-agent/jobs/{job_id}`. At `generated`, `selected` or `completed`, append `/export` and download `manifest.generated_assets[].download_url`. Never guess from the latest project or job.

A valid operation ID during `planning` confirms acceptance. The job ID may be absent, an empty string or null. Keep the original directory and `.job` file. After a disconnect, use `--resume` with the updated kit. Do not resubmit. If both IDs are missing, look up the original submission key first.

### Lab · Selected style

```text
node run.mjs lab --generate order-lab --prompt "A blue ceramic vase" --style STYLE_ID
```

Replace `STYLE_ID` with a style ID from section 2. Send `selected_style_ids` and the idempotency header to `POST /api/lab/rare-style-explorer/sessions`. Poll `GET /api/lab/rare-style-explorer/sessions/{session.id}`. At `completed` match `board.groups[].cards[].variant_id` to `session.variants[].id` and use `asset.output_id` for `/api/lab/outputs/{output_id}/download`.

For either `/api/lab/history` or `/api/lab/rare-style-explorer/history`, use `items[].session_id` directly to look up the original session. Multiple images can share a session. Match the history item's `id` and `job_id` to the output and child job. Cached `ses_lab_…` IDs still work for lookup. Save the returned `session.id` (`lab_…`) for future reads. If the ID is missing, recover the receipt with the original submission key. Never resubmit.

Use `session.status` for the whole order. While it is `running`, record individual failures and keep polling the same session. At `partial_success`, save the session ID and download the successful `session.variants[]`. The kit reports failed variant IDs and codes and exits with a nonzero status for partial completion. After an interruption use `--resume` with the original directory. If the copied example throws, check `error.result` for the accepted session and available images. Never automatically submit replacements.

Each product prints `Saved` and a local path after download. Use the same key only for HTTPS download routes on the original service. Reject other hosts and redirects. Keep task folders private and out of Git. They contain prompts, IDs and images. Never save keys there.

## 5. Recover with read-only requests

For these five GETs, replace `{uuid}` with **the original UUID v4 used for that creation request**. Generate it once with `crypto.randomUUID()` before submitting. Store it on your server with the original body, account and order. A project and a new job in that project have separate keys. Never generate a new key for lookup or substitute an order ID or task ID.

```text
GET /v1/session-submissions/{uuid}
GET /api/v2/creative/submissions/{uuid}
GET /api/v3/creative-agent/project-submissions/{uuid}
GET /api/v3/creative-agent/projects/{project_id}/job-submissions/{uuid}
GET /api/lab/rare-style-explorer/submissions/{uuid}
```

V1 image jobs still accept legacy custom `idempotency_key` values in the body. Use `GET /v1/sessions/{session_id}/image-submissions/{key}` for a plain key. For special keys, omit the final key segment and send the exact UTF-8 bytes as unpadded base64url in `X-Alchemy-Image-Key`. Preserve spaces and case. Never convert a legacy key into a UUID.

Use the same account, product and folder. Pick the matching line. `--resume` uses GET only. It may save recovered receipts and downloads locally. Polling runs about every 5 seconds with a 20-minute window. A polling timeout does not imply a failed task.

```sh
node run.mjs v1 --resume order-v1
node run.mjs v2 --resume order-v2
node run.mjs v3 --resume order-v3
node run.mjs lab --resume order-lab
```

Use the recovery steps below only for verified orders. If the owner is unknown, follow the legacy order checks in the next section first.

- In your app persist the order ID, origin, product, account, UUID v4 from `randomUUID()` and exact JSON string before each new operation. Use the `Idempotency-Key` header for the submissions above except V1 image jobs. Save receipts immediately. Reuse the same key and body across repeated clicks, restarts and timeouts. Changing content or folders may incur a new charge.
- V2 accepts an optional UUID v4 on `POST /api/v2/creative/runs`, `/api/v2/image/jobs`, `/api/v2/outputs/{output_id}/revisions` and the `/async` variants of runs and revisions. The direct and queued variants share the same account and key. Reusing it for a different operation, source or body returns 409. A receipt contains `run_id` for runs and revisions or `job_id` for image jobs. Poll the corresponding resource. Older clients can omit the header, but each POST can start a new paid task.
- `request.json` stores the original request information. If `receipt.json` is missing, V2 and Lab use `GET /api/v2/creative/submissions/{uuid}` or `GET /api/lab/rare-style-explorer/submissions/{uuid}`. One 404 cannot rule out an accepted task. Check the account and key, wait and look up the original again. Do not send with a new key.
- For V1 use the original session header key with `GET /v1/session-submissions/{uuid}`. With `image.json`, use its `session_id` and exact body `idempotency_key` with `GET /v1/sessions/{session_id}/image-submissions/{key}`, then follow the returned `job_id`. A session alone cannot confirm an image submission. If the image request is missing, the kit reports the session ID and stops.
- For legacy V1 keys containing spaces, punctuation, non-ASCII characters or more than 128 characters, use `GET /v1/sessions/{session_id}/image-submissions`. Set `X-Alchemy-Image-Key` to `Buffer.from(idempotency_key, "utf8").toString("base64url")`. Preserve case and surrounding spaces. Omit padding. The kit chooses the route automatically on `--resume`. Use UUID v4 for new tasks.
- If a V2 direct submission reports `pending_confirmation`, the receipt exists but execution is unconfirmed. Keep the key, request and ID for manual investigation. Stop polling. Do not resubmit or attempt payment.
- For passive V3 project inspection, use `GET /api/v3/creative-agent/projects/{project_id}?read_only=true`. Look up the original image key to identify the exact operation. Never substitute the latest job.
- For V3 keep `v3.json`, `v3.json.project` and `v3.json.job`. Use `projectKey` with `GET /api/v3/creative-agent/project-submissions/{uuid}` and `jobKey` with `GET /api/v3/creative-agent/projects/{project_id}/job-submissions/{uuid}`. The latter covers jobs submitted with `auto_generate`. If you know the project ID, start there. Follow only the returned `operation_id` or `job_id`. During recovery use `GET /api/v3/creative-agent/jobs/{job_id}?read_only=true` to read status without starting a pending job or expiring a running one. Ordinary polls retain automatic recovery.
- Use `--resume` on the original directory to recover and save missing receipts with GET only. Reopening a directory never submits another task. If the receipt is missing, check the account and original key and look up the task later. Older keyed projects without a creation digest allow lookup but reject replay with 409. After an upload interruption, check the asset ID in `upload.json` and its status. Never recreate a missing request automatically.
- For the standalone V3 copy, save as `v3.mjs`. Running it alone stays offline. The paid command is `node v3.mjs --generate task.json`. Read only with `node v3.mjs --resume task.json`. The default file is `alchemy-v3-task.json` next to the script. Keep the original name and do not mix standalone files with kit task directories.


### Recover older orders after rotating an API key

**Private, single-operator folders.** Run the new kit with `--resume` and the original folder. No previous API key is needed for the same account. If the owner is missing, the kit checks the original task ID and submission key, then stores `verified-owner.json` separately. Original requests and receipts stay unchanged. Protect the entire directory. Never accept a customer-supplied directory or path. Recovery with only a key and no receipt requires an already bound account.

**Shared services.** Alchemy verifies the API account. Your backend must verify the customer. Keep private CLI folders out of customer-facing routes. Check orders before recovery, progress reads, downloads or cache hits. Derive the session from server-side authentication. The browser supplies only the business order ID.

**Multi-customer example.** Keep the extracted kit together. Save this example as `service.mjs` beside it. Pass a private `DatabaseSync` instance from `node:sqlite` on Node.js 22.13+ to `orderService(db)`. For an existing database, supply your own `store` to `readOrder` and `downloadOrderOriginal`. The CLI continues to support Node.js 18+.

```js
import { sqliteOrders } from "./sqlite-orders.mjs";
import { readOrder, downloadOrderOriginal } from "./customer-orders.mjs";

export function orderService(db) {
  const store = sqliteOrders(db);
  return async function get(session, orderId, outputId) {
    const actor = { tenantId: session.tenantId, customerId: session.customerId };
    const opts = { actor, orderId, store, apiKey: process.env.ALCHEMY_API_KEY };
    if (outputId === undefined) return readOrder(opts);
    const file = await downloadOrderOriginal(opts, outputId);
    return file.data;
  };
}
```

1. Call `const get = orderService(db)` in an isolated database first. This creates an empty `alchemy_orders` table. Populate the fields below only from independent backend records. Never import a customer-supplied folder. Keep missing customer links and uniqueness conflicts unresolved. Never overwrite the existing claim.
2. Derive the session from server authentication. Call `await get(session, orderId)`. If nothing is delivered yet, check the same order later. Select an ID from the returned `outputIds`, then call `await get(session, orderId, outputIds[0])` for verified bytes. Never accept a download URL from a browser. The example rechecks the order before returning bytes. Your backend must also check the login is still valid.
3. Recovery without a task ID requires a previously bound account, independent customer evidence and the original submission key. Implement `ownersOfSubmission(row)` across tenants and `bindTask(scope, version, owner, link, operationId)` to fill an empty task ID and increment the version by one atomically. Concurrent lookups may converge only on an identical receipt. Never guess the owner or pick the latest task.
4. V2 uses `creative_run`, `revision_run` and `image_job` for ordinary runs, revisions and standalone images. The low-level `recoverV2Receipt(baseUrl, apiKey, task, kind)` returns either `run_id` or `job_id`. A saved V3 operation resolves only its own completed job. Leave unfinished operations pending. Lab treats `ses_lab_…` and `lab_…` as one session. All remote calls here use GET. Never resubmit or settle on an inconclusive lookup.

**Basic check when the task ID is known.** This lower-level function checks the association on the server.

```js
import { authorizeOrder } from "./ownership.mjs";

export async function openOrder(session, orderId, store) {
  const apiKey = process.env.ALCHEMY_API_KEY;
  const actor = { tenantId: session.tenantId, customerId: session.customerId };
  const link = await authorizeOrder({ apiKey, actor, orderId, store });
  return link;
}
```

Connect the three `store` methods to your backend.

- `load(scope)` reads the original order by authenticated tenant, customer and order. Return `tenantId`, `customerId`, `orderId` (nonempty strings), `version` (nonnegative integer), `origin` (`https://alchemy.aiself.vip`), `product` (`v1`, `v2`, `v3`, `lab`), `taskId`, `owner` (numeric account ID or null) and `submissionKey` (the original idempotency key). Include `parentId`, `operationId` and `kind` where applicable below. Never infer them from request input, the current API key or a fingerprint.
- `ownersOf({origin, product, taskId})` returns all original associations across tenants as an array of `tenantId`, `customerId`, `orderId` records. Normalize both Lab ID formats. Exactly one association must match the authenticated customer's order.
- `bindOwner(scope, version, owner, link)` rechecks uniqueness, version, tenant, customer, order and original task in one transaction. Set only a missing owner and increment the version. Return `true` only for one updated row. Changes to the original evidence or association must change the version. Enforce uniqueness or lock the mapping during the transaction. Never replace an existing owner.

For new orders, check `surfaces` and persist the customer relationship and `user_id` from `GET /api/access/capabilities` before submitting. An account can be recorded before the task exists. Run the read-only `authorizeOrder` check on every access, even if `owner` is set. During migration, verify the customer and the full set of receipts against independent original business records.

Keep the returned `origin`, `product`, `taskId` and `owner` on your backend. Read the task using the same verified credential and select images only from its delivered results. Use `originalCacheKey(link, outputId)` from the same module for cache reads and writes. The returned `cacheScope` separates tenants, customers, orders, versions, accounts and tasks. Rotating the key on the same account preserves it. Treat older unscoped entries as cache misses. After asynchronous reads, check the original authenticated session and `link.version` again before serving bytes. Withhold files and cached results on a conflict or failed verification.

A V1 key can only list V1 history owned by its account. V1 reserves project IDs `alchemy_lab_rare_style_explorer` and `alchemy_v2_bridge` and key prefixes `lab:` and `v2:`. Use `/api/lab/outputs/{output_id}/download` for Lab. Legacy V1-style Lab media links are read-only aliases for keys with both grants. Public legacy web records do not grant API access.

**Read-only ownership checks.** Each route requires the corresponding product scope. Send `task_id` and `proof=key`. Pass the original submission key in `X-Alchemy-Order-Key`. Keep it out of URLs and logs.

| GET path | Original evidence |
|---|---|
| `/v1/order-ownership` | Image job and session as `parent_id`. Encode the exact UTF-8 body key as unpadded base64url, preserving spaces and case. |
| `/api/v2/order-ownership` | Original UUID v4 and `kind`. Send the run ID for `creative_run` or `revision_run`, or the standalone job ID for `image_job`. |
| `/api/v3/creative-agent/order-ownership` | Job and project as `parent_id`. Use the job submission UUID v4. Include the original `operation_id` when available. A private receipt saved before job assignment may omit `task_id` only if the original project, operation ID and key agree and planning has completed. Never use the latest job. Shared services must verify that the resolved job maps to exactly one original order. |
| `/api/lab/order-ownership` | Exploration session and original UUID v4. Old `ses_lab_` aliases resolve to canonical `lab_` IDs. |

Only mark a stored order with `proof: "history"` if the backend holds a unique, trusted original association and there was never a key. Send `proof=history` without a key header. V1, V2 and Lab require originally unkeyed records. V2 supports old queue entries only. V3 requires the exact original operation ID, a server record confirming it was created without a key and exactly one completed operation for that job. Older records of unknown provenance can still be verified with the original key. Never downgrade after losing a key, a failed check or a timeout.

Require `verified: true` and an exact match for the product, proof and linked identifiers. A 404 means unverified and cannot rule out a submission. Missing permissions, unknown customers, conflicts or read failures must preserve the order for reconciliation. Do not serve cached files, download, reassign or resubmit.

### What recovers automatically

- The kit saves the request and key before submitting. If the acknowledgement is lost, it looks up that key with GET and follows only the original task. It never repeats the POST. Check business state and `diagnostic` even on HTTP 200. For example, `bridge_canvas_mismatch` is a delivery failure. Do not resend.
- GET requests for permissions, receipts, status, exports and downloads retry transient disconnects, timeouts and gateway errors up to eight times. Delays start at 0.25 seconds and double up to 8 seconds with up to 20% extra jitter. No new retry starts two minutes after that read began. Requests already in flight have their own timeouts. The client respects `Retry-After` and stops if it exceeds 30 seconds. Only a receipt 404 immediately after a lost acknowledgement is retried.
- Status polls are about five seconds apart. Direct and queued V2 tasks have a 30-minute polling window. Other products use 20 minutes. Stopping polling does not cancel a task. After a long outage, process restart or kit upgrade, run `node run.mjs v2 --resume order-v2` with the original product and directory. If no receipt appears, verify the original account, key and server records before considering any new order.
- There is no automatic resubmission on 401, 403, 409, 422, terminal task errors or paused settlement. Recovery only reads and downloads. It cannot upload, submit or authorize payment.
- The kit checks the entire set before downloading. It checks the session, job and outputs for V1, the run, completed jobs and outputs for V2, the project, operation, job and manifest for V3, and the session, variants and assets for Lab. Legacy responses may omit optional fields. Present identifiers must agree. On `invalid_schema` or `invalid_download_url`, keep the original folder and request ID, stop downloading and check the original receipt.

### Diagnose connect ETIMEDOUT

**The new Node kit enables automatic failover by default.** No routing variables are required. Both CLI commands and directly imported modules use an HTTPS pool for requests to `https://alchemy.aiself.vip`. Importing a module alone sends no requests. Older API and MCP clients can keep the same URL and key.

If your service uses multiple product modules, you can share a single pool at startup. Skip this step if you only import one module.

```js
import { useAlchemyKeepAlive } from "./v2.mjs";
const transport = await useAlchemyKeepAlive();
import { useAlchemyKeepAlive as useV1Lab } from "./v1-lab.mjs";
import { useAlchemyKeepAlive as useV3 } from "./v3.mjs";
await useV1Lab(transport);
await useV3(transport);
```

If the primary hits a network connection error or its handshake takes over 500 ms, the client tries the other route. Both share a 10-second connection budget and verify the official hostname and certificate. Only the winning connection sends the HTTP request. When the standby wins, new connections prefer it for 30 seconds, then prefer the primary again. The pool keeps connections separate by origin and retires idle sockets after at most 30 seconds.

**Failover only selects a connection before sending the request.** If the response is lost after submission, run `--resume` with the original directory. Do not resubmit or change the download URL.

Optional Node settings apply on restart. Set `ALCHEMY_INGRESS_IPS=dns` to keep the HTTPS pool and use DNS. Existing pairs of comma-separated IPv4 addresses still work, primary first. Set `ALCHEMY_TRANSPORT=fetch` to use your own fetch proxy. Node's environment proxy mode also keeps fetch. Leave certificate verification enabled.

With the built-in pool, temporarily set `ALCHEMY_NETWORK_TRACE=1` on the server. Run the read-only `node check.mjs --live` command or use `--resume` on your original directory. JSON timings on stderr include UTC, connection reuse, phase durations and status. They omit URLs, credentials and bodies. Turn tracing off afterwards. Errors can also include `error.diagnostic.network_phase` and `network_code`.

- `dns`, `tcp` and `tls` identify resolution, connection and handshake. For `connect ETIMEDOUT`, record the time and phase. A 502 from your forwarding service alone cannot establish that Alchemy rejected a request.
- `headers` means the client was waiting for response headers. `body` means headers arrived. Look up uncertain submissions by their original key. Download interruptions only require fetching the same original.
- Persist requests and receipts. Let the UI poll your order ID. After a browser disconnect or worker exit, resume reads from the original directory on your server. A single long-running browser request can exceed your own gateway timeout.

### Verify and save originals

The kit checks originals from V1, V2, V3 and Lab automatically, with no extra dependencies. The server decodes the image and returns the original file unchanged. For a custom client, request the full original with the same account key. Require HTTP 200, a complete response and both headers below. Check the file bytes after HTTP decompression. Decoded pixels, Base64 and re-encoded images have different hashes.

API keys enable verification automatically for PNG, JPEG and WebP. The kit also sends `X-Alchemy-Verify-Original: 1` explicitly. If either header is missing or incorrect, discard the incomplete file and retry only the original download. Never regenerate or retry payment.

- `X-Alchemy-Original-Bytes` gives the file length in decimal bytes.
- `X-Alchemy-Original-SHA256` gives the SHA-256 digest in lowercase hexadecimal.

The kit writes a temporary file in the same directory and reads it back before publishing the final file. Use a local folder that supports hard links. For self-hosted installations, update the server before the kit. Older clients can still download by original task ID. The new kit stops if verification headers are missing.

### If a completed task fails to download

If an older kit reports `fetch failed` on a later download, extract the updated kit and keep the original task folder and receipts. From the new kit folder, run `node run.mjs v2 --resume "../old-kit/order-v2"`, replacing the quoted path with the location of the original order. This uses GET only. It cannot generate or charge again. Do not use `--generate` with a new folder.

Download errors have `error.diagnostic.stage` set to `download`. Identify the original task and image with `task_id` and `output_id`. When available, check `http_status`, `request_id`, `content_type`, received `bytes` and `retry_after_seconds`. Some fields may be absent if the connection failed.

| Error | What to do |
| --- | --- |
| `invalid_download_url`, `download_redirect`, `v2_download_redirect` | Verify the API origin, product route and V2's `direct=true`. Keep redirects disabled. |
| `network_error`, `timeout`, `body_interrupted` | Check connectivity, proxy timeouts and interrupted transfers. Retry only the original download. |
| `empty_response`, `html_response`, `invalid_image` | Check for login pages, gateway errors, response type and file length. Never save an error page as an image. |
| `original_image_invalid`, `original_integrity_failed` | The server could not decode the original or verification failed. Keep the receipt and use `--resume` on the original task. Report the request ID if it persists. |
| `original_verification_missing` | Check the server version and confirm your proxy forwards both verification headers. |
| `file_conflict`, `file_write_failed` | Identical files are reused. Back up and move aside any conflicting file. Check available disk space and write permissions before resuming. |

## Show useful errors

To switch languages locally, look up the field's `type` in `x-alchemy-field-errors` in the included OpenAPI file. Choose `zh-CN` or `en` and append any numeric bound, including zero. Use `x-alchemy-errors` for the overall error code. Keep nested paths such as `body.metadata.requested_image_count` intact.

Each entry in `diagnostic.fields[]` has a `path`, a `type` and a localized `reason`. Numeric, length and count constraints can also include a numeric `limit`. This is the validation bound. For example, `body.count` with `greater_than_equal` and `limit = 1` means the image count must be at least 1. A `greater_than` rule requires a value strictly above the bound. Zero is valid. Use `reason` on older servers that omit `limit`. The Open Platform's local analyzer can copy a sanitized summary. Never send credentials, raw requests or full responses.

If a V2 status check returns `Failed to fetch`, keep the `run_id` and show “Connection lost. Checking the existing task.” Retry `GET /api/v2/creative/runs/{run_id}?view=compact` on your server with the original key. The kit's `waitV2Task(baseUrl, apiKey, runId)` retries reads after brief interruptions. If the connection stays down, keep the ID for a later status check. Never resend the generation request automatically.

HTTP 200 confirms the lookup succeeded. If `status` is `failed`, stop polling and show `diagnostic.message`, `diagnostic.code` and the task ID. The kit exposes these details on `error.diagnostic`. For older responses, check the failed child job's `error.detail.state`. The code `bridge_canvas_mismatch` means the returned image had the wrong aspect ratio and was withheld. Do not generate a replacement automatically.

Display `error.message` as plain text. Use `error.diagnostic` for product, stage, HTTP status, code, field paths and reasons, next action, hint and request ID. Localize using the code. HTTP 200 can still mean a failed or partial job. Keep available outputs in `error.result` private. A review flag alone does not mean generation failed.

- **401 or 403** — check the key, authorization header, product and resource owner.
- **400, 413 or 422** — inspect `fields`, types, limits, asset readiness and the UUID format.
- **404 or 409** — check the original resource or receipt and compare the saved key and body.
- **429 or 503** — respect the wait interval and look up the original task.
- **502, 504, timeout, interrupted or invalid responses** — distinguish a failed read from an uncertain submission. Recover first. Check the content type, received bytes, proxy limits and timeouts.
- **check_settlement or check_account** — check the existing bill, delivery and balance. Never regenerate automatically.

Report the product, time zone, route pattern, error code, original task ID and `X-Request-ID` if present. A client timeout may have no request ID. A request ID is for support and cannot replace an idempotency key. Never share credentials, raw responses, source assets or complete task files.


## Images saved and settlement paused

On `billing_finalization_paused`, keep the receipt and delivered files. Stop automatic polling, even for V2 `failed` or V3 `generated`. The example also reads native fields when a large response has no diagnostic. A pending V3 payment without `resume_required: true` is still processing. Wait before exporting.

1. Check the original account and balance. Use GET on `settlement.status_path`. The example exposes this as `error.diagnostic.settlement`. The kit prints the paths. `--resume` only reads the original order.
2. Only after the user confirms the original payment, send **one** authenticated POST with no body to the verified `resume_path` on the same Alchemy origin. This can charge the original order. Never create a new generation. V1 and V3 use the original job. V2 uses its image job with `?settlement_only=true`. For Lab, pass the confirmed child's `?job_id=` exactly once. Only a single-image session may omit it. A multi-image session always requires it, even for the last image. On 409, check the original session again. Never transfer approval to another image.
3. After a timeout, 409 or success, check the original GET or use `--resume` on the same directory. Do not repeat the POST automatically. If the target cannot be verified, keep the receipt and contact support.


## V3 delivery checks

Keep the project receipt, operation ID and job ID together. Read the exact planning operation. If its ID is missing in a legacy response, verify the project, operation and job through the original job submission key. The example checks every output and download path on the authenticated job export before downloading the first image. Older exports may supply the output ID through the canonical download path. An empty list or a conflicting ID stops delivery. Keep the original files and use `--resume` after checking the task.

For manual inspection, append `?include_review=true` to the original job's `/export` GET. Keep `manifest.review_items` separate from formal `manifest.generated_assets`. The kit downloads formal results only.

## Recover an existing task and diagnose errors

The [public OpenAPI 3.1 specification](ALCHEMY_OPENAPI.json) ships with the kit. Use `Authorization: Bearer YOUR_API_KEY` only on your server. Read `GET /api/access/capabilities` and check `operations` for the methods and paths available to this key. The specification covers all products eligible for delegation. Administrative operations are excluded.

Before sending, save the product, account, original body, a separate key for each operation and the resulting receipts. Create one UUID v4 with `crypto.randomUUID()` per new operation. For an intentional retry of the same operation, reuse the original key and unchanged body. V1 image keys go in the body. Other supported operations use the `Idempotency-Key` header. Never blindly replay a write without idempotency support.

| Product | Look up a missing receipt using GET | Follow the original binding using GET |
| --- | --- | --- |
| V1 | Use the session key at `/v1/session-submissions/{key}`. Use the original session and the image body's `idempotency_key` at `/v1/sessions/{session_id}/image-submissions/{key}`. | Read `/v1/image/jobs/{job_id}?read_only=true`. Keep legacy image keys unchanged. |
| V2 | Use the submission key at `/api/v2/creative/submissions/{submission_id}`. | Follow a `run_id` to `/api/v2/creative/runs/{run_id}?view=compact` or a `job_id` to `/api/v2/image/jobs/{job_id}`. Never interchange them. |
| V3 | Prefix paths with `/api/v3/creative-agent`. Use the project key at `/project-submissions/{key}`. Use the generation key at `/projects/{project_id}/job-submissions/{key}`. | Check `/projects/{project_id}/planning-operations/{operation_id}`, then `/jobs/{job_id}?read_only=true`. Only follow the bound job. This asynchronous receipt applies to active templates with `auto_generate`. |
| Lab | Use the submission key at `/api/lab/rare-style-explorer/submissions/{submission_id}`. | Save `session.id` and read `/api/lab/rare-style-explorer/sessions/{session_id}`. Keep delivered variants on partial success. |

- Sign in with the original account on [Open Platform](https://alchemy.aiself.vip/open-platform#developer) to look up a task without entering an API key. A session or project receipt alone does not identify an image job. Use an existing job ID if the submission key is missing. Never guess from the latest result.
- Run `--resume` with the original directory for reads and downloads only. Independent workers can still finish and settle authorized work. Ordinary V1 job reads can reconcile progress. A normal V3 job or full project read may wake the original authorized handoff after planning. Use the passive queries above for inspection. Never poll by calling `generate`.
- On 429, timeout, interrupted responses or 5xx, check the original task. Wait for `Retry-After` or `diagnostic.retry_after_seconds`. Otherwise increase the interval, stop at a deadline and keep the receipt. A 404 does not rule out acceptance. Stop on 409 or a mismatched ID. Check account and access on 401 or 403, and `fields` on 422. For paused settlement, verify the original target and ask the user before finalizing payment. Use `settlement_only=true` for settlement-only V2 recovery.
- Check task state even on HTTP success. Use `diagnostic.code`, `stage`, `action` and `fields`. Request English diagnostics with `Accept-Language: en` or set `ALCHEMY_LANGUAGE=en` for the kit. For support, copy only the sanitized summary with the request ID. Keep keys, payloads, prompts, download links and full receipts private.
