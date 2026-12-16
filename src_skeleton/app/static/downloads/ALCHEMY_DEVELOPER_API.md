# Alchemy 二开 API 接入与错误排查

使用 [Alchemy 账户密钥](https://alchemy.aiself.vip/api-access) 接入自有网站、服务或自动化脚本。无需安装 MCP。[在线示例](https://alchemy.aiself.vip/api-access#developer-guide) 和 [下载示例包](https://github.com/meta-xucong/alchemy-media-agent/raw/refs/heads/main/src_skeleton/app/static/downloads/alchemy-developer-kit.zip) 使用同一套请求代码。

## 解压后从这里开始

1. 安装 Node.js 18 或更高版本。进入解压目录，运行 `node check.mjs`。本地模拟提交后断线并找回原任务，无需密钥或联网。
2. 在服务端设置环境变量 `ALCHEMY_API_KEY` 后运行 `node check.mjs --live`。只读查询当前密钥可用的产品，不会创建项目或提交生图。
3. 按产品选示例。`v2.mjs` 导出创建、提交、找回和查询函数，`v1-lab.mjs` 导出 V1 和 Lab 函数。直接执行这两个模块不会发请求。先参考 `check.mjs` 中的离线流程，在应用里持久化任务后再接入提交函数。
4. `v3.mjs` 演示项目式生图。仅在确定要付费生成时执行 `node v3.mjs --generate`。保留任务文件和回执，重启后沿用原文件。网页密钥弹窗中复制的 V3 脚本没有命令行保护，首次运行会真实生图。

## 先验证权限

在自己的服务端保存环境变量 `ALCHEMY_API_KEY`。不要放进浏览器代码、App 安装包、通用日志、截图或 URL。发往同源 HTTPS 接口的请求只使用一个 `Authorization: Bearer <API_KEY>`。无需浏览器 Cookie。不要把用户提供的任意地址作为带密钥的下载地址。

```http
GET /api/access/capabilities
Authorization: Bearer YOUR_API_KEY
```

按 `surfaces` 判断当前密钥实际可用的产品。保留 `user_id` 用于核对恢复任务时是否仍为原账户。API 和 MCP 名录不扩大密钥权限。工作台临时票据仅可读指定目录。密钥不继承后台管理权限，登录、配置、资源同步和队列管理不属于二开接口。密钥请求次数包含查询，不能用来推算生图数或账单。

## 提交前必须保存什么

应用先持久化本地业务编号、服务地址、账户、产品、每一步的请求编号和原始 JSON 字符串。新操作使用一次 `crypto.randomUUID()` 或 Node.js `randomUUID()`，重试原操作须复用原键和原请求体。不要每次点击都创建新 UUID。服务接受后立即保存返回的任务编号。以下按官网示例使用支持幂等的入口。

| 产品 | 首次提交 | 已有编号时如何继续 |
| --- | --- | --- |
| V1 | `POST /v1/sessions` 用请求头 `Idempotency-Key`。再向 `POST /v1/image/jobs` 发送原 `session_id` 和另一个存入 JSON 的 `idempotency_key` | 用生图结果的 `id` 查询 `GET /v1/image/jobs/{id}` |
| V2 | `POST /api/v2/creative/runs/async`，请求头 `Idempotency-Key`，手选案例用 `template_case_id` | `GET /api/v2/creative/runs/{run_id}?view=compact` |
| V3 | `POST /api/v3/creative-agent/projects` 和 `POST /api/v3/creative-agent/projects/{project_id}/jobs` 分别使用自己的 `Idempotency-Key` | 只跟踪本次 `metadata.current_operation.operation_id` 对应的 `GET /api/v3/creative-agent/projects/{project_id}/planning-operations/{operation_id}`。拿到 `job_id` 后查询 `GET /api/v3/creative-agent/jobs/{job_id}`，交付后读取同路径下的 `/export` |
| Lab | `POST /api/lab/rare-style-explorer/sessions` 使用请求头 `Idempotency-Key` | `GET /api/lab/rare-style-explorer/sessions/{session.id}` |

上传素材应来自同一产品和同一账户。请先完成上传和确认，检查状态为 `ready`。看到 `body.assets[1].asset_id` 或 `body.reference_assets[1].asset_id`，表示第 2 张素材有问题。历史上传记录缺少归属时，密钥无法使用它。已有回执仍按原编号查询。

V2 任务的 `generation_jobs[].outputs[].url` 是交付地址。规划阶段没有图片属于正常状态。完整提示词和执行记录按需查询 `?view=full`。轮询只传一次 view，不要反复拉取完整响应。V3 示例在首次提交前保存任务文件，另存已确认的项目和任务回执。中断后保留这些文件并使用原账户。不要用项目中最后一个任务代替自己的提交。

### 提交后断线

1. 有回执先按上表查询。V2 异步任务可以用 `GET /api/v2/creative/submissions/{原UUID}` 找回 `run_id`。Lab 用 `GET /api/lab/rare-style-explorer/submissions/{原UUID}` 找回 `session.id`。这两项回执查询不创建任务。
2. 一次 404 不证明原任务没入队。核对账户、服务地址、原提交编号，等待后再查询。轮询应设置截止时间，并遵守 `Retry-After`。查询中断只恢复原任务。
3. 仍无法确认时，只有在明确支持幂等、保存了原始键和原请求体的提交入口，才可按相同账户和完全相同的参数恢复。其他入口请人工核对历史。不要自动调用生成、恢复结算、取消或切换产品。409 先核实旧记录，改动需求属于新任务。
4. 用户修改文案、素材或数量时，明确告知将产生新任务。确认后才使用新编号。

## 如何展示具体错误

每次使用密钥请求可从 `X-Request-ID` 记录本次排查编号。它不用于幂等。先检查 HTTP 状态和响应体，再检查任务结果。官方示例用 `error.message` 供纯文本展示，用 `error.diagnostic` 读取详情。HTTP 200 也可能代表任务失败、暂停或部分完成，已有结果保留在 `error.result`。切勿将完整对象直接打印给终端用户。

以下为示意响应中的诊断部分，原有 `detail` 或任务字段仍在各自位置。

```json
{
  "diagnostic": {
    "product": "v2", "stage": "validation", "http_status": 422,
    "code": "request_validation_error", "message": "请求字段校验失败。",
    "fields": [{"path":"body.assets[0].note","type":"string_too_long","reason":"最多字符数 80"}],
    "action": "fix_request", "hint": "核对接口文档和请求参数，修正后再操作。",
    "request_id": "example"
  }
}
```

直接提示出错步骤、原因、字段和下一步。在可展开的详情里显示产品、HTTP 状态、错误码、请求编号、已知任务编号和等待秒数。应用可以按 `code` 做本地化。不要把消息当 HTML 渲染。示意字段和数字不代表所有产品的限制。

| 看到的情况 | 下一步 |
| --- | --- |
| 401、403 / check_access | 核对 Bearer、密钥有效期、产品授权、路径和方法。资源权限问题使用原账户。 |
| 400、413、422 / fix_request | 检查字段类型、长度、枚举、素材大小和幂等键格式。V2 手选模板走 creative/runs/async。 |
| 404 / check_resource | 核对账号、产品、资源编号和模板是否有效。 |
| 409 / check_original | 比对首次保存的键和请求体，勿换键重发。 |
| 429、503 | 遵守 Retry-After，先查原任务。 |
| 502、504、timeout、network_error | 区分提交与查询。提交是否成功尚不明确，先找回执。 |
| empty_response、html_response、body_interrupted、invalid_json | 核对网关、超时和体积限制。保留 Content-Type、实际读取字节数、状态码和请求编号，不显示原始响应。 |
| invalid_schema | 收到 JSON 但缺少预期字段，确认接口、版本及轻量视图，并核对原任务。 |
| check_settlement、check_account | 核对原账单和余额，区分部分交付和结算等待。只处理原任务，勿重新生图。 |
| retry_read | 等待后只重复原查询，使用原任务编号。 |

如果故障发生在外部网关、客户端网络或代理层，可能没有服务端诊断和请求编号。示例会报告本地能够确认的事实。旧服务、超大成功响应、图片和事件流可能不含 diagnostic，客户端仍需按原字段检查任务及输出。审核待确认不等于原图生成失败。反馈问题时提供产品、时间和时区、路径模板、请求编号、任务编号及错误码，不要发送密钥、完整请求或私有素材。
