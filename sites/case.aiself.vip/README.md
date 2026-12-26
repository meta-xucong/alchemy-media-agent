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

站点配置见 [nginx.conf](nginx.conf)。HAProxy 已将 HTTPS 交给本机 Nginx 的 PROXY protocol 监听端口。Certbot 使用 `/var/www/letsencrypt` 验证并在续期后校验、平滑重载 Nginx。

把已验证提交中 `public/` 的内容单独解包到 `/var/www/case.aiself.vip/releases/<版本>/`，核对文件清单和校验值后原子切换 `current` 符号链接。保留旧版本供回退。仅改作品时无需重载 Nginx。检查 HTTP 到 HTTPS、无尾斜杠跳转、首页、详情、两个二维码和未知路径 404。
