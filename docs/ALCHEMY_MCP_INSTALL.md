# Alchemy API MCP 安装指南（Codex）

独立安装包通过 Codex 本地 STDIO MCP 连接 Alchemy。它使用 Python 3.10 或更高版本的标准库，解压后即可使用。

工具范围由账户的 API 密钥决定，涵盖 V1、V2、V3 和 Alchemy Lab。

## 让 Codex 帮你安装

1. 打开 [Alchemy MCP 下载与安装](https://alchemy.aiself.vip/mcp-download)，点击「复制给 Codex 安装」，粘贴到 Codex 会话。账户的「开放平台」中新建密钥时也有这个按钮。
2. Codex 可以打开安装指南和 [主站 ZIP](https://alchemy.aiself.vip/static/downloads/alchemy-api-mcp-v1.zip?v=1.1.14)，解压并配置本机 STDIO 服务 `alchemy_api`。
3. 登录 [Alchemy API 密钥](https://alchemy.aiself.vip/api-access)，创建并保存一把 API 密钥。完整密钥只显示一次，请将它填在 Codex 的本机 MCP 设置内。
4. 保存配置并重新打开 Codex 会话。请 Codex 调用 `alchemy_list_capabilities` 查看账户权限。这个调用只查询信息。

## 手动安装

1. 从 [Alchemy 主站下载 ZIP](https://alchemy.aiself.vip/static/downloads/alchemy-api-mcp-v1.zip?v=1.1.14)，解压到固定用户目录。工作目录应当直接包含 `alchemy_api_mcp` 文件夹。若是自建站，使用该站的安装页和下载地址。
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

V2 的「案例库」和「结构化模板」都能按编号、中英文名称、主体或版式搜索。点击「加载更多」继续查看同一查询。两边选中的案例都能随画幅和张数带到当前会话草稿。

在对话中调用只读工具 `alchemy_v2_search_cases` 时，省略 `library` 仍只搜普通案例。用 `library="structured"` 搜结构化模板，例如 `#529`，用 `library="all"` 同时查两个库。翻页时保留原来的查询、范围和分类，将 `next_cursor` 作为下一次的 `cursor`。选用时保留原始 `case_id`。

在「综合搜索」描述画面或点开「筛选设计特征」。精确匹配和相关参考分开显示。点击「找相似」查找相近的案例。也可以点「以图搜图」，工作台会把缩小后的图片发送到 Alchemy 搜索接口，仅用于本次检索，不会加入生图素材。如果第一张样图对应多个模板，展开「首张样图的其他模板」即可按编号选用。

直接调用工具时可用 `{"library":"all","query_text":"柔光面霜广告","related_limit":6}`，或用 `{"library":"all","similar_case_id":"case_structured_144"}`。相关参考与相似设计在 `related_cases` 中，不计入精确结果总数。以图搜图时，`first_match_variants` 列出首项的同图模板。

工作台与当前会话并排使用。V1、V2 和 LAB 选好参数后点「带到 Codex」，参数会追加到当前会话的未发送草稿。全屏时如果无法写入草稿，切回并排后再次点击。使用网页备用入口时，点「复制 Codex 草稿」再粘贴到会话。用户在会话里明确提出生成后，Codex 使用 `alchemy_generate_workbench` 提交。回执丢失时沿用同一个选型 ID、需求和引用素材。

V3 中选择已有项目后，点「继续所选项目 · 带到 Codex」会在草稿中写明项目名称。点「新建项目 · 带到 Codex」会带入当前生成设置，项目由正式生成指令创建。网页备用入口的两个按钮会复制对应草稿。

Codex 使用 `alchemy_get_workbench_run` 查询同一任务。V3 要同时传回执里的项目 ID。任务完成后用 `alchemy_read_workbench_image` 的 `both` 取预览和原图附件，并展示可用的审核结果。若在 MCP 中把 `ALCHEMY_WORKBENCH_OUTPUT_DIR` 配为已存在且可写的本机绝对目录，原图会原样保存并附入会话。

如果工作台提交后断线，尚未拿到任务编号，可用 `alchemy_get_workbench_run`，传 `product` 和原 `selection_id`。续做 V3 已有项目时同时传原 `project_id`。找回编号后改用 `run_id` 查询，两个键不要同时传。旧客户端仍可按任务编号查询。旧版若没有发送键，请先核对历史。一次 404 不能证明提交失败，请勿重发。

## 已有安装如何升级

已有的服务名、密钥和输出目录可以继续使用。将新版 ZIP 解压到新目录，把现有 `alchemy_api` 的 `cwd` 指向包含 `alchemy_api_mcp` 的目录，然后重启 Codex。只保留一个同名服务。用 `alchemy_list_capabilities` 验证连接，打开工作台即可检查画幅选项，无需提交生图。旧版的素材编号列表和已保存的选型仍可使用。新参数需要更新本机安装包，自建站请先更新服务端。

## 参考图与画幅

例如，可以在会话中告诉 Codex「图一是菜单，保留每个品名、价格和对应关系。图二只参考配色，不使用它的文字。竖版 3:4。」只上传用户指定且有权使用的图片。先用所选版本的上传工具取得可用的素材编号，再按原顺序将素材和用途一起提交。上传本身不会自动关联到下一次生图。

| 版本 | 工作台参数 | 独立工具 |
| --- | --- | --- |
| V1 | `asset_ids` 或 `asset_intents` | `alchemy_v1_create_image_job` 也支持这两种写法。每张图可填 `asset_id`、`role`、`notes` 和 `preservation` |
| V2 | `asset_ids` 或 `assets` | 模板、原文保留和多图融合用 `alchemy_v2_create_creative_run`。带素材时返回异步任务编号。只有已编排好的提示词才用 `alchemy_v2_create_image_job` 直接提交 |
| V3 | `asset_ids` | 沿用项目工具的 `uploaded_asset_ids`，查询时保留项目编号 |
| Lab | `lab_reference_assets` | `alchemy_lab_create_session` 使用 `reference_assets`，每项含 `asset_id`，可加 `role`、`notes` 和 `constraint_strength` |

V3 上传用 `alchemy_upload_asset`。通常只传 `file_path`，省略 `role` 让系统判断用途。明确指定时，从工具的 `role.enum` 中选择，例如 `product_reference` 或 `style_reference`。`general` 和 `auto` 都不是角色。收到 `v3_upload_role_invalid` 时请修正上传参数，此时没有创建素材或提交生图。

从 1.1.12 起，V1、V2、V3 和 Lab 的原任务和回执查询支持压缩传输。遇到短暂断线、响应截断或网关暂时不可用时，MCP 会在原超时预算内换连接，最多再读同一条只读地址一次。该机制不重发生成、续跑或取消请求。V3 仍优先读取精简状态。

若查询仍失败，查看 `read_failure` 和 `read_attempts`，用原编号重复原查询。V3 可用原 `job_id` 调用 `alchemy_get_generation`，或用原 `project_id` 和 `run_id` 调用 `alchemy_get_workbench_run`。只有提交凭据时用原来的 `selection_id` 找回。旧版客户端若提示读取超时，也请只查询原任务，不要重提交。

Lab 历史列表的 `session_id` 可直接用于 `alchemy_lab_get_session`，也可以作为 `alchemy_get_workbench_run` 的 `run_id`。服务端仍接受保存过的 `ses_lab_…`，统一返回 `lab_…`。旧版工作台若提示编号不匹配，重新读取历史列表，使用返回的会话编号。

排查时记录 `read_stage` 和可用的 `request_id`。若在接收正文时中断，可对比 `received_bytes` 和 `expected_bytes`。有 `retry_after_seconds` 时请等够指定秒数再查。无需分享密钥或图片内容。

V2 新作或模板填充只需提供参考图。若用户要直接修改某张已有图片，请在 `alchemy_generate_workbench` 或 `alchemy_v2_create_creative_run` 的顶层传 `edit_source_asset_id`，指向本次素材列表里用户指定的就绪原图。不要按顺序猜测，选择不明时先询问。收到原图校验错误后停止，不自动重提。

一次只用一种素材列表。V2 的两图示例只展示素材参数，请换成实际上传编号。

```json
{
  "assets": [
    {"asset_id": "menu_id", "role": "subject_reference", "reference_mode": "extract_content", "notes": "逐项保留品名和价格"},
    {"asset_id": "poster_id", "role": "style_reference", "reference_mode": "style_only", "notes": "只参考配色"}
  ]
}
```

四个入口的工作台均支持 1:1、2:3、3:2、3:4、4:3、4:5、5:4、9:16、16:9。画幅预设保留原生分辨率。需要精确像素时请明确说明尺寸，避免同时提交冲突的画幅和像素值。

## 回执、查询与审核

- 每个新任务只提交一次。保存完整选型、引用素材、原请求及回执。独立 Lab 会话、V2 创意任务和 V2 直出图片任务可以在首次提交前生成并保存 UUID v4 作为 `selection_id`。同一个键只对应相同的完整请求。
- 独立调用 V1、V3 的旧工具时，也请在写入前为每个操作分别生成并保存 UUID v4，传入 `selection_id`。旧用法仍可不传键。没有原键或原编号时只核对历史，不能拿最新一条代替，也不要自动重发。
- V1 用 `alchemy_v1_create_session` 建会话。丢失回执时给 `alchemy_v1_get_image_job` 单独传 `session_selection_id` 查会话。调用 `alchemy_v1_create_image_job` 或 `alchemy_v1_revise_image` 后，传原会话 `session_id` 和本次生图的 `selection_id` 找回。改图还可传 `source_job_id` 和改图键。拿到任务编号后只传 `job_id`。
- V3 用 `alchemy_create_project` 建项目，再用 `alchemy_create_generation` 生图。给 `alchemy_get_generation` 单独传建项目的 `selection_id` 查项目编号，传原 `project_id` 和生图的 `selection_id` 查原操作。还在规划时保留 `operation_id`。有 `job_id` 后按该编号只读查询。
- V2 直连可能先返回任务编号。新版 MCP 会自动读取原任务状态，提交回包丢失时按原 `selection_id` 查询回执。长任务继续使用 `alchemy_v2_get_creative_run` 查询原 `run_id`，底层图片任务使用 `alchemy_v2_get_image_job` 查询原 `job_id`。旧版也可以直接用这两个查询工具。不要重复调用创建工具。
- V2 直连若返回 `pending_confirmation`，请停止轮询并保留原编号，联系管理员核对。不要另开任务或尝试扣款。
- V2 成功或超时时请保存返回的 `selection_id`。有 `run_id` 或 `job_id` 时先查原任务。旧客户端如果没带键，断线后先人工核对历史记录，避免再次付费。
- Lab 先保存任务再准备素材。刚收到的 `queued` 回执可能还没有图片或风格列表。回执丢失时，用 `alchemy_lab_get_session` 单独传 `selection_id` 只读找回。已有 `session_id` 时只传它。暂时查不到也不要换键或再提交。
- 拿到 `run_id` 后只查询这个任务。V2 工作台轮询默认使用轻量结果，完整审核和过程详情用 `alchemy_v2_get_creative_run` 读取。不要再调创建图片任务的工具。独立直出接口超时后也应先核对历史记录。
- 任务完成和审核通过分别判断。每张图的 `review` 为空或为 `skipped` 时，审核结论未知。V1 和 Lab 的 `checks.source_copy` 仅核对可识别的原文字段和数值。需要复核的成图仍可下载。

## 费用与密钥

从 1.1.13 起，可直接说「查询我的 Alchemy 账户余额」。使用 API 密钥调用 `alchemy_get_balance`，参数为 `{}`。只返回该密钥所属账户的当前余额 `balance`，单位与网页一致。四个产品共用同一余额，查询不会生图或扣费。查询失败时请稍后重查，不能按余额为零处理。

### 备用连接（1.1.14 起，默认关闭）

通常无需配置。仅在管理员确认两条入口已启用后，在 MCP 的本机环境变量中将 `ALCHEMY_INGRESS_IPS` 设为管理员提供的两个 IPv4 地址，主线在前，以英文逗号分隔。重启 MCP。服务地址保持 `https://alchemy.aiself.vip`，不要填写 IP 或关闭证书校验。删除变量并重启即可恢复默认连接。

建立新连接时只比较 TLS 握手，只有通过主站证书校验的一条连接会发送请求。带原键的提交如果丢失回执，会尝试只读找回原任务。无法确认时保留原选择编号和项目或会话编号，按对应工具查询，勿换键重新提交。旧版和自建服务可继续使用已有地址。

- MCP 调用 Alchemy 已有认证 API。账户归属、权限、审核、存储和计费仍由 Alchemy 服务端处理。
- 查询类工具不会创建生图任务。生成等写操作可能修改账户数据，生图会按账户原有规则计费。
- 写操作超时且结果不确定时，先查询已有项目或任务，不要直接重复提交。
- 不再使用时，可在 Alchemy 的「开放平台」页面停用密钥。


## 结算暂停

当 `polling_paused` 为真时，即使 `terminal` 为假也停止自动轮询。保留原任务编号和已交付图片，核对余额。请用户在 Alchemy 内确认继续原任务结算，确认后再查同一任务。禁止自动调用扣费接口或另建生图任务。


## 找回 V3 旧图

用原项目编号和原规划操作编号查询 `alchemy_get_workbench_run`，其中 `run_id` 填规划操作编号。工作台按这次任务读取清单，超过最近 60 项的图片也能找回。带 `needs_review: true` 的图片单独提示待复核。清单缺失或编号冲突时停止交付，保留回执并核对原任务，不取项目最新图代替。

## 原图下载校验

V1、V2、V3 和 Lab 的原图由主站解码检查，MCP 核对响应头 `X-Alchemy-Original-Bytes` 和 `X-Alchemy-Original-SHA256` 后才返回附件。预览不需要这两个响应头。自建服务请先升级主站并确保代理保留这两个响应头。

若设置了 `ALCHEMY_WORKBENCH_OUTPUT_DIR`，使用支持硬链接的本地目录。MCP 先回读校验临时文件，内容相同的已有文件可复用。遇到同名不同内容的文件会停止保存，请保留原文件并另选目录。校验失败、空间不足或写入中断时，修复后只用原来的 `product` 和 `output_id` 调用 `alchemy_read_workbench_image`，设置 `rendition=original`。不要再提交生图。
