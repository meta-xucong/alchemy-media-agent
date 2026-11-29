# Alchemy API MCP 安装指南（Codex）

此独立安装包通过 Codex 本地 STDIO MCP 连接 Alchemy 已有的认证 API。运行需要 Python 3.10+，只使用 Python 标准库；无需下载或安装完整 Alchemy 项目，也不需要额外安装 Python 包。

工具包含 V3 产品 API，以及由当前 API 密钥授权的 V1、V2 和 Alchemy Lab API。此包不包含原有本地 Native ImageGen 规划与 handoff 工具。

## 安装步骤

1. 下载并解压 `alchemy-api-mcp-v1.zip` 到固定目录，例如 Windows 的 `%USERPROFILE%\AlchemyMCP`。
2. 登录 Alchemy，打开 `https://alchemy.aiself.vip/api-access` 创建 API 密钥。密钥只显示一次，请妥善保存。默认永久有效，也可以在创建时选择有限期限。
3. 在 Codex 中打开 **Settings → MCP Servers → Add server**，添加本地 STDIO 服务：
   - **Command**：Python 可执行文件。Windows 可填 `py`（若 Codex 找不到它，请填写 `python.exe` 的完整路径）；macOS/Linux 可填 `python3` 或完整路径。
   - **Arguments**：分别添加 `-m`、`alchemy_api_mcp.server`。
   - **Working directory**：解压目录，也就是其中包含 `alchemy_api_mcp` 文件夹的目录。
4. 在 MCP 服务的环境变量中添加：
   - `ALCHEMY_PRODUCT_API_BASE_URL` = `https://alchemy.aiself.vip`
   - `ALCHEMY_PRODUCT_SESSION_TOKEN` = 你的 Alchemy API 密钥

   值中不要加 `Bearer ` 前缀。不要把密钥放进对话或工具参数；只保存在本机 MCP 配置中。
5. 保存配置并重启 Codex。确认工具列表出现 `alchemy_list_capabilities`，调用它可查看此密钥能使用的 API 范围。

连接自建 Alchemy 服务时，将服务地址改成该服务的 origin。

## Codex 选图工作台

在 Codex 会话里说「打开 Alchemy 选图工作台」。支持写入草稿的桌面客户端会显示工作台面板。面板用已配置的 API Key 读取 V2 和 LAB 目录，无需再登录。普通浏览器可用 `alchemy_open_workbench` 返回的一次性链接查看同一目录。

在 Codex 当前会话打开「Alchemy 选图工作台」，与会话并排使用。选好 V2 案例或 LAB 风格，设定画幅和张数后点「带到 Codex」，选型会追加到当前会话的未发送草稿。全屏时如果无法写入草稿，点击右上角「退出全屏视图」，切回并排后再次点击「带到 Codex」。你可以在输入框里补写需求，再决定是否发送。在普通浏览器里可以复制选型到 Codex。只有明确提出生成时，Codex 才会通过 `alchemy_generate_workbench` 提交。同一个选型 ID 重试找回原任务。

Codex 使用 `alchemy_get_workbench_run` 查询同一任务，完成后用 `alchemy_read_workbench_image` 的 `both` 一次取得预览和原图附件。若在 MCP 中把 `ALCHEMY_WORKBENCH_OUTPUT_DIR` 配为已存在且可写的本机绝对目录，原图会原样保存并附入会话。

## 费用与密钥

- MCP 调用 Alchemy 已有认证 API；账户归属、权限、审核、存储和计费仍由 Alchemy 服务端处理。
- 查询类工具不会创建生图任务。生成等写操作可能修改账户数据；生图会按账户原有规则计费。
- 写操作超时且结果不确定时，先查询已有项目或任务，不要直接重复提交。
- 不再使用时，可在 Alchemy 的 API 与 MCP 页面停用密钥。
