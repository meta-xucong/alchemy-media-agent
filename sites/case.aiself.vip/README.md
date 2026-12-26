# AISELF 案例展厅

[展厅](https://case.aiself.vip/)和[首场交互演讲](https://case.aiself.vip/ai-business/)均由 Nginx 提供静态文件。只有 `public/` 对外发布。展厅不依赖 Alchemy 的应用、登录、媒体存储或数据库。

## 新增案例

1. 在 `public/` 下新建短英文目录，如 `new-work/`。放入可公开的 `index.html`、封面和必要资源。使用相对路径，留一个指向 `../` 的展厅入口。已分发的二维码依赖原目录名。
2. 在 `public/index.html` 的 `.gallery` 内复制一份 `article.case`。更新编号、封面、文案、可访问名称和 `.open` 的相对链接，如 `new-work/`。分享窗口从该链接读取地址。首页计数、两种视图和分享事件适用于所有卡片。
3. 在本目录运行 `python make_qr.py`，然后运行 `python check.py`。维护工具使用 Pillow、ReportLab 和 zxing-cpp，访客无需安装。可通过 `python -m http.server 8080 --bind 127.0.0.1 --directory public` 本地预览。二维码始终指向正式域名。
4. 在电脑和手机宽度检查封面、整卡进入、返回、视图切换、两种分享对象和二维码。发布前确认没有测试文件、私有路径或凭据。

## 更新首场演讲

`python import_lecture.py "<审核通过的莫比乌斯环单文件 H5 路径>"` 会替换 `public/ai-business/` 中的页面及封面，保留原讲稿、交互脚本、许可证和无脚本阅读版。来源为《AI 时代的企业竞争力》微信增强版。检查打开脚本时只显示交互舞台，关闭脚本时仍可阅读两篇、12 个模块、48 个主题。原始制作目录、局域网预览和草稿都不发布。

## 部署

当前主机由 Docker 容器 `deploy_edge_1` 接收 80 和 443。Nginx 的 stream 层把本站 TLS 连接交给同一容器内的 `127.0.0.1:14443`。这里不使用 PROXY protocol。保持现有视频站与其他域名的分流配置不变，勿启动宿主机的 Nginx 抢占端口。旧主机的 HAProxy 配置可从提交 `ec6b4c2e` 查阅。

宿主机目录 `/opt/alchemy-video/infrastructure/deploy/certbot` 下的 `www` 和 `conf` 分别只读挂载到容器的 `/var/www/certbot` 和 `/etc/letsencrypt`。仅将已验证提交中 `public/` 的内容解包到 `www/sites/case.aiself.vip/releases/<版本>/`。核对清单和校验值后，用相对链接 `releases/<版本>` 原子切换同级的 `current`。保留旧版本供回退。仅改作品时无需重载 Nginx。

1. 把 [nginx.conf](nginx.conf) 和 [ensure-edge.sh](ensure-edge.sh) 放在宿主机 `/etc/case-aiself/`。当前容器的站点文件为 `/etc/nginx/alchemy-edge-http/zz-case.aiself.vip.conf`，排序在现有站点之后，保留默认虚拟主机。首次签发时只启用第一个 HTTP 块，用宿主机的 `www` 做 Webroot，指定独立证书名 `case.aiself.vip` 和上述 `conf` 目录。签发后替换为完整配置。每次变更均先在容器里运行 `nginx -t`，通过后运行 `nginx -s reload`。
2. 将 [续签服务](case-aiself-renew.service) 和 [定时器](case-aiself-renew.timer) 安装到 `/etc/systemd/system/`，运行 `systemctl daemon-reload` 和 `systemctl enable --now case-aiself-renew.timer`。开机后及每天两次只检查本域名。换证成功后校验并平滑重载。系统默认的 Certbot 任务使用其他目录，视频站任务也只处理自己的证书。
3. 容器重建后立即运行 `systemctl start case-aiself-renew.service`。脚本核对挂载与入口布局，仅补回缺失的本站配置。若容器名、挂载或入口结构改变，先核对脚本。验证跳转保留查询参数且不带内部端口、首页和详情返回 200、两个二维码内容正确、未知路径返回 404。DNS 切换时分别检查指定新 IP 的请求与正常域名访问。
