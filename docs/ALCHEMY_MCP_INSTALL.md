# Alchemy API MCP 安装指南（Codex）

独立安装包通过 Codex 本地 STDIO MCP 连接 Alchemy。它使用 Python 3.10 或更高版本的标准库，解压后即可使用。

工具范围由账户的 API 密钥决定，涵盖 V1、V2、V3 和 Alchemy Lab。

## 让 Codex 帮你安装

1. 打开 [Alchemy MCP 下载与安装](https://alchemy.aiself.vip/mcp-download)，点击「复制给 Codex 安装」，粘贴到 Codex 会话。账户的「API 与 MCP」中新建密钥时也有这个按钮。
2. Codex 可以打开安装指南和 [主站 ZIP](https://alchemy.aiself.vip/static/downloads/alchemy-api-mcp-v1.zip)，解压并配置本机 STDIO 服务 `alchemy_api`。
3. 登录 [Alchemy API 与 MCP](https://alchemy.aiself.vip/api-access)，创建并保存一把 API 密钥。完整密钥只显示一次，请将它填在 Codex 的本机 MCP 设置内。
4. 保存配置并重新打开 Codex 会话。请 Codex 调用 `alchemy_list_capabilities` 查看账户权限。这个调用只查询信息。

## 手动安装

1. 从 [Alchemy 主站下载 ZIP](https://alchemy.aiself.vip/static/downloads/alchemy-api-mcp-v1.zip)，解压到固定用户目录。工作目录应当直接包含 `alchemy_api_mcp` 文件夹。若是自建站，使用该站的安装页和下载地址。
2. 在 Codex 设置中添加名为 `alchemy_api` 的本机 STDIO 服务，或编辑实际生效的 `~/.codex/config.toml`。把以下内容加入现有配置，在 `cwd` 填写解压后的绝对路径。

```toml
[mcp_servers.alchemy_api]
command = "py"
args = ["-3", "-m", "alchemy_api_mcp.server"]
cwd = 'C:\Users\你的用户名\AlchemyMCP'

[mcp_servers.alchemy_api.env]
ALCHEMY_PRODUCT_API_BASE_URL = "https://alchemy.aiself.vip"
ALCHEMY_PRODUCT_SESSION_TOKEN = "在本机填入你的 Alchemy API 密钥"
```

在 Windows 上可运行 `py -3 --version` 检查解释器。如果使用 `python.exe` 的完整路径，将 `command` 改成该路径，并从 `args` 中移除 `-3`。在 macOS 和 Linux 上可使用 `python3`，参数同样从 `-m` 开始。

3. 将 API 密钥原样填入 `ALCHEMY_PRODUCT_SESSION_TOKEN`，省略 `Bearer ` 前缀。自建 Alchemy 时，将 `ALCHEMY_PRODUCT_API_BASE_URL` 填成实际的站点地址。
4. 保存并重新打开 Codex。CLI 可用 `codex mcp list` 检查是否已登记，再在会话中调用 `alchemy_list_capabilities` 验证密钥与服务地址。

如果 Python 启动时提示找不到 `alchemy_api_mcp`，检查 `cwd` 指向解压后的那一层目录。如果权限查询收到 HTTP 401，检查密钥是否过期或已停用，以及站点地址是否与密钥的创建站点一致。

Codex 的配置字段见 [OpenAI 官方 MCP 配置说明](https://learn.chatgpt.com/docs/extend/mcp?surface=cli)。

## Codex 生图工作台

在 Codex 会话里说「打开 Alchemy 生图工作台」。面板根据 API Key 权限显示 V1、V2、V3 和 LAB，直接读取案例、风格和可续做的 V3 基础项目。普通浏览器可用 `alchemy_open_workbench` 返回的一次性链接进入同一工作台。

V2 可在「案例库」按 ID、名称、主体或版式搜索 EvolinkAI 案例，点击「加载更多」继续看同一查询的结果。也可打开平级的「结构化模板」，查看版式示意和可替换内容。两边的选型都能随画幅和张数带到当前会话草稿。

工作台与当前会话并排使用。V1、V2 和 LAB 选好参数后点「带到 Codex」，参数会追加到当前会话的未发送草稿。全屏时如果无法写入草稿，切回并排后再次点击。使用网页备用入口时，点「复制 Codex 草稿」再粘贴到会话。用户在会话里明确提出生成后，Codex 使用 `alchemy_generate_workbench` 提交。回执丢失时沿用同一个选型 ID、需求和引用素材。

V3 中选择已有项目后，点「继续所选项目 · 带到 Codex」会在草稿中写明项目名称。点「新建项目 · 带到 Codex」会带入当前生成设置，项目由正式生成指令创建。网页备用入口的两个按钮会复制对应草稿。

Codex 使用 `alchemy_get_workbench_run` 查询同一任务。V3 要同时传回执里的项目 ID。任务完成后用 `alchemy_read_workbench_image` 的 `both` 取预览和原图附件，并展示可用的审核结果。若在 MCP 中把 `ALCHEMY_WORKBENCH_OUTPUT_DIR` 配为已存在且可写的本机绝对目录，原图会原样保存并附入会话。

## 费用与密钥

- MCP 调用 Alchemy 已有认证 API；账户归属、权限、审核、存储和计费仍由 Alchemy 服务端处理。
- 查询类工具不会创建生图任务。生成等写操作可能修改账户数据；生图会按账户原有规则计费。
- 写操作超时且结果不确定时，先查询已有项目或任务，不要直接重复提交。
- 不再使用时，可在 Alchemy 的 API 与 MCP 页面停用密钥。
