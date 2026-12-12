# Alchemy API MCP setup for Codex

The standalone package connects Codex to Alchemy through a local STDIO MCP server. It uses the Python 3.10+ standard library and can run directly from the extracted folder.

Your Alchemy API key determines which tools are available across V1, V2, V3, and Alchemy Lab.

## Set up with Codex

1. Open [Alchemy MCP setup](https://alchemy.aiself.vip/mcp-download), select English if needed, and choose **Copy Codex setup instructions**. Paste them into a Codex chat. You can also copy the instructions from **API & MCP** when you create a key.
2. Codex can read this guide, download and extract the [ZIP package](https://alchemy.aiself.vip/static/downloads/alchemy-api-mcp-v1.zip), and configure the local STDIO server `alchemy_api`.
3. Sign in to [Alchemy API & MCP](https://alchemy.aiself.vip/api-access) and create an API key. Alchemy shows the full key once. Enter it in your local Codex MCP settings.
4. Save the settings and open a new Codex chat. Ask Codex to run `alchemy_list_capabilities` to verify access. This check is read-only.

## Manual setup

1. [Download the ZIP](https://alchemy.aiself.vip/static/downloads/alchemy-api-mcp-v1.zip) and extract it into a permanent folder. The working directory should directly contain the `alchemy_api_mcp` folder. For a self-hosted deployment, use its setup page and download URL.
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

In V2, search the case library by ID, name, subject, or layout. **Load more** continues the same search. **Structured templates** shows layouts and replaceable elements. Both sources can carry your selection, aspect ratio, and image count into your chat draft.

With the workbench beside the chat, choose **Add to Codex draft** to put your V1, V2, or Lab selection in the unsent draft. If the draft is unavailable in fullscreen, return to the side-by-side view and try again. In the browser workbench, copy the draft and paste it into the chat.

For V3, select a project to include its name in a continuation draft or choose **New project** to include the current generation settings. The project is created when you explicitly ask Codex to generate.

Codex submits a generation request with `alchemy_generate_workbench` after you ask it to generate. If the receipt is lost, keep the same selection ID, request, and reference assets. Use `alchemy_get_workbench_run` to check the original task. For V3, also supply the project ID from the receipt.

When the task finishes, use `alchemy_read_workbench_image` with `both` to retrieve the preview and original and show available review results. Setting `ALCHEMY_WORKBENCH_OUTPUT_DIR` to an existing, writable absolute path saves original images to that folder and attaches them to the chat.

## Billing and keys

- Alchemy handles account ownership, permissions, reviews, storage, and billing.
- Read-only checks do not create image tasks. Generation can change account data and is billed under your existing account rules.
- If a write times out and the result is uncertain, check for the existing project or task before resubmitting.
- Revoke keys you no longer use from Alchemy's **API & MCP** page.
