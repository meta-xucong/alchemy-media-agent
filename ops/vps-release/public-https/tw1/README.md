# TW1 备用入口与源站发布检查

仅用于已核验的 Alchemy 主域名。应用发布只更新源站的 Alchemy 站点，检查共享配置，不更改 TW1、RenderBridge、DNS 或本机 MCP 设置。下面的源站配置已经在首轮启用 TW1 时安装。不要把整个目录放进 Nginx 的自动加载目录。

## 源站发布与回滚

- 在 Debian 源站，`/etc/nginx/conf.d/alchemy-tw1-origin.conf` 须与本目录的 `origin-maps.conf` 一致，并在两个 HTTPS 站点前加载。它只在连接来自 TW1 出口且 SNI 为 Alchemy 时启用隔离。保留原有诊断标记和日志格式，避免前一版回滚时缺少变量。
- 在 `sites-enabled/alchemy-media-agent` 和 `sites-enabled/render-bridge-vps` 对应的 TLS `server` 中，监听声明后、所有路由之前均须有 `if ($tw1_alien) { return 421; }`。两个站点共用 443，仅在主站检查无法拦住选择了另一个虚拟主机的 Host。主站的所有应用代理继承同一组 `proxy_set_header`，不要在单条路由中覆盖。
- 发布预检通过 Git 读取目标版本的策略和模板。激活在进入维护前、安装后和重新开放前检查 `nginx -T` 实际包含的文件。中止切换和回滚也会检查还原的配置。可在候选目录中只读运行 `python3 -IB ops/vps-release/public-https/tw1/origin.py .`。如提示映射或虚拟主机不符合要求，先由对应站点维护者核对来源地址、加载顺序和隔离规则，切勿直接替换另一个站点。
- 上线复验时通过两个入口分别请求 `/healthz` 和 `/api/v2/health`，核对证书与 JSON。在 TW1 保持 Alchemy SNI 并改用其他 Host 时应返回 421，正常的 RenderBridge 域名仍走原站点。禁止对生成接口做探活。

## 数据路径

1. 保留原有 443 IPv4 / IPv6、SSL preread、现有映射和默认路由。在原有按 SNI 选取 **host:port** 的 map 内仅 include `sni.map`。如现网 map 返回 upstream 名称，先按实际变量语义调整并隔离复验。核实 127.0.0.1:19443 空闲且无其他转发。
2. 将 `stream.conf.in` 的两处 ORIGIN_IPV4 填成同一台经过核验的源站地址，禁止填域名、任一公网入口或其他业务。仅在 stream 层 include 渲染后的文件。两次上游拨号使用不同源端口，第一次 TCP 连接失败才可再拨一次。连接建立后 Nginx 不重放字节。客户端在源站完成 TLS 校验，TW1 无私钥、无缓存、无 HTTP 写权限。上传限制、连接复用、回执、原图和账本继续由源站管理。源站整体不可用时两路都可能失败。
3. 上线前必须验证源站 443 接受 TW1 来源、证书链和 SNI、仅允许 Alchemy 对应的 HTTP Host，且没有将 TW1 当成内网或管理员。共享 stream 不传客户端地址，源站看见 TW1 出口。禁止给共享监听全局打开 PROXY protocol。源站应覆盖不可信的转发头，检查 IP 限流、审计、内网权限和跨虚拟主机访问。如果需要每个用户的真实 IP 或无法隔离源站，请保持关闭，使用独立的受控监听。保留现有业务的连接与带宽余量，观察两级转发的连接数。
4. 灰度前用独立地址和正式域名做全链路健康检查，确认旧站、未知 SNI、旧客户端、两条历史下载及正式证书均正常，再考虑启用。TCP 成功不能替代回源验证。独立操作系统、回源网络、真实用户路径及带宽需要实测。

## 新版 Node 二开资料包

资料包和网页提供的 Node 示例默认对官方域名的 HTTPS 443 启用双入口。仅在连接阶段择路，写请求不重放。更换入口时，先验证新地址的 TLS、回源与域名隔离，再更新 `src_skeleton/app/static/developer-api.js` 中的默认地址和相应回归断言，运行 `python scripts/build_alchemy_developer_kit.py` 重建 ZIP。TW1 的入口与回源出口应分别核对。现有下载包不会随 DNS 变更自动更新，迁移期须保留旧入口或让 Node 客户端临时设置 `ALCHEMY_INGRESS_IPS=dns`。此值仅用于 Node 资料包。

## 旧版 API、MCP、网页

旧客户端沿用原域名、路径、鉴权与幂等键。解析缓存和现有长连接不会立即切换。先在 DNS 管理方确认单 A 记录，无冲突的 AAAA、CNAME 或代理。把 TTL 调至 60 秒并等待旧缓存过期。首选托管商等价健康策略，或用以下独立可选适配器，二者不要同时写。无需向应用提供 DNS 凭据。

- 三个独立网络各自每 15 秒运行一次 `python3 health.py probe PRIMARY_IP TW1_IP local.json`。仅发送无凭据的 GET /healthz 和 GET /api/v2/health，固定目标、保持真实 SNI、主机名、CA 验证和应用响应检查。外部调度器限制运行在 14 秒内，禁止并发重入。启用时钟同步。通过认证通道原子投递三个本地观测文件，各来源只能写自己的固定路径。
- 在单一控制机运行 `python3 health.py select PRIMARY_IP TW1_IP a.json b.json c.json`，默认仅输出建议地址或 hold。至少两个网络各自连续三次当前一侧失败、另一侧成功才紧急切换。主线连续健康 300 秒允许正常切回。两路同时坏、时钟异常、陈旧、顺序异常或采样不连续的记录不能凑票。
- 仅在权威主服务器明确支持 RFC 2136、已验证 TSIG 权限仅限该域名 A 记录时，可给 select 追加 `--server AUTHORITY_IPV4 --apply-key /private/tsig.key`。需要 dig 和 nsupdate。写入前只读核对原值，更新使用原记录全集作为原子前置条件。任何异常冻结并告警。其他托管方式禁用此参数，需绑定服务商等效条件更新。不要在 Git、下载包或日志中放密钥。
- 回滚时先停写和客户端择路，再将单条 A 记录恢复原值。等缓存过期、已有连接排空后，只移除新增的 map 条目与 stream include。不要清除任务或更换幂等键。

## 离线复验

Linux 在项目根运行 `python3 -B tests/tw1_origin_loopback.py /path/to/nginx`。使用启用 HTTP/2 和 gzip_static 的 Nginx 测试源站配置、七条代理路由、跨域拦截和维护重载。运行 `python -m pytest tests/test_tw1_origin.py` 验证发布与回滚保护。

`python -m pytest tests/test_tw1_health.py` 使用模拟 DNS。Linux 在项目根运行 `python3 -B tests/tw1_stream_loopback.py /path/to/nginx /path/to/ngx_stream_module.so`，静态模块可省略最后一个参数。只启动临时回环服务，使用临时证书并模拟回源拒绝、受理后断线和非 Alchemy 路由。
