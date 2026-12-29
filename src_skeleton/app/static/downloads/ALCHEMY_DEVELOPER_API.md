# Alchemy 二开接入指南

从[开放平台](https://alchemy.aiself.vip/open-platform#developer)下载[最新版二次开发资料包](https://alchemy.aiself.vip/downloads/alchemy-developer-kit.zip)。只需 Node.js 18 或更高版本，无需 MCP、浏览器登录态或 npm 依赖。[网页示例](https://alchemy.aiself.vip/api-access#developer-guide)和资料包使用同一套请求函数。

程序可从 `GET /api/access/capabilities` 读取 `developer_kit`、`developer_guide`、`developer_guide_en` 和 `openapi`。在主站使用返回的完整路径，保留版本参数。下载这些公开文件无需携带密钥。

## 1. 从零开始，先离线验证

解压到新目录，保留所有文件。在包含 `run.mjs` 的目录打开终端。Windows 可在文件夹内右键选择“在终端中打开”。macOS 或 Linux 可输入 `cd ` 后拖入文件夹再按回车。运行 `node -v`，版本至少为 v18。找不到 node 时先安装 [Node.js](https://nodejs.org/)，再重新打开终端。

逐行执行，或者只选要接入的产品。这组命令无需密钥，即使已配置密钥也不会联网、提交真实任务或扣费。

```sh
node check.mjs
node run.mjs v1
node run.mjs v2
node run.mjs v3
node run.mjs lab
```

看到 `Offline OK` 就通过了。第一行模拟 V2 提交超时后找回原任务。其他四行用模拟响应走完上传、确认、提交、恢复、查询和原图下载。测试文件会被清除，不会留下真实图片。`Cannot find module` 通常表示目录不对或解压不完整。只做本地验证可以在此停止。

**付费保护**　本版资料包和网页复制的 V3 脚本只有显式传入 `--generate` 才允许提交付费任务。请替换旧版复制脚本，旧脚本可能直接提交。直接运行 `v1-lab.mjs`、`v2.mjs`、`v3.mjs` 只显示提示。自行集成时，提交函数会发真实请求，务必只在用户确认费用后调用。

## 2. 联网只读检查，先确认账户和编号

登录[密钥管理](https://alchemy.aiself.vip/api-access)，创建或复用有目标产品权限的密钥。新密钥只完整展示一次。只在自己的服务端或可信终端设置，别放进前端、安装包、日志、URL 或聊天。以下命令二选一，执行后粘贴原始密钥并按回车，输入时不会显示字符。不要加 `Bearer `。

Windows · PowerShell

```powershell
$env:ALCHEMY_API_KEY = [System.Net.NetworkCredential]::new("", (Read-Host "Alchemy API key" -AsSecureString)).Password
```

macOS / Linux · Bash / zsh

```sh
read -rs ALCHEMY_API_KEY && export ALCHEMY_API_KEY
```

在**同一个终端**运行第一行。其余两行按需使用，均不提交生图。

```sh
node check.mjs --live
node run.mjs v2 --list "coffee"
node run.mjs lab --list
```

- 看到 `Read only · enabled products:` 和相应的产品名即可。`node check.mjs --live v2` 还会检查 V2 权限。缺少产品时核对密钥权限、有效期和账户。关闭终端可清除本次设置。
- V2 用 `POST /api/v2/prompt-cases/search` 只搜索案例，取 `cases[].case_id`。可更换或省略搜索词。示例最多列出 120 条。自行分页时保持查询条件，将 `next_cursor` 传入 `cursor`，直到 `has_more` 为 false。
- Lab 用 `GET /api/lab/rare-style-explorer/styles`，选可用的 `styles[].id`。可在 `--list` 后加关键词。两个目录均取首列的编号，找不到时换词或去掉筛选。

服务地址为 `https://alchemy.aiself.vip`。请求只带一个 `Authorization: Bearer YOUR_API_KEY`。`GET /api/access/capabilities` 返回的 `surfaces` 决定可用产品，`user_id` 用于核验任务归属。密钥无管理权限。请求计数包含查询，不能据此推算扣费。

### 在 V2 选模板页面显示中文

在服务端请求 `POST /api/v2/prompt-cases/search?lang=zh-CN`。翻页和找相似也带上这个查询参数。请求体保持原样，密钥只放在服务端。省略参数时返回原始字段。

用 `display.title`、`display.summary`、`display.tags`、`display.category` 分别显示标题、灰色简介、标签和分类。原始 `summary` 可能包含提示词或 JSON。筛选时显示 `label`，传原始 `value`。选模板仍使用 `case_id`。

将资料包里的 `v2-cards.zh-CN.mjs` 复制到前端项目，传入原始案例对象。它优先使用接口的中文展示字段，也能离线处理旧接口和缓存的卡片，无需密钥或翻译服务。

```js
import { v2CaseCard } from "./v2-cards.zh-CN.mjs";

// item 是 cases、related_cases 或 first_match_variants 中的一项
export function renderCard(item, titleEl, summaryEl, tagsEl) {
  const { title, summary, tags } = v2CaseCard(item);
  titleEl.textContent = title;
  summaryEl.textContent = summary;
  tagsEl.textContent = tags.slice(0, 2).join(" · ");
  return item.case_id;
}
```

`GET /api/v2/templates`、`/api/v2/templates/page`、`/api/v2/structured-templates` 和 `/api/v2/prompt-cases/{case_id}` 也支持同一参数。分别读取 `templates[]`、`items[]`、`groups[].cases[]` 和详情对象。`/api/v2/templates/index` 提供中文筛选标签。尚无中文简介的新案例会显示分类说明。

### 查询当前余额

在设置好 `ALCHEMY_API_KEY` 的终端运行 `node check.mjs --balance`。也可在[开放平台的 API 板块](https://alchemy.aiself.vip/open-platform#api)选择「账户实时余额」，复制对应的 Bash 或 PowerShell 命令。

```sh
curl -sS "https://alchemy.aiself.vip/api/access/balance" -H "Authorization: Bearer $ALCHEMY_API_KEY"
```

`GET /api/access/balance` 无需参数、请求体或幂等键。V1、V2、V3、Lab 的有效密钥均可查询所属账户的共享钱包。查询只计入 API 请求次数，不生图、不扣费。

成功时只返回一个数字字段，例如 `{"balance":12.5}`，单位与网页账户余额一致。余额为零时返回 `{"balance":0}`。若 HTTP 请求失败或没有有效金额，请显示「余额暂不可用」，稍后仅重试本次查询。消费记录里的 `balance_after` 只表示当时的结算结果。

### 只读翻页查看 V1 和 Lab 历史

`GET /v1/image/history`、`GET /api/lab/history` 和 Lab 的兼容入口 `GET /api/lab/rare-style-explorer/history` 默认每页 50 条，`limit` 接受 1–1000，`offset` 从 0 开始。保持账号、产品和筛选条件不变，每次按**实际返回的条数**推进。旧服务请求 500 条可能只返回 200 条，下一页从 200 开始。不要用短页判断结束。达到 `total` 时结束，空页与总数不符时暂停并重新核对。

以下示例只适合在有权限的商户后台使用。只统计唯一图片，不打印作品或客户信息。每张图的 `id` 是图片编号，同一次任务可以有多张图。共享账号的历史列表不能证明某张图属于哪个客户，客户查单请用第 5 节的 `readOrder`。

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

查询 Lab 时把 `"v1"` 换成 `"lab"`。每次查询读取当时的历史快照。翻页期间若有新增或删除，请在列表稳定后从头核对。断线只重试同一页 GET，收到完整结果再推进。V2 和 V3 继续使用各自接口的分页方式。

## 3. 使用自己的参考图

示例支持一张 PNG、JPEG 或 WebP，示例限制为 8 MiB。将文件放在解压目录或使用带引号的路径。四个产品都可在新任务中加 `--image "./reference.png" --rights`。仅在确认拥有使用权时添加 `--rights`。上传发生在下方付费模式中，缺少授权、编号不一致或素材未就绪时都会停止。不要把本地路径、网页 URL 或其他账户、其他产品的编号直接填入生成参数。

| 产品 | 上传根路径 | 申请上传 | 生图请求中的引用 |
| --- | --- | --- | --- |
| V1 | `/v1/assets` | `POST /v1/assets/upload-url` | `asset_ids: [asset_id]` |
| V2 | `/api/v2/uploads` | POST 根路径 | `assets: [asset_id]` 或下方对象数组 |
| V3 | `/api/v3/creative-agent/uploads` | POST 根路径 | 项目和任务均传 `uploaded_asset_ids: [asset_id]` |
| Lab | `/api/lab/uploads` | POST 根路径 | `reference_mode: "guided"` 与 `reference_assets: [{asset_id,role}]` |

1. 先用 `filename`、`mime_type`、`size_bytes` 和 `role` 申请，V1 改用 `declared_role`。V1 和 Lab 还传 `consent: {user_confirmed_rights: true}`。保存响应的 `asset_id`。核对 `upload_url` 指向本站当前产品、同一编号的 `/content`。地址为空或不匹配时停止，检查文件类型、大小和授权。
2. 在根路径后接 `/{asset_id}`。向其 `/content` 执行 PUT，JSON 包含 `content_base64` 和 `mime_type`，不带 data URL 前缀。确认 `stored`。
3. 向同一素材的 `/complete` POST `{}`，再 GET 该素材。确认两次都为 `ready` 且编号一致。V1 记录中读取 `id`，其余读取 `asset_id`。实现见 `run.mjs` 的 `upload`。

V2 的 `assets` 可传字符串编号，也可按[公开规范](ALCHEMY_OPENAPI.json)传对象。`--mode` 默认 `preserve`，提取菜单明细用 `extract_content`，只参考风格用 `style_only`，替换槽位用 `replace_slot`。素材说明字段是复数 `notes`。

```json
{"assets":[{"asset_id":"READY_ASSET_ID","role":"subject_reference","reference_mode":"extract_content","notes":"Keep each item and its price"}]}
```

### V2 多图参考与原图编辑

生成新构图或填充模板时，把参考图放在 `assets`，按图说明用途。即使需要保留原图的内容，也可以省略 `edit_source_asset_id`。手选模板继续控制构图。

修改某张已有图片时，将该图也放入 `assets`，并把它的就绪编号写入顶层 `edit_source_asset_id`。例如 `{"assets":["BASE_ID","REFERENCE_ID"],"edit_source_asset_id":"BASE_ID"}`。顺序不会自动指定底图。`mode_hint: "revision"` 也需要明确原图。

即使 HTTP 为 200 或 202，也要检查任务状态。若 `status` 为 `failed`，读取 `diagnostic.code` 或 `failure_code`。`v2_edit_source_required` 表示未指定编辑原图，`v2_edit_source_unavailable` 表示所选原图不可用，`v2_reference_unavailable` 表示参考素材不可用。若返回 `v2_reference_not_bound`，请保留原任务编号并联系支持。以上校验均在生图前停止。不要自动重发，修改请求体后须由用户确认新任务并生成新键。

## 4. 四个接入示例，仅在确认付费后使用

**以下每条都是独立的付费示例，不要批量执行。** 新任务目录必须尚不存在，父目录须可写。只选一个产品，先替换路径和编号。一个业务订单对应一个目录，已存在时停止，先按第 5 节查原任务。示例按一张提交，费用以实际账户规则为准。

### 数量、画幅和计费确认

先向用户显示产品、张数和画幅，确认后才执行一条付费命令。资料包默认一张、自动画幅。只在新任务的命令末尾加 `--count 1 --aspect-ratio 3:4`。不要把参数加到 `--resume`。画幅可选 `1:1`、`2:3`、`3:2`、`3:4`、`4:3`、`4:5`、`5:4`、`9:16`、`16:9`。这些是画幅预设，符合比例的原图不必是某个固定像素值。

| 产品 | 资料包张数 | 单张竖版 3:4 的请求片段 |
| --- | --- | --- |
| V1 | 1 至 10 | `{"count":1,"size":"1152x1536","size_mode":"aspect"}` |
| V2 | 1 至 8 | `{"output":{"count":1,"aspect_ratio":"3:4"}}` |
| V3 | 1 至 4 | 在 `metadata` 和 `auto_generate.metadata` 中均使用 `{"require_real_images":true,"requested_image_count":1,"requested_image_size":"1152x1536"}` |
| Lab | 单风格 1 至 4 | `{"images_per_style":1,"target_count":1,"aspect_ratio":"3:4"}` |

请按接口选择数量字段。V1 的图片任务使用顶层 `count`，通过消息生成时使用 `target: "image"` 和 `preferences.count`。Lab 使用 `target_count` 和 `images_per_style`。把其他产品的数量字段直接复制过来可能收到 422，不能依赖服务器猜测或改写数量。

V1 生图消息不要把张数写入 `preferences.target_count` 或 `preferences.output.count`。V3 使用 `metadata.requested_image_count`。如需指定画幅，在规划和生成阶段使用一致的尺寸。若还传入 `auto_generate.image_options.size` 或单独生成时的 `image_options.size`，它也必须与规划一致。`3:4` 和 `1152x1536` 可以一起使用。两个明确像素尺寸必须相同。冲突会返回 422，请核对报错字段，勿自动重提。

以上只展示关键字段。Lab 多风格 API 的总量上限为 12，每种风格最多 4 张。V2 创作至少要给提示词、模板或素材中的一项。创作和修改都把数量和画幅放在 `output` 里，底层图片任务使用 `prompt_plan.provider_parameters`。不要写成顶层 `aspect_ratio` 或 `output.ratio`。像素尺寸与画幅不能冲突。旧版 MCP 的像素预设继续可用。需要精确像素时，V1 用 `size_mode: "pixels"`，V2 用 `output.size`。

数量请传正整数。零、负数、布尔值、非整数和超出产品允许范围的数量会被拒绝。省略字段保留产品默认行为。旧版合法的整数字符串仍兼容。收到 422 时按 `diagnostic.fields[].path` 修正参数。先确认原任务未被受理，修改请求体后让用户重新确认并使用新键。

可以在解压目录内离线检查 V2 参数。以下代码只准备请求，不发送、不计费。

```mjs
import { prepareV2Task } from "./v2.mjs";
const task = prepareV2Task(null, "A coffee menu", [], {count: 1, aspectRatio: "3:4"});
console.log(JSON.parse(task.body).output);
```

### V1 · 单图

```text
node run.mjs v1 --generate order-v1 --prompt "A ceramic mug by a window"
```

应用可自定 `project_id`，示例用 `randomUUID()` 生成，不必先创建 V3 项目。用 `POST /v1/sessions` 的 `id` 作为 `session_id`，再 `POST /v1/image/jobs`。会话用请求头 `Idempotency-Key`，生图用 JSON 中独立的 `idempotency_key`。按生图返回的 `id` 查询 `GET /v1/image/jobs/{id}`，`ready` 后下载 `outputs[].url`。

**旧消息接口兼容说明**　`POST /v1/sessions/{session_id}/messages` 只有明确传入 `target="image"` 才能发起付费操作。省略 target 或传 auto、video、batch、revise 时只返回指引和空的 `job_ids`。原来依赖自动识别的应用应先确认用户同意付费，再明确选择 image。改图请用 `/v1/image/jobs/{job_id}/revise`。

生图时把每笔订单的 `idempotency_key` 放在 JSON 顶层，图片参数放在 `preferences` 中。与标准生图入口共用同一会话、提交键和请求内容。用 `job_ids[0]` 查询进度，HTTP 200 不代表交付完成。无键旧调用仍可用，相同内容可能复用已有任务。丢失回执先按第 5 节查原单，不要换入口重新提交。

### V2 · 模板加参考图

默认使用队列。若要直连，在下面的生成命令末尾加 `--direct`，两种方式选一种，只执行一次。资料包会先保存 UUID v4 和请求体，再提交。直连使用 `POST /api/v2/creative/runs`。收到 202 只代表已受理。程序会保存编号，自动查询进度并下载原图。进程关闭后，运行 `node run.mjs v2 --resume order-v2` 只读找回。

自行接入时，将已保存的任务传给 `await submitV2Task(baseUrl, apiKey, task, {direct: true})`，保存返回的 `run_id`，再执行 `await waitV2Task(baseUrl, apiKey, runId)`。回包丢失时，资料包用原键查询 `GET /api/v2/creative/submissions/{submission_id}`。有编号后只读原任务。改图同样使用 `run_id`，底层图片任务用 `job_id` 查询 `GET /api/v2/image/jobs/{job_id}`。旧客户端仍可接收快速返回的完整结果。未保存幂等键且遗失编号时无法自动找回，遇到 404 或 `pending_confirmation` 不要重新提交。

```text
node run.mjs v2 --generate order-v2 --prompt "Create a coffee menu with drink photos" --case CASE_ID --image "./menu.png" --rights --mode extract_content --notes "Keep all names and prices"
```

用第 2 节选出的案例替换 `CASE_ID`，准备有使用权的 `menu.png`。不指定模板时去掉 `--case CASE_ID`。所选模板控制版式，参考图提供内容。向 `POST /api/v2/creative/runs/async` 发送 `template_case_id` 和幂等请求头。保存 `run_id`，用 `GET /api/v2/creative/runs/{run_id}?view=compact` 轮询。`planning` 阶段没有图片是正常的。`completed` 后取 `generation_jobs[].outputs[].url`。需要完整提示词和执行记录时改用 `?view=full`。

**V2 原图由主站直出。** 资料包会自动下载。自行接入时，无论首次下载还是稍后下载，都使用 `GET /api/v2/outputs/{output_id}/download?direct=true`。只向原服务的 HTTPS 地址发送同一账户的 Bearer 密钥。不要跟随跳转、缓存临时签名链接或把密钥发给媒体域名。

已有 `run_id` 时，可在资料包旁另建一个 `.mjs` 文件，只读下载第一张原图到内存。将 `RUN_ID` 换成已保存的编号。要将全部原图保存到磁盘，使用第 5 节的 `--resume` 命令。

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

### V3 · 项目式生图

轮询已受理任务时，建议用 `GET /api/v3/creative-agent/jobs/{job_id}?read_only=true&view=compact`。它保留原任务编号、交付顺序、审核和待结算状态，不会启动或恢复生图。需要完整信息时只保留 `read_only=true`。连接中断请只重查原任务，遵守 `Retry-After`，不要再次提交生图。

上传时通常省略 `role` 让系统自动判断用途。指定用途时，请从 OpenAPI 的 V3 上传请求 `role` 枚举中选择，例如 `product_reference` 或 `style_reference`。传入 `general` 或 `auto` 会返回 HTTP 400 和 `v3_upload_role_invalid`。检查 `body.role` 后再上传，此时尚未创建素材或生图任务。

修改已有作品或把原稿适配成多个尺寸时，请上传原图并在本次任务的 `uploaded_asset_ids` 中传入素材编号，或明确选用项目里已有的原图。收到 `source_image_required` 表示规划已停止，尚未发送生图请求。请保留原回执，不要自动重提。补齐原图或明确改为从零创作后，由用户确认再用新键发起新任务。只需同一主题的多张新图时，无需上传原图。

```text
node run.mjs v3 --generate order-v3 --prompt "A travel poster with a mountain lake"
```

先 `POST /api/v3/creative-agent/projects` 取得 `project.project_id`。再 `POST /api/v3/creative-agent/projects/{project_id}/jobs` 并带 `auto_generate`，两个步骤分别保存各自的幂等请求头。若只有 `metadata.current_operation.operation_id`，用 `GET /api/v3/creative-agent/projects/{project_id}/planning-operations/{operation_id}` 等待本次操作的 `job_id`。有编号后用 `GET /api/v3/creative-agent/jobs/{job_id}`。到 `generated`、`selected` 或 `completed` 后查询同路径的 `/export`，下载 `manifest.generated_assets[].download_url`。不要猜测最新项目或任务。

处于 `planning` 时，有效的规划编号表示已受理。`job_id` 可能尚未返回，旧版也可能返回空字符串或 null。保留原目录和 `.job` 文件，断线后用新版资料包执行 `--resume`。不要重新提交。若规划编号和任务编号都缺失，请先按原提交键找回。

### Lab · 指定风格

```text
node run.mjs lab --generate order-lab --prompt "A blue ceramic vase" --style STYLE_ID
```

用第 2 节风格编号替换 `STYLE_ID`。`POST /api/lab/rare-style-explorer/sessions` 带幂等请求头及 `selected_style_ids`。用 `GET /api/lab/rare-style-explorer/sessions/{session.id}` 查询。`completed` 后按 `board.groups[].cards[].variant_id` 对应 `session.variants[].id`，从 `asset.output_id` 取编号，下载 `/api/lab/outputs/{output_id}/download`。

从 `/api/lab/history` 或 `/api/lab/rare-style-explorer/history` 找回作品时，直接用 `items[].session_id` 查询原会话。两张图可以属于同一会话，按历史项的 `id` 和 `job_id` 核对具体输出和子任务。旧缓存里的 `ses_lab_…` 也能查询，后续请保存响应里的 `session.id`（`lab_…`）。没有会话编号时，用原提交键查回执，切勿重新提交。

以 `session.status` 判断整单。`running` 期间某一张失败时，保留分项错误，继续查询同一会话。`partial_success` 时先保存会话编号，再按 `session.variants[]` 下载已成功的图片。资料包列出失败项编号和错误码，以非零退出码提示部分完成。若下载中断，用原目录执行 `--resume`。复制示例抛错时，`error.result` 可能仍含会话和可交付图片。不要自动补图。

四个产品都以 `Saved` 和本地路径表示已下载。用同一密钥下载，只向原站 HTTPS 的产品下载接口发凭据，拒绝跨站和跳转。保留任务目录，限制访问，不要提交到 Git。目录包含提示词、编号和原图，不需要保存密钥。

## 5. 中断后只查原任务

以下五个 GET 的 `{uuid}` 必须填写**对应创建操作原来使用的 UUID v4**。首次提交前用 `crypto.randomUUID()` 生成一次，在服务端与原始请求体、账号及订单一起保存。项目和项目下的新任务使用各自独立的键。找回时不生成新键，不把业务订单号或任务号当作键。

```text
GET /v1/session-submissions/{uuid}
GET /api/v2/creative/submissions/{uuid}
GET /api/v3/creative-agent/project-submissions/{uuid}
GET /api/v3/creative-agent/projects/{project_id}/job-submissions/{uuid}
GET /api/lab/rare-style-explorer/submissions/{uuid}
```

V1 图片任务的请求体字段 `idempotency_key` 仍支持旧自定义值。普通键走 `GET /v1/sessions/{session_id}/image-submissions/{key}`，特殊键走无键路径并用 `X-Alchemy-Image-Key` 传递原始 UTF-8 字节的无填充 base64url 编码。保留空格和大小写。不要将旧键改写成 UUID。

同一账户、产品和目录，任选对应的一行。`--resume` 只发送 GET，不上传或提交。可写入找回的本地回执和下载文件。示例每隔约 5 秒查询，轮询窗口为 20 分钟。停止轮询不代表后台失败。

```sh
node run.mjs v1 --resume order-v1
node run.mjs v2 --resume order-v2
node run.mjs v3 --resume order-v3
node run.mjs lab --resume order-lab
```

以下恢复步骤仅适用于已核实归属的订单。缺少可信账号时，先按下节「换密钥后找回旧订单」核验。

- 接入应用时，每个新操作先持久化业务编号、服务地址、产品、账户、`randomUUID()` 生成的 UUID v4 和原始 JSON 字符串。除 V1 生图外，上述提交用 `Idempotency-Key` 请求头。一经接受马上保存回执。重复点击、重启或断线继续使用原键和完全相同的请求体。更换内容或目录可能产生新费用。
- V2 的 `POST /api/v2/creative/runs`、`/api/v2/image/jobs`、`/api/v2/outputs/{output_id}/revisions` 以及创意和改图的 `/async` 入口均支持可选的 UUID v4。直连与队列共用同一账号下的键。换操作、原图或请求体继续用旧键会返回 409。创意和改图回执返回 `run_id`，图片任务返回 `job_id`，用对应编号查进度。旧版可以不传键，但每次提交都可能新建付费任务。
- `request.json` 保存原请求信息。V2 和 Lab 若缺 `receipt.json`，按原键请求 `GET /api/v2/creative/submissions/{uuid}` 或 `GET /api/lab/rare-style-explorer/submissions/{uuid}`。一次 404 无法判断是否入队，核对账户和编号，等待后重查。不要换键重发。
- V1 用会话请求头的原键查 `GET /v1/session-submissions/{uuid}`。已有 `image.json` 时，用里面的 `session_id` 和原始 `idempotency_key` 查 `GET /v1/sessions/{session_id}/image-submissions/{key}`，凭返回的 `job_id` 继续。单有会话不能证明已提交生图。若缺生图请求文件，程序会显示会话编号并停止。
- V1 旧键包含空格、标点、中文或超过 128 个字符时，改查 `GET /v1/sessions/{session_id}/image-submissions`。请求头 `X-Alchemy-Image-Key` 填 `Buffer.from(idempotency_key, "utf8").toString("base64url")`。保留大小写和首尾空格，不加等号。资料包的 `--resume` 自动选择查询方式。新任务仍用 UUID v4。
- V2 直连如返回 `pending_confirmation`，原请求已受理，但无法确认是否执行。请保留原键、原请求和编号，停止轮询，交由管理员核对。不要换键重发或尝试结算。
- 只查看 V3 项目用 `GET /api/v3/creative-agent/projects/{project_id}?read_only=true`。按原生图键查对应操作，不要用最近一条任务代替。
- V3 保存 `v3.json`、`v3.json.project`、`v3.json.job`。按 `projectKey` 查 `GET /api/v3/creative-agent/project-submissions/{uuid}`，按 `jobKey` 查 `GET /api/v3/creative-agent/projects/{project_id}/job-submissions/{uuid}`。第二个接口适用于带 `auto_generate` 的请求。已知项目编号时直接查第二个接口。只跟踪返回的 `operation_id` 或 `job_id`。 恢复查询使用 `GET /api/v3/creative-agent/jobs/{job_id}?read_only=true`，仅查看状态，不启动待执行的任务或处理超时。普通查询仍保留原来的自动恢复行为。
- 缺回执时对原目录执行 `--resume`，只用 GET 找回并保存原编号。旧目录不会自动补交任务。查不到时核对账户和原键，稍后再查。历史项目缺少创建请求摘要时可按键查询，重交会返回 409。上传中断时先查 `upload.json` 的素材编号和状态。请勿重建丢失的原请求。
- 若单独运行网页复制的 V3 脚本，保存为 `v3.mjs`。直接运行不联网。付费入口为 `node v3.mjs --generate task.json`，只读入口为 `node v3.mjs --resume task.json`。省略文件名时使用脚本旁的 `alchemy-v3-task.json`。保持原文件名，勿混用文件模式和资料包的目录模式。


### 换密钥后找回旧订单

**单人私有目录**　保留原订单目录，用新版资料包执行上面的 `--resume`。同账号换密钥后不需要旧密钥。缺少账号时，脚本会用原任务编号和原幂等键核验，成功后在目录中单独保存 `verified-owner.json`。原请求和回执保持不变。请保护整个目录，不要导入客户上传的目录或让用户选择服务器路径。只有已经绑定账号的订单，才可以在缺少回执时仅凭原键查询。

**多人共用账号**　Alchemy 只能确认平台账号，无法识别你网站的顾客。不要给多人服务直接套用单人目录模式。恢复、查进度、下载和返回缓存前都要在后端核验。登录态由后端解析，浏览器只提供业务订单编号。

**可运行的多客户示例**　保留整个资料包。将下面的代码存为同目录的 `service.mjs`。用 Node.js 22.13+ 的 `node:sqlite` 创建一个私有 `DatabaseSync` 实例，传给 `orderService(db)`。已有订单库可直接给 `readOrder` 和 `downloadOrderOriginal` 传入自己的 `store`，无需更换数据库。原有命令行工具仍支持 Node.js 18+。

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

1. 先在测试库调用 `const get = orderService(db)`，建立独立的 `alchemy_orders` 表。仅从可信的服务端原单写入下文列出的字段，不能导入顾客上传的任务文件。未保存客户关系或发生唯一约束冲突时，保留原单待核，不要覆盖旧记录。
2. 由服务端解析登录态，调用 `await get(session, orderId)` 查询。尚未交付时保留原单稍后再查。收到 `outputIds` 后只能在其中选图，调用 `await get(session, orderId, outputIds[0])` 获取已验证的原图字节。不要接收客户端提供的下载地址。示例每次重新核验订单，在返回图片前再次检查关联。业务后端仍需确认登录态有效。
3. 缺任务号时，只有原单已绑定账号、有独立客户记录和原提交键才可找回。自有数据库另实现 `ownersOfSubmission(row)` 跨租户核对原提交唯一性，以及 `bindTask(scope, version, owner, link, operationId)` 在同一事务内只补空任务号并将版本加一。竞态仅接受同一笔恢复结果。无原账号或无键时不能靠任务列表猜测。
4. V2 普通生成、改图、独立图片任务的 `kind` 分别为 `creative_run`、`revision_run`、`image_job`。底层函数 `recoverV2Receipt(baseUrl, apiKey, task, kind)` 返回对应的 `run_id` 或 `job_id`。V3 已有操作号时只核验这个操作，尚未产生任务就保留待核。Lab 的 `ses_lab_…` 和 `lab_…` 指向同一条原始记录。所有远程找回和下载只用 GET，核验未通过时不自动补发或结算。

**已有任务号的基础接法**　下列函数仅用于服务端核验关联。

```js
import { authorizeOrder } from "./ownership.mjs";

export async function openOrder(session, orderId, store) {
  const apiKey = process.env.ALCHEMY_API_KEY;
  const actor = { tenantId: session.tenantId, customerId: session.customerId };
  const link = await authorizeOrder({ apiKey, actor, orderId, store });
  return link;
}
```

把 `store` 接到现有订单库，三个方法都放在后端。

- `load(scope)` 按登录租户、客户和业务订单三项读取可信原单。返回 `tenantId`、`customerId`、`orderId`（非空字符串）、`version`（非负整数）、`origin`（`https://alchemy.aiself.vip`）、`product`（`v1`、`v2`、`v3`、`lab`）、`taskId`、`owner`（账号数字或空值）和 `submissionKey`（原幂等键）。按下表补充 `parentId`、`operationId`、`kind`。不可从请求体、当前密钥或密钥指纹推断这些值。
- `ownersOf({origin, product, taskId})` 从全库查询该任务的全部原始关联，返回含 `tenantId`、`customerId`、`orderId` 的数组。统一 Lab 新旧编号。结果必须只有一项且与登录客户的原单相同。
- `bindOwner(scope, version, owner, link)` 在同一事务中复核唯一关联、版本、租户、客户、订单和原任务。只填空的账号并递增版本，仅更新一行才返回 `true`。订单关系或原始凭据发生变化时版本必须改变。用数据库唯一约束或事务锁防并发抢单。已有绑定不得改写。

新订单在付费提交前保存客户关系和 `GET /api/access/capabilities` 返回的账号 `user_id`，核对 `surfaces`。账号可以在任务创建前就写入。即使已经有 `owner`，每次访问也要用 `authorizeOrder` 只读核验原任务。只有原始记录能够证明业务归属，迁移时请用独立业务流水核对客户与整组凭据的对应关系。

成功后只在服务端使用返回的 `origin`、`product`、`taskId`、`owner` 和同一把密钥读取原任务。仅从原任务的交付结果选择图片。用同一模块的 `originalCacheKey(link, outputId)` 读写缓存。返回的 `cacheScope` 区分租户、客户、订单、版本、账号和原任务，同账号换钥后不变。缺少这些信息的旧缓存视为未命中。异步读取完成后，在返回文件前用原登录态及 `link.version` 再核对订单未变。发生冲突或无法核验时停止交付，不得返回旧缓存。

V1 密钥仅能读取本账号的 V1 历史。V1 的 `project_id` 不使用保留的 `alchemy_lab_rare_style_explorer` 或 `alchemy_v2_bridge`，`idempotency_key` 不使用 `lab:` 或 `v2:` 前缀。Lab 下载请使用 `/api/lab/outputs/{output_id}/download`。旧 V1 格式的 Lab 媒体链接只对同时授权 V1 和 Lab 的密钥兼容只读访问。旧网页的公开记录不授予 API 密钥访问权限。

**只读归属核验**　以下四个入口使用原产品权限。传 `task_id` 和 `proof=key`，在 `X-Alchemy-Order-Key` 请求头放原提交键，不要把键写进 URL 或日志。

| GET 路径 | 原始证据 |
|---|---|
| `/v1/order-ownership` | 图像任务和 `parent_id`（会话）。将图像请求体的原键按 UTF-8 编码，再转无填充 base64url，保留空格和大小写。 |
| `/api/v2/order-ownership` | 原 UUID v4 和 `kind`。普通任务为 `creative_run`，改图为 `revision_run`，两者传运行编号。独立图片任务为 `image_job`，传任务编号。 |
| `/api/v3/creative-agent/order-ownership` | 任务和 `parent_id`（项目）。用创建项目任务的 UUID v4，已保存 `operation_id` 时须一并核对。私有目录的旧回执若早于任务分配，可省略 `task_id`，仅在原项目、原操作编号、原键一致且规划已完成时取回任务。禁止跟随项目最新任务。多人接入需先确认该任务只关联一笔原单。 |
| `/api/lab/order-ownership` | 探索会话和原 UUID v4。兼容 `ses_lab_`，返回规范的 `lab_` 编号。 |

只有后端有可信且唯一的原始业务关系、原操作确实没有键时，才可以在库中明确标记 `proof: "history"`，使用 `proof=history` 并省略键头。V1、V2、Lab 仅限原本无键的历史记录，V2 仅支持旧队列。V3 还必须提供原操作编号，且服务端须明确记录原操作未使用键，只有一个完成的操作对应这项任务。无法证明原操作是否带键的旧记录，仍可持原键核验。丢失键、核验失败或超时都不能降级为此模式。

只接受 `verified: true` 且产品、证据类型和全部关联编号相符的答复。404 统一表示不能核实，不代表没有提交。权限不足、身份不明、关系冲突或查询失败时，保留原单待核，禁止返回缓存、下载、改绑或重提。

### 断线时自动恢复的范围

- 资料包先保存请求和键。提交回包丢失时只按原键 GET 找回。查到编号后只跟踪原任务，不重复 POST。即使查询返回 200，也要检查业务状态和 `diagnostic`。例如 `bridge_canvas_mismatch` 表示返回画幅错误，不能重发。
- 账户能力、原回执、状态、导出和下载的 GET 遇到短暂断线、超时或网关暂时不可用时，最多再查 8 次。间隔从 0.25 秒开始翻倍，基础间隔上限 8 秒，另加最多 20% 随机延迟。单次读取从首次尝试起满 2 分钟不再发起重试，已发出的请求仍有独立超时。遵守 `Retry-After`，超过 30 秒则停止。仅在刚丢失提交回包时短暂重查原回执的 404。
- 受理后的状态查询间隔约 5 秒。V2 直连和队列的轮询窗口为 30 分钟，其他产品为 20 分钟。停止轮询不会取消后台任务。长时间离线、关闭进程或换新版资料包后，用原目录运行 `node run.mjs v2 --resume order-v2`，按需替换产品名和目录。若始终查不到回执，核对原账号、原键和服务端记录，勿自动另建订单。
- 401、403、409、422、明确的业务失败或暂停结算都不自动重提。恢复时只查询或下载，不上传、不补交、不确认扣费。
- 下载前核对整组回执。V1 检查会话、任务和图片，V2 检查原任务、已完成子任务和图片，V3 检查项目、规划、任务和导出清单，Lab 检查会话、变体和图片。旧响应可缺少可选字段，但已有编号不能互相冲突。遇到 `invalid_schema` 或 `invalid_download_url` 时保留原目录和请求编号，停止下载并核对原任务。

### 遇到 connect ETIMEDOUT 怎么查

**新版 Node 资料包默认开启主备自动切换**，无需配置线路环境变量。命令行和直接导入的模块首次请求 `https://alchemy.aiself.vip` 时都会启用 HTTPS 连接池。仅导入模块不会联网。旧版 API 和 MCP 可以继续使用原地址和密钥。

如果同一服务接入多个产品，可在启动时让模块共享一个连接池。只使用一个模块时可跳过这一步。

```js
import { useAlchemyKeepAlive } from "./v2.mjs";
const transport = await useAlchemyKeepAlive();
import { useAlchemyKeepAlive as useV1Lab } from "./v1-lab.mjs";
import { useAlchemyKeepAlive as useV3 } from "./v3.mjs";
await useV1Lab(transport);
await useV3(transport);
```

主线出现网络连接错误或握手超过 500 毫秒时，客户端尝试另一条线路。两条线路共用 10 秒建连预算，均校验官方域名和证书。只有胜出的连接会发送 HTTP 请求。备线胜出后 30 秒内优先使用备线，随后新连接优先主线。连接按站点复用，空闲最多保留 30 秒。

**切线只发生在发送请求前。** 如果提交后响应中断，请用原目录执行 `--resume` 找回任务。不要重新提交或修改下载地址。

可选设置仅适用于 Node 服务。设置 `ALCHEMY_INGRESS_IPS=dns` 可保留 HTTPS 连接池并改用域名解析。已有的两条 IPv4 地址配置依然有效，主、备之间用英文逗号分隔。使用自定义 fetch 代理时可设置 `ALCHEMY_TRANSPORT=fetch`，Node 环境代理模式也会沿用 fetch。改动后重启进程。不要关闭证书校验。

使用内置连接池时，临时设置服务端环境变量 `ALCHEMY_NETWORK_TRACE=1`，运行只读命令 `node check.mjs --live` 或对原目录执行 `--resume`。标准错误中的 JSON 记录 UTC 时间、是否复用、各阶段耗时和状态，不含请求地址、密钥或正文。排查后关闭。普通错误可查看 `error.diagnostic.network_phase` 和 `network_code`。

- `dns`、`tcp`、`tls` 分别对应解析、建连、加密握手。若二开转发层提示 `connect ETIMEDOUT`，记录发生时间和阶段。转发层显示 502 不能单独证明 Alchemy 拒绝了请求。
- `headers` 表示还在等待响应头，`body` 表示已收到响应头。提交结果不明时保留订单，用原键查询。下载中断时只重新下载同一份原图。
- 将回执和请求保存到持久存储，让用户界面通过自己的订单号查进度。浏览器断开或运行进程退出后，服务端需要用原目录恢复读取。单次请求里长时间等待可能超过二开网关的超时限制。

### 原图校验与保存

V1、V2、V3 和 Lab 的原图使用同一套校验。资料包自动完成，无需安装依赖。主站解码原图后直接返回原文件。自行接入时，用同一账户的密钥请求完整原图，校验 HTTP 200、完整响应和以下两个响应头。计算对象为去除 HTTP 传输压缩后的原文件字节，不要对像素、Base64 或重新编码的图片计算摘要。

使用 API 密钥下载 PNG、JPEG 和 WebP 原图会自动开启校验。资料包还会显式发送 `X-Alchemy-Verify-Original: 1`。任一响应头缺失或校验不符时，丢弃不完整文件，只重试原图下载，不重新生图或扣费。

- `X-Alchemy-Original-Bytes` 是原文件的十进制字节数。
- `X-Alchemy-Original-SHA256` 是原文件 SHA-256 的小写十六进制值。

资料包先在同一目录写入临时文件，回读一致后才保存为正式文件。请使用支持硬链接的本地目录。自建服务先升级主站，再更新资料包。旧版仍可用原任务编号下载。新版收到缺少校验信息的响应会停止保存。

### 已完成的任务下载失败

如果旧版隔一段时间后只显示 `fetch failed`，解压新版资料包，保留原任务目录及其中的回执。进入新版资料包目录，运行 `node run.mjs v2 --resume "../原目录/order-v2"`，把引号内的示例路径换成原任务目录的实际路径。这个操作只发 GET，不会再次生图或扣费。不要换目录用 `--generate` 重提。

下载错误的 `error.diagnostic.stage` 为 `download`。用 `task_id` 和 `output_id` 定位原任务和图片。收到响应时，还可核对 `http_status`、`request_id`、`content_type`、已读取的 `bytes` 和 `retry_after_seconds`。未收到的数据可能为空。

| 错误 | 如何处理 |
| --- | --- |
| `invalid_download_url`、`download_redirect`、`v2_download_redirect` | 检查主站地址、产品路径和 V2 的 `direct=true`。不要放开跳转限制。 |
| `network_error`、`timeout`、`body_interrupted` | 检查网络、代理超时和传输是否中断。修复后只重试原任务的下载。 |
| `empty_response`、`html_response`、`invalid_image` | 检查登录页、网关、响应类型和文件长度，勿将错误页保存成图片。 |
| `original_image_invalid`、`original_integrity_failed` | 主站无法读出原图或文件校验失败。保留回执，使用 `--resume` 下载原任务。重复失败时提供请求编号。 |
| `original_verification_missing` | 检查主站版本及代理是否保留上述两个响应头。 |
| `file_conflict`、`file_write_failed` | 同名同内容文件可复用。内容不同时先备份并移开冲突文件，检查磁盘空间和写入权限后再恢复。 |

## 如何展示具体错误

在本地切换语言时，可按字段的 `type` 查资料包 OpenAPI 文件的 `x-alchemy-field-errors`，选 `zh-CN` 或 `en`，再附上数值边界，包括零。整体错误码查 `x-alchemy-errors`。保留 `body.metadata.requested_image_count` 这类完整路径。

`diagnostic.fields[]` 提供 `path`、`type` 和本地化的 `reason`。涉及数值、长度或数量约束时，还可读取可选数字 `limit`。它表示规则的边界，不包含用户提交值。例如 `body.count`、`greater_than_equal`、`limit = 1` 表示“图片数量至少为 1”。`greater_than` 则要求严格大于该值。零也是有效边界。旧服务缺少 `limit` 时使用 `reason`。把诊断粘贴到开放平台的本地分析栏，可复制脱敏后的字段和限制，勿发送原始请求、凭证或整份响应。

V2 轮询出现 `Failed to fetch` 时，保留 `run_id`，显示“连接中断，正在查询原任务”。让你的服务端用原密钥重试 `GET /api/v2/creative/runs/{run_id}?view=compact`。资料包的 `waitV2Task(baseUrl, apiKey, runId)` 会在短暂断线后重试查询。重连仍失败时，保留编号供稍后查询，切勿重发生成请求。

HTTP 200 只表示查询成功。若 `status` 为 `failed`，停止轮询，显示 `diagnostic.message`、`diagnostic.code` 和任务编号。资料包抛出的错误可读取 `error.diagnostic`。旧版响应还可检查失败子任务的 `error.detail.state`。`bridge_canvas_mismatch` 表示已返回的图片画幅不符，未交付该图。不要自动重新生图。

每次使用密钥请求可从 `X-Request-ID` 记录本次排查编号。它不用于幂等。先检查 HTTP 状态和响应体，再检查任务结果。官方示例用 `error.message` 供纯文本展示，用 `error.diagnostic` 读取详情。HTTP 200 也可能代表任务失败、暂停或部分完成，已有结果保留在 `error.result`。切勿将完整对象直接打印给终端用户。

以下为示意响应中的诊断部分，原有 `detail` 或任务字段仍在各自位置。

```json
{
  "diagnostic": {
    "product": "v2", "stage": "validation", "http_status": 422,
    "code": "request_validation_error", "message": "请求字段校验失败。",
    "fields": [{"path":"body.assets[0].reference_mode","type":"literal_error","reason":"请核对素材引用模式"}],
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


## 已保存图片，结算暂停

出现 `billing_finalization_paused` 时保留回执和已交付原图，暂停自动轮询。V2 可能显示 `failed`，V3 可能显示 `generated`。大响应没有诊断字段时，示例也会检查原生状态。V3 仅显示结算中且没有 `resume_required: true` 时，等待结算完成再导出。

1. 核对原账号和余额，用 GET 查询 `settlement.status_path`。示例可读取 `error.diagnostic.settlement`，资料包会打印路径。`--resume` 只读原单。
2. 用户明确同意继续原结算后，才可向同一 Alchemy 主站核实过的 `resume_path` 发**一次**带原鉴权、无请求体的 POST。这可能扣除原单费用。V1 和 V3 使用原任务，V2 使用原图片任务并带 `?settlement_only=true`。Lab 只传一次已确认子任务的 `?job_id=`。仅单图会话可省略，多图会话即使只剩最后一张也必须传。遇到 409 先查原会话，不能把上张图的确认用于下一张。
3. 无论成功、超时或返回 409，均用原 GET 或原目录的 `--resume` 再查。不要自动重复 POST，勿重新生图。无法核实结算对象时保留回执，联系支持。


## V3 交付核对

一起保留项目回执、规划操作编号和任务编号。只查原规划操作。旧回包缺少操作编号时，示例会用原提交键查证项目、操作和任务。下载第一张前会先核对原任务导出清单中所有图片编号及下载路径。旧清单可由原任务的标准下载路径补全图片编号。清单为空或编号冲突时停止交付，保留原文件，核对原单后用 `--resume` 恢复。

手动检查时，可在原任务的 `/export` GET 路径后加 `?include_review=true`。待复核项 `manifest.review_items` 与正式交付 `manifest.generated_assets` 分开返回。资料包仅下载正式交付。

## 查原任务与诊断故障

[公开 OpenAPI 3.1 规范](ALCHEMY_OPENAPI.json) 与示例包一起发布。只在自己的服务端使用 `Authorization: Bearer YOUR_API_KEY`。先读 `GET /api/access/capabilities`，用 `operations` 核对当前密钥可用的方法和路径。规范列出所有产品可授权的范围，管理接口不在其中。旧服务规范供内部开发参考。

首次请求前，保存产品、账户、原请求体、每一步各自的键和回执。新操作用 `crypto.randomUUID()` 生成一个 UUID v4。只有确认重试同一操作时才复用原键、原请求体。V1 生图的键放在请求体，其他支持幂等的操作用请求头 `Idempotency-Key`。没有幂等声明的写入不要盲目重发。

| 产品 | 丢失回执后按顺序查询（全为 GET） | 查到后的处理 |
| --- | --- | --- |
| V1 | 会话键查 `/v1/session-submissions/{key}`。用原会话和生图请求体的 `idempotency_key` 查 `/v1/sessions/{session_id}/image-submissions/{key}` | 用返回的 `job_id` 查 `/v1/image/jobs/{job_id}?read_only=true`。旧版生图键按保存的原值填写。 |
| V2 | 用原提交键查 `/api/v2/creative/submissions/{submission_id}` | 收到 `run_id` 查 `/api/v2/creative/runs/{run_id}?view=compact`，收到 `job_id` 查 `/api/v2/image/jobs/{job_id}`。不要把二者互换。 |
| V3 | 路径前缀为 `/api/v3/creative-agent`。先用项目键查 `/project-submissions/{key}`。用生图提交键查 `/projects/{project_id}/job-submissions/{key}` | 有操作号时查 `/projects/{project_id}/planning-operations/{operation_id}`，再查 `/jobs/{job_id}?read_only=true`。只认这次操作绑定的任务。只有启用模板并传入 `auto_generate` 的项目任务使用这套异步回执。 |
| Lab | 用原提交键查 `/api/lab/rare-style-explorer/submissions/{submission_id}` | 保存 `session.id`，查 `/api/lab/rare-style-explorer/sessions/{session_id}`。部分成功时保留已交付结果。 |

- 在[开放平台](https://alchemy.aiself.vip/open-platform#developer)使用原账户登录后查询。页面不需要 API 密钥，只读取原回执或状态。查到项目或会话不等于查到了生图任务。没有保存提交键时用已有任务编号，不要猜最近一条。
- 用原目录执行 `--resume` 只请求查询与下载。独立运行的后台仍可完成原授权的工作和结算。V1 普通任务读取可能恢复进度。V3 普通任务或完整项目读取可唤醒规划完成后中断的原授权流程，属于原任务。只排查时用上表的只读参数。不要把 `generate` 当作轮询接口。
- 429、超时、响应中断或 5xx 先查原任务，按 `Retry-After` 或 `diagnostic.retry_after_seconds` 等待。没有建议时间就逐步延长间隔，到时停止并保留回执。404 不证明没受理，409 或编号不一致时停止核对。401、403 核对原账户和权限。422 查看 `fields`。结算暂停时只有核实对象并得到用户确认才能处理原结算。V2 仅结算须带 `settlement_only=true`。
- 按 `diagnostic.code`、`stage`、`action` 和 `fields` 处理，即使 HTTP 成功也要检查任务状态。需要英文诊断可发送 `Accept-Language: en`，示例包可设环境变量 `ALCHEMY_LANGUAGE=en`。提交排障信息只复制脱敏摘要，保留请求编号，勿分享密钥、请求体、提示词、下载链接或完整回执。
