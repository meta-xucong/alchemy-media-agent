# Alchemy API MCP setup for Codex

The standalone package connects Codex to Alchemy through a local STDIO MCP server. It uses the Python 3.10+ standard library and can run directly from the extracted folder.

Your Alchemy API key determines which tools are available across V1, V2, V3, and Alchemy Lab.

## Set up with Codex

1. Open [Alchemy MCP setup](https://alchemy.aiself.vip/mcp-download), select English if needed, and choose **Copy Codex setup instructions**. Paste them into a Codex chat. You can also copy the instructions from **Open Platform** when you create a key.
2. Codex can read this guide, download and extract the [ZIP package](https://alchemy.aiself.vip/static/downloads/alchemy-api-mcp-v1.zip?v=1.1.14), and configure the local STDIO server `alchemy_api`.
3. Sign in to [Alchemy API keys](https://alchemy.aiself.vip/api-access) and create an API key. Alchemy shows the full key once. Enter it in your local Codex MCP settings.
4. Save the settings and open a new Codex chat. Ask Codex to run `alchemy_list_capabilities` to verify access. This check is read-only.

## Manual setup

1. [Download the ZIP](https://alchemy.aiself.vip/static/downloads/alchemy-api-mcp-v1.zip?v=1.1.14) and extract it into a permanent folder. The working directory should directly contain the `alchemy_api_mcp` folder. For a self-hosted deployment, use its setup page and download URL.
2. Add a local STDIO server named `alchemy_api` in Codex settings, or add the following to the active `~/.codex/config.toml`. Set `cwd` to the absolute path to the extracted folder.

```toml
[mcp_servers.alchemy_api]
command = "py"
args = ["-3", "-m", "alchemy_api_mcp.server"]
cwd = 'C:\Users\YOUR_USERNAME\AlchemyMCP'

[mcp_servers.alchemy_api.env]
ALCHEMY_PRODUCT_API_BASE_URL = "https://alchemy.aiself.vip"
ALCHEMY_PRODUCT_SESSION_TOKEN = "YOUR_ALCHEMY_API_KEY"
```

On Windows, use `py -3 --version` to check your Python version. If you supply the full path to `python.exe`, remove `-3` from `args`. On macOS and Linux, use `python3` and start `args` with `-m`.

3. Enter your API key exactly as Alchemy issued it, without the `Bearer ` prefix. If you self-host Alchemy, set `ALCHEMY_PRODUCT_API_BASE_URL` to that site's address.
4. Save the settings and reopen Codex. To check that the CLI recognizes the server, run `codex mcp list`. In a Codex chat, run `alchemy_list_capabilities` to verify your key and service URL.

If Python cannot import `alchemy_api_mcp`, check that `cwd` points to the folder that directly contains it. If the access check returns HTTP 401, verify that your key is active and that the service URL matches the site where you created it.

See the [Codex MCP configuration reference](https://learn.chatgpt.com/docs/extend/mcp?surface=cli) for the complete list of settings.

## Image workbench

Ask Codex to open the Alchemy image workbench. The panel shows the versions your key can access and loads cases, styles, and eligible V3 projects. You can also open the one-time browser link from `alchemy_open_workbench`.

In V2, search either **Case library** or **Structured templates** by ID, Chinese or English title, subject, or layout. **Load more** continues the same search. Both tabs carry your selection, aspect ratio, and image count into your chat draft.

The read-only tool `alchemy_v2_search_cases` searches the original library by default. Set `library="structured"` to search structured templates such as `#529`, or `library="all"` to search both catalogs. Keep the same query, library, and facet when passing `next_cursor` as the next `cursor`. Use the original `case_id` for selection.

In Explore, describe the design or open Visual filters. Exact matches and related designs appear separately. Choose Similar on any case or use Image search. The workbench sends a resized copy to Alchemy for this search only. It stays separate from generation inputs. Expand “Other templates using the first image” to select a specific template by ID when several share that sample.

Try `{"library":"all","query_text":"face cream ad in soft light","related_limit":6}` or `{"library":"all","similar_case_id":"case_structured_144"}`. The `related_cases` list contains suggested and similar designs, excluded from the exact count. For image searches, `first_match_variants` lists other templates using the first result’s sample.

With the workbench beside the chat, choose **Add to Codex draft** to put your V1, V2, or Lab selection in the unsent draft. If the draft is unavailable in fullscreen, return to the side-by-side view and try again. In the browser workbench, copy the draft and paste it into the chat.

For V3, select a project to include its name in a continuation draft or choose **New project** to include the current generation settings. The project is created when you explicitly ask Codex to generate.

Codex submits a generation request with `alchemy_generate_workbench` after you ask it to generate. If the receipt is lost, keep the same selection ID, request, and reference assets. Use `alchemy_get_workbench_run` to check the original task. For V3, also supply the project ID from the receipt.

If you lost a workbench receipt before you got a run ID, call `alchemy_get_workbench_run` with `product` and the original `selection_id`. Include `project_id` when continuing an existing V3 project. Once recovered, poll with `run_id` instead of `selection_id`. Older clients still support lookup by run ID. If a legacy client sent no key, check history. A single 404 does not prove the submission failed. Do not resubmit.

When the task finishes, use `alchemy_read_workbench_image` with `both` to retrieve the preview and original and show available review results. Setting `ALCHEMY_WORKBENCH_OUTPUT_DIR` to an existing, writable absolute path saves original images to that folder and attaches them to the chat.

## Upgrading an existing installation

Keep your service name, API key, and output folder. Extract the new ZIP into a new folder, change the existing `alchemy_api` server's `cwd` to the folder containing `alchemy_api_mcp`, and restart Codex. Keep a single server entry. Check `alchemy_list_capabilities` and open the workbench to verify the presets without generating images. Previously saved selections and ID lists still work. Update the local package to use the new fields. For self-hosted installations, update the server first.

## References and aspect ratios

Try telling Codex “Use image one as the menu. Keep every item paired with its original price. Use only the colors from image two and ignore its text. Use portrait 3:4.” Upload only authorized images selected by the user. Use the upload tool for the selected product. Include the returned IDs and each image's purpose in the same order when submitting. Uploading an image does not attach it to the next task.

| Product | Workbench argument | Standalone tool |
| --- | --- | --- |
| V1 | `asset_ids` or `asset_intents` | `alchemy_v1_create_image_job` accepts both forms. Each intent can include `asset_id`, `role`, `notes`, and `preservation` |
| V2 | `asset_ids` or `assets` | Use `alchemy_v2_create_creative_run` for templates, source copy, or combining references. With assets it queues a run. Use `alchemy_v2_create_image_job` only for an already composed prompt |
| V3 | `asset_ids` | The project tool still accepts `uploaded_asset_ids`. Keep the project ID for polling |
| Lab | `lab_reference_assets` | Use `reference_assets` with `alchemy_lab_create_session`. Each item requires `asset_id` and can include `role`, `notes`, and `constraint_strength` |

For V3, call `alchemy_upload_asset` with just `file_path` to let Alchemy determine the reference role. For an explicit role, choose a value in the tool's `role.enum`, such as `product_reference` or `style_reference`. Avoid `general` and `auto`. If you get `v3_upload_role_invalid`, fix the upload arguments. No asset or generation was created.

Starting with 1.1.12, the MCP accepts compressed task and receipt responses for V1, V2, V3 and Lab. After a transient disconnect, incomplete transfer or temporary gateway outage, it may repeat the same read-only lookup once on a fresh connection within the original timeout. This mechanism never resends generation, resume or cancellation requests. V3 still requests compact status first.

If the lookup still fails, check `read_failure` and `read_attempts`, then repeat the lookup with the original identifiers. For V3, use `alchemy_get_generation` with the original `job_id`, or `alchemy_get_workbench_run` with the original `project_id` and `run_id`. If you have only the submission receipt, recover it with the original `selection_id`. On older clients, repeat only the lookup after a read timeout. Do not resubmit.

Pass the Lab history item's `session_id` directly to `alchemy_lab_get_session` or use it as `run_id` for `alchemy_get_workbench_run`. The server accepts saved `ses_lab_…` identifiers and returns the canonical `lab_…` identifier. If an older workbench reports an ID mismatch, refresh the history list and use the session ID it returns.

For support, record `read_stage` and the `request_id` if present. If the transfer stopped during the body, compare `received_bytes` and `expected_bytes` when available. Wait for `retry_after_seconds` before another lookup when provided. Keep keys and image contents private.

For a new V2 composition or template fill, supply only the references. For an edit, pass the top-level `edit_source_asset_id` to `alchemy_generate_workbench` or `alchemy_v2_create_creative_run`. Use the ready original chosen by the user from this request's list. If the choice is unclear, ask. Never infer the original from list order or automatically resubmit after validation fails.

Pass just one reference list per request. This V2 example shows only the asset arguments. Replace both IDs with the IDs from the upload step.

```json
{
  "assets": [
    {"asset_id": "menu_id", "role": "subject_reference", "reference_mode": "extract_content", "notes": "Keep each item and its price"},
    {"asset_id": "poster_id", "role": "style_reference", "reference_mode": "style_only", "notes": "Use only the palette"}
  ]
}
```

All four workbench products support 1:1, 2:3, 3:2, 3:4, 4:3, 4:5, 5:4, 9:16, and 16:9. Presets preserve native resolution. For exact pixels, specify the required dimensions and omit conflicting aspect settings.

## Receipts, polling, and reviews

- Submit each new task once. Save its selection, references, complete request, and receipt. For standalone Lab sessions, V2 creative runs and V2 image jobs you can generate and save a UUID v4 as `selection_id` before submitting. Each ID belongs to one unchanged request.
- For standalone V1 and V3 tools, generate and save a separate UUID v4 as `selection_id` before each write. Calls without a key still work. If both the key and the receipt are missing, check history manually. Never substitute the latest task or automatically submit again.
- For `alchemy_v1_create_session`, pass its key as `session_selection_id` alone to `alchemy_v1_get_image_job` to recover the session. For `alchemy_v1_create_image_job` and `alchemy_v1_revise_image`, pass `session_id` and the image operation's `selection_id`. Revisions can also use `source_job_id` and the revision key. Once you have a `job_id`, pass it alone.
- For `alchemy_create_project`, use `alchemy_get_generation` with just the project creation key as `selection_id`. For `alchemy_create_generation`, use the original `project_id` and image `selection_id`. Keep the returned `operation_id` during planning. Once available, pass `job_id` alone for a read-only snapshot.
- Direct V2 calls can return an ID while work continues. The updated MCP checks the original status and looks up a lost receipt by the saved `selection_id`. For longer runs, poll `alchemy_v2_get_creative_run` with the original `run_id`, or `alchemy_v2_get_image_job` with the original `job_id` for low-level jobs. Older clients can use the same read tools. Never invoke another creation tool to check progress.
- If a V2 direct submission reports `pending_confirmation`, stop polling and keep the original ID for manual verification. Do not resubmit or retry payment.
- For V2 calls, keep the `selection_id` returned on success or timeout. Check the original `run_id` or `job_id` first. With an old client that sent no key, check history manually before another paid submission.
- Lab saves the task before preparing references. A `queued` receipt can have empty styles and outputs. If the receipt is lost, use `alchemy_lab_get_session` with only `selection_id` to look it up without submitting. If you already have a `session_id`, pass only that ID. Even if the receipt has not appeared yet, keep the key and avoid resubmitting.
- Poll only the returned `run_id`. V2 workbench polling uses a compact view. Use `alchemy_v2_get_creative_run` for full review details and intermediate results. Never start another image job to fetch results. Check history after an uncertain direct submission.
- Completion and review are separate. A missing `review` or a `skipped` status means the verdict is unknown. V1 and Lab report recognizable source fields and values under `checks.source_copy` when available. Images flagged for review remain downloadable.

## Billing and keys

Starting with 1.1.13, ask Codex to check your Alchemy account balance. The `alchemy_get_balance` tool accepts `{}` and returns only the API key owner's current `balance` in the units shown on the account page. All four products share the wallet. The query is free and never generates images. If the query fails, retry it later. A failed query does not mean the balance is zero.

### Optional backup connection (1.1.14 and later, off by default)

Most users can skip this step. Once the operator confirms both routes are active, set the local MCP environment variable `ALCHEMY_INGRESS_IPS` to the two IPv4 addresses supplied by the operator, separated by a comma, primary first. Restart MCP. Keep `https://alchemy.aiself.vip` as the service URL and leave certificate verification enabled. Remove the variable and restart to restore the default.

On new connections, only TLS handshakes can overlap. Only one socket with a verified certificate receives the HTTP request. If a keyed submission loses its receipt, the client attempts a read-only lookup. If the outcome remains unknown, keep the original selection and project or session IDs for lookup. Never submit again with a new key. Existing clients and self-hosted services can keep their current URLs.

- Alchemy handles account ownership, permissions, reviews, storage, and billing.
- Read-only checks do not create image tasks. Generation can change account data and is billed under your existing account rules.
- If a write times out and the result is uncertain, check for the existing project or task before resubmitting.
- Revoke keys you no longer use from Alchemy's **Open Platform** page.


## Paused payments

When `polling_paused` is true, stop polling even if `terminal` is false. Keep the original IDs and any delivered images. Check the account and confirm the original settlement in Alchemy. A payment requires explicit user consent. Never submit another generation or automatically call a payment endpoint. After confirmation, read the same task again.


## Looking up older V3 images

Call `alchemy_get_workbench_run` with the original project ID and the operation ID as `run_id`. The workbench reads the exact job export, including images outside the latest 60. Treat `needs_review: true` as a separate review item. A missing manifest or conflicting identity stops delivery. Keep the original receipt and verify that job before trying another read. Never substitute the project's latest image.

## Verify original downloads

The server decodes originals for V1, V2, V3 and Lab. MCP checks `X-Alchemy-Original-Bytes` and `X-Alchemy-Original-SHA256` before returning an attachment. Previews do not require these headers. For self-hosted installations, update the server first and ensure the proxy forwards both headers.

If you set `ALCHEMY_WORKBENCH_OUTPUT_DIR`, use a local folder that supports hard links. MCP reads back the temporary file before saving. It reuses identical files and stops if a different file already has the same name. Keep the existing file and choose another folder in that case. After fixing any verification, storage or write error, retry only `alchemy_read_workbench_image` with the same `product`, `output_id` and `rendition=original`. Do not generate again.
