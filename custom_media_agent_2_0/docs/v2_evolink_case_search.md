# V2 案例与结构化模板搜索

基线为 GitHub 主线 `1342b41d`，线上案例快照为 `github_evolinkai_gpt_image_cases:github-33dc26105599`。

## 目标与边界

桌面网页、H5、Codex 工作台及第三方 API 使用同一个只读检索接口。普通库保留已上架的 EvolinkAI 案例，结构化模板使用已发布目录，跨库结果按原始 ID 选用。创意运行继续用 `search_prompt_cases` 自动选案，手选案例继续由 `template_case_id` 锁定。

## 检索分层

向 `POST /api/v2/prompt-cases/search` 发送 `query_text`。默认 `library=evolink`，也可指定 `structured` 或 `all`。编号、完整双语标题和满足检索条件的条目在 `cases` 中，分页与计数只涵盖这组。加 `related_limit`（1 至 24）时，首屏未满可同时返回 `related_cases`。相关参考根据字段证据、多语言句向量与样图特征排序，排除精确结果和重复样图。它们不改变任何模板或生成参数。

找相似时使用 `similar_case_id` 或 `image_base64` 二选一，省略查询词和游标。后者仅接收一张 JPEG、PNG 或 WebP 静态图片的纯 Base64，解码后上限 512 KiB 和 4,194,304 像素。搜索不接受文件路径和图片网址。图片在内存比对，不创建素材、任务或账单。相似结果仅出现在 `related_cases`。所有模式均可用 `visual_filters` 同时指定至多八个图像特征，具体枚举见公开规范。色彩依据全画面统计，光线、排版、质感等为视觉模型推测，可能存在误差。

## 准备模型与索引

运行目录为 `custom_media_agent_2_0`，使用 V2 的 Python 环境。在联网的准备机运行 `python scripts/prepare_case_search_models.py`，将目录带到目标机并用 `--check` 仅校验。默认路径为 `V2_DATA_DIR/case_search_models`，可指定 `V2_SEARCH_MODELS`。首次发布前准备一次即可。部署机不需要标签编码器。权重下载独立于服务启动及用户检索。版本和校验值见 `case_vectors.py`。使用 Xenova 的 ONNX 版本 CLIP ViT-B/32 及多语言 MiniLM-L12-v2。缺少权重时保留严格搜索、预计算案例向量、已提取特征与色彩布局检索，实时查询不再进行对应的模型推理。

随版本提供 `provider_data/case_search_v1.npz`，记录目录匹配签名、样图摘要、标签与向量，不附原图。初版对应 950 个普通案例和 453 个结构化模板。更新目录后在准备机执行以下命令，增量重建同一输出文件并保留旧文件直到完整校验成功。

```shell
python scripts/prepare_case_search_models.py --builder
python scripts/build_case_search.py --catalog /path/case_index.json --snapshots /path/remote_snapshots --storage /path/storage --output /path/case_search_v1.npz
```

准备时仅从本地已发布快照和结构化图库的原样图读取图片。图库清单版本不同可指定 `--gallery-version`，仍按原始 Git blob 逐条核对。运行时优先使用 `V2_SEARCH_INDEX`，其次为数据目录同名文件，最后使用随版本的文件。失效条目不借用旧向量，尚未重建的新增案例仍可按标题和关键词找到。

## 现状与纠正

旧搜索把案例标题、标签和原始提示词平铺评分，中文查询主要依赖固定泛化标签。线上英文全名能把 `Matcha Granola Ad Poster` 排第 1，中文「抹茶麦片广告海报」把它排到第 7，「抹茶」没进前 20。谷物粉的精确案例 ID 排第 5。「谷物粉 多区块 电商主图」的首位恰好命中，香水主图仍出现在第 3、4，旧查询没有识别谷物粉和多区块。

浏览搜索改由独立的本地索引负责。索引沿用已发布案例快照，从原始标题、主体、版式、用途、风格和正文补充信息提取搜索词，字段分开。查询和案例使用相同的中英文归一化规则，常用词和版式用经过核对的别名映射，词表外的中文仍可按字串匹配。标题和主体字段提供较强证据，宽泛用途标签和正文只提供少量补充信息。明确的主体条件至少要有主体或标题证据。版式条件参与排序，相关性相同时再参考案例质量和固定 ID 顺序。完整 ID 优先，完整归一化标题其次。英文长词只在词表无命中时允许保守的单字母纠错。

## 接口与分页

继续使用 `POST /api/v2/prompt-cases/search`。既有查询字段和结果字段可继续使用。新增可选 `cursor` 与 `facet`，结果增加 `total`、`next_cursor`、`has_more` 和命中范围的分组统计。桌面、H5 和 Codex 每页请求 24 条，API 默认同一页长，调用方现有的显式 `limit` 继续受支持。后续请求使用同一查询和过滤条件，并传入上页 `next_cursor`。查询或过滤条件改变时从第一页开始。游标绑定到搜索条件及案例快照，索引更新后重新从第一页加载。缩略图沿用既有展示路径。

## 验收

- 用同一个全量 EvolinkAI 快照对比旧版与新版。抹茶英文全名和谷物粉完整 ID 排第 1，抹茶中文短词与「抹茶麦片广告海报」正确案例进前 3，「谷物粉 多区块 电商主图」正确案例排第 1，泛匹配香水不占首屏相关位置。
- 覆盖同义词、词表外中文、英文拼写、无匹配和多库隔离。检验跨页排序、分组过滤、最后一页和索引版本切换。验证四端分页和旧 API 调用。
- 按现有分支和发布保护流程部署。正式环境复核搜索排序、下一页与 MCP 下载包内容。搜索验收使用只读案例请求。
