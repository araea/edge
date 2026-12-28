# Changelog

## 3.1.6 — 2026-12-28

- 无延迟占位横线由 2px 减细至 1.5px（宽度保持 13px），与 11.5px 等宽数字的笔画粗细更协调，
  移动端居中 / 桌面端列首对齐保持不变。

## 3.1.5 — 2026-12-28

- 无延迟占位的「—」改为 13px × 2px 圆角横线（此前 em dash 字形约 7px），移动端仍在 40px 延迟格内
  与上方服务图标居中对齐，桌面端保持列首对齐；保留原文本节点供屏幕阅读器与查找使用。

## 3.1.4 — 2026-12-28

- 移动端两行服务条中，无延迟数据时的「—」改为在延迟列内居中，与正上方 40px 服务图标的中点
  严格对齐（390 / 430 / 600px 实测图标中心与破折号框中心一致）；延迟数字仍左对齐，桌面端
  保持列首对齐。破折号同时改用 `--subtle` 弱化色，视觉上更像有意为之的占位。
- 同步 `.slat[data-empty]` 的 SSR 标记与客户端补丁。

## 3.1.3 — 2026-12-28

- 修复「WMS · 内网转接」等无延迟行在 421–760px 视口下可用率列左移 44px 的错位：迷你曲线无数据时
  改为保留占位宽度（`visibility: hidden`）而非 `display: none`，所有服务行的延迟 / 可用率列在
  320–1440px 全宽度严格对齐，破折号与数字同列同基线。
- 右上角刷新按钮改用 Lucide 官方 `rotate-cw` 图标路径（MIT，lucide.dev/icons/rotate-cw）替换手绘
  路径，源码保留出处注释；其余图标保持不变。

## 3.1.2 — 2026-12-28

- 收紧 PWA 安装后的应用图标比例：`icon.svg` 内标记 0.90 → 0.78，any 与 Apple Touch 图标四周留白
  更接近系统级应用图标；`icon-maskable` / `icon-monochrome` / `mask-icon` 缩放 0.80 → 0.66
  （Chrome 映射为 Android adaptive 后标记约占可见半径 74%，安全区实测最大半径 32.1% ≤ 40%），
  桌面启动器与 iOS 主屏不再显得顶边。16px 标签页 favicon 保持原有加粗比例不变。
- 页头图标（28px）随母版更新，整体更克制。

## 3.1.1 — 2026-12-28

- 页头品牌 logo 34px → 28px（≤420px 为 26px），圆角与投影同步收紧，「Araea / 服务台」字号
  15.5px → 15px，整体品牌锁定更均衡，不再抢戏。
- 图标母版 `icon.svg` 内 A 与四角星整体缩至 0.9 倍，四周留出呼吸边距；PWA any / Apple Touch
  派生产物同步更新（maskable 仍保持 0.80 安全缩放与 39.0% 最大半径），16px 标签页继续使用
  单独加粗的 32 网格 `favicon.svg`。

## 3.1.0 — 2026-12-28

- **新 Logo「极光星夜 A」**：深海夜空方牌（墨蓝渐变 + 左上薄荷 / 右上紫罗兰极光 + 底部暖金余晖 + 1px 高光描边）上，
  一枚薄荷→冰蓝→淡紫渐变的几何 A，配合金色四角星信号节点（取代旧圆点）。桌面页头、标签页 favicon、
  Apple Touch、PWA any / maskable / monochrome 与 Safari mask 全部由同一套母版派生：
  - 专用 32 网格 `favicon.svg`（16px 下 A 与金星清晰分离）、多帧 `favicon.ico`（16/32/48）；
  - `any` / `apple-touch-icon` / `maskable` 为无 alpha 的 256 色调色板 PNG；`maskable` 标记缩放 0.80，
    安全区校验改为「移除 `<!--mark:start-->…<!--mark:end-->` 后渲染背景并与完整图逐像素求差」，
    与配色无关；实测最大墨色半径 39.0% ≤ 40%，并有 0.95/1.0 越界负例自检；
  - `icon-monochrome` / `mask-icon` 为 A + 四角星剪影；manifest 启动/主题色改为夜空 `#081120`。
- **元旦 2027 节日层（克制、自动）**：由视图模型按 UTC+8 日期在 12/27–1/6 自动开启，
  通过 `body[data-holiday="newyear"]` 显现、过期后无需改代码即自动休眠：
  - 首屏脉冲环外侧的金色细线烟花与 6 颗四角星（`ny-burst`，桌面端，缓慢闪烁；≤900px 隐藏，仅保留其余装饰）；
  - 标题上方「✦ 2027 元旦」香槟金胶囊徽章；页脚「✦ 2027 · 新年快乐」；
  - 页面左下角极淡的暖金极光渐变，与夜空新 logo 呼应；全部支持 reduced-motion 与打印隐藏，
    不改变任何功能区域与布局结构。
- 体积预算随节日层微调（shell ≤ 57 KB、index ≤ 72 KB、gzip ≤ 20 KB；当前 56.2 KB / 70.5 KB / 19.7 KB）。

## 3.0.1 — 2026-12-28

- 放大主面板脉冲环内的 "5/5" 数字与 "在线服务" 标签：桌面 38px → 46px、标签 8px → 11px；
  手机端改为按环的外显尺寸补偿（环 96–108px、数字 50–52 单位、标签 14–15 单位），
  320 / 390 / 768 / 1440 下环内文案均清晰可读，并同步调整基线与字号层级。

## 3.0.0 — 2026-12-28

- **设计系统重构「Porcelain & Abyss」**：以 shadcn/ui v4 的 OKLCH 语义 token 为底，融合
  Material 3 Expressive 的色调化主面板与 spring 动效、Apple HIG 的层级原则（Liquid Glass
  仅用于吸顶功能栏）、Carbon / Spectrum 的数据密度与 GOV.UK / React Aria 的可访问性。
  首屏由 74px 标题、带状态色的结论行、五段 SVG 脉冲环与五格遥测轨组成；健康时不再重复渲染
  "运行正常"横幅，告警时才出现带定位按钮的警示条；服务表列结构保留并重绘，运行底座改为
  三张仪器面板（SVG 计量条、链路明细、SVG 证书环）。桌面 / 平板 / 320px 手机、明暗双主题
  统一收敛，320–1440px 无横向溢出。
- **页面架构改为服务端渲染单文件**：采集器每 30 秒由 `lib/edge/view.py` 生成 schema-5 视图
  模型（所有文案、色调、SVG 环/条/曲线几何在 Python 侧计算一次），`lib/edge/render.py` 以
  `hub/shell.html` 渲染并原子替换 `/var/www/hub/index.html`。首屏 HTML 即含实时数据：
  0 次客户端拉取、0 水合、禁用 JavaScript 仍完整可读。客户端脚本只做字段级增量补丁、主题、
  搜索/筛选、快捷键与离线/过期状态，首屏不再请求 `status.json`。
- **构建与 CSP 契约自动化**：`npm run build` 将 CSS/JS 压缩后与 374 字节主题引导脚本一起
  内联为单文件 shell，生成图标/ manifest 内容哈希，并把内联 `<style>` 与两段 `<script>`
  的 CSP `sha256` 自动写入 `routes/10-hub.caddy`（含 `style-src-attr 'none'`、
  `script-src-attr 'none'`）；`npm run verify` 与 `deploy/install.sh` 重新计算并校验全部哈希、
  SSR 标记、manifest 相对 URL / purpose、`@hub` 白名单（不暴露 `shell.html`）与体积预算；
  `deploy/update.sh` 同时检查 `hub/` 与 CSP 路由。新增 `edge render` 命令，安装后立即用已存
  视图模型渲染线上页面，`edge list` 读取视图模型并兼容回退实时采集。
- **图标重绘与 PWA 准确性**：以"薄荷渐变方牌 + 深墨几何 A + 信号点"为唯一母版，重新派生
  32 网格专用 `favicon.svg`、多帧 `favicon.ico`（16/32/48）、180px `apple-touch-icon`、
  192/512 `any`、192/512 `maskable`（标记缩放 0.82，逐像素断言全部墨色像素位于 40% 安全圆
  内，实测最大半径 38.3%）、512 `monochrome` 与 Safari `mask-icon`。不透明图标一律落为无
  alpha 的 256 色调色板 PNG（体积减半且启动器不会出现白角），移除冗余的 `icon-180.png`。
  manifest 统一相对 `id`/`start_url`/`scope`、`background_color`/`theme_color` 取图标墨色
  `#05201e`、`any`/`maskable`/`monochrome` 分开声明、快捷方式图标同哈希。图标集总量
  203 KB → 108 KB。
- **性能**（本地 headless Chromium 三次中位数，手机档 390×844 / CPU 4× / 100 ms RTT / 2 Mbps）：
  首屏关键请求 4 → 1；关键传输 zstd 24.4 KB → 17.5 KB；页面数据就绪 桌面 342 → 135 ms、
  手机慢网 613 → 208 ms；FCP 桌面 376 → 268 ms、手机慢网 632 → 536 ms；CLS 归零；
  DOM 节点 578 → 472；JS 堆 1193 → 932 KB；客户端 JS 31.3 → 13.8 KB（gzip 10.8 → 5.5 KB）；
  CSS 33.5 → 27.0 KB（gzip 7.4 → 6.6 KB）。`npm run verify` 强制 shell ≤ 54 KB、
  index ≤ 70 KB、gzip(index) ≤ 19.5 KB。
- **可访问性与验证**：axe-core 4.10.2 WCAG 2.0/2.1/2.2 AA 在真实页面明暗主题与 390px 移动端
  均 0 violations（装饰性渐变背景为 incomplete，平底回放复核同样 0 violations）；浅色成功色
  加深至 `oklch(.465 .125 158)` 修正头部状态胶囊对比度；端到端 32 项交互（筛选、搜索、
  `/`、明暗切换、告警增量补丁、恢复、断网失败与恢复）全部通过；SSR 边界状态矩阵
  （空服务、全未知、长文本、无证书/备份）渲染通过。`docs/` 截图与文档同步更新。

## 2.2.0 — 2026-12-28

- 重构服务台品牌图标。以 512 视口的青绿色信号 A 为唯一母版，统一派生标签页 SVG/PNG、Apple Touch、PWA any、maskable、monochrome 与 Safari mask 图标，网页和已安装应用使用同一组带版本哈希的资产。
- 修复旧 PNG 圆角透明角被 RGB 转换固化为白色的问题，any 与 Apple Touch 图标现在使用不透明品牌底色，maskable 图标按安全区缩放，Android 自适应遮罩不会裁掉标记。
- manifest 的 `id`、`start_url`、`scope`、图标和快捷方式改用相对 URL，根路径部署与本地子目录预览解析一致。安装器现在会校验快捷方式图标、同源相对 URL 和受管资产集合。
- 新增 `npm run icons` 与图标资产验证，`npm test` 会检查 SVG 母版、PNG 尺寸、manifest purpose 和构建产物同步。

## 2.1.0 — 2026-12-28

- 重构服务台表面系统，采用 Material 3 Expressive 的动态层级与动效、Apple HIG 的信息优先级、Fluent 2 的自适应布局，以及 shadcn/ui 风格的语义 token。保留无框架静态架构，桌面、平板和 320px 手机布局统一收敛。
- 轮询改为可暂停的单次调度。页面隐藏时停止时钟与网络唤醒，回到前台按数据年龄补刷。服务行增加字段签名增量更新，状态不变时不再重建 DOM。
- 网络失败采用 15 秒、30 秒、60 秒的渐进重试，恢复后自动回到 15 秒节奏。
- 资源构建改为原子替换，发布前自动构建并校验 `hub/` 产物与提交一致，避免半文件和源码/产物漂移。
- 修正暗色主题小字号标签的 WCAG AA 对比度，增加 `/` 搜索快捷键和加载态 `aria-busy`。


## 2.0.1 — 2026-12-27

- 重绘品牌徽标：奥黑圆角方牌 + 1px 内描边 + 白色几何 A 与冰蓝信号节点；同步 favicon、Apple
  Touch、PWA 192/512、maskable、monochrome 与 Safari mask-icon，与 CHX Cockpit v9.0.1 统一家族识别。
- 运行底座与交互保持 v2.0.0 的编辑式仪器布局；文档截图重新生成。
- 与 CHX Cockpit v9.0.1 配套部署。

## 2.0.0 — 2026-12-27

- 「少即是多」重构服务台：以 shadcn/ui v4 的 OKLCH 语义 token、radius 派生与 `data-slot` /
  `data-state` 约定为核心，重写为编辑式仪器风格——暖纸浅色 / 奥黑深色双主题、1160px 单栏、
  大标题 + 5/5 评分、五格事实条、瘦身告警条、扁平服务表与三列运行底座。桌面整页高度
  1419px → 1006px，1440×1000 一屏读完。
- 性能：资源压缩（HTML 19.7→17.5KB，CSS 53.2→26.3KB，JS 52.6→30.4KB；gzip 29.1→21.3KB），
  DCL 97→44ms，load 169→48ms，FCP 248→72ms，JS heap 2.08→1.15MB，搜索/过滤保持亚毫秒。
- 主题切换保留圆形 View Transition，新增 `prefers-reduced-motion / transparency / contrast`、
  forced-colors 与 print 降级；深浅双主题自动化对比度审计 0 失败。
- 服务行按需更新、24h 柱条与迷你曲线本地绘制、缓存与 ETag 304 增量刷新、告警定位不丢焦点；
  PWA 图标 / manifest 哈希与 CSP 内联脚本哈希契约保持，安装器校验通过。
- 可读源码移入 `hub-src/`，`npm run build` 使用 esbuild + html-minifier-terser 生成 `hub/`；
  服务器仍然只托管静态文件，无运行时依赖、无构建步骤。
- 与 CHX Cockpit v9.0.0 共享同一套 shadcn token 与编辑式仪器语言。

## 1.5.1 — 2026-12-14

- 服务台不再因为 CHX 源看板分享失效而降级：健康探测只把真正的请求失败计为异常。只有分享
  问题、没有 `failures` 的旧版 CHX 也按在线处理，并清空该条详情，避免页面出现分享失效文案。
- 与 CHX v5.0.3 配套；状态 schema、服务卡布局与收集频率不变。

## 1.5.0 — 2026-12-14

- 与 CHX 共用一套石墨视觉：中性炭灰深色、暖纸白浅色与墨蓝强调色；新增细颗粒纸纹、
  克制的状态语义色和同系列 A/C 图标。移除渐变描边与发光，改用实色图标块、1px 描边和
  更轻的层叠阴影，两站并排阅读时不会再一冷一暖。
- 手机首屏更早看到服务：390px 下第一条服务从 823px 提到 634px，320px 为 649px。
  压缩概览卡与标题区，去掉重复的状态胶囊与导语；搜索框改用 Ctrl/⌘ K，刷新改用 Alt+R，
  避免和输入、浏览器快捷键冲突。
- 告警直接定位异常服务：状态条新增「定位」按钮（窄屏为箭头），自动清除筛选、把焦点
  移到对应服务行并滚动到视野中央；`aria-label` 带服务名。
- 刷新更安静：HTTP 304 或 ETag 未变时只更新概览时间，不重建服务行，不打断键盘焦点；
  页面隐藏时暂停时钟刷新。清缓存逻辑只移除遗留的根作用域 Service Worker，不再删除
  CHX 的离线缓存。
- 可访问性：320–1440px、明暗主题与键盘操作复核；axe（WCAG 2.0/2.1/2.2 AA）0 违规，
  告警长文本在窄屏按标点换行，触控目标不低于 44px。
- 部署：`deploy/update.sh bot`；hub 截图与 `docs/` 同步更新。

## 1.4.7 — 2026-12-13

- 修正 8443 公网两个转发分支的顺序，与本机 9095、wmsout 和状态页一致。优先走 SFT1200 的 9090，Windows 9080 备用。

## 1.4.6 — 2026-12-13

- 每轮合并读取应用、Caddy 和备份的 systemd 属性。保留服务别名、启动时间、备份结果与退出码。
- 按文件身份缓存 Caddy 版本，刚更新时直接查询。TLS、HTTP/3、应用存活与备份新鲜度仍逐轮检查。
- 七轮隔离回放，采集 CPU 中位约 102 → 51 ms。详见 [单机复核](docs/optimization-2026-12-13.md)。

## 1.4.5 — 2026-12-12

- 链路面板的「客户端」版本/最后上报在 9090 主通道没有 manifest 时回退到
  9080 备用通道的实测值，不再显示空值。

## 1.4.4 — 2026-12-12

- 安装器保留最近 12 份 `config-*` 配置快照；此前每次部署都会永久
  留下一个目录（现场已累积 44 份）。日备份的 30 天保留策略不变。

## 1.4.3 — 2026-12-12

- 公开 `status.json` 的隧道明细不再包含 `peer`（仓库侧公网地址）；
  该字段仍只在 8443 的受保护 `/status` 中。

## 1.4.2 — 2026-12-12

- 备份包含 `/etc/systemd/system/yuantian.service.d`（本机 9095 入口的
  `YT_ORIGIN_PROFILE=auto` drop-in），主机重建后不会退回公网回环。

## 1.4.1 — 2026-12-12

- 服务台的 wmsout 卡片显示真实版本（`/healthz` 的 `version`），不再留空。

## 1.4.0 — 2026-12-12

### 本机 WMS 入口与采集器语义

- **新增 `http://127.0.0.1:9095` 本机 WMS 入口。** 远天排序台原先在 ECS
  内部绕 `https://<公网 IP>:8443` 回环，24 小时 22,462 个请求、32.6 MB
  都经过 TLS、Caddy 和公网 NAT；现在服务器本机消费者走 9095，仍按
  `9090 → 9080` 主备顺序转发，并用 `X-Forwarded-Port: 9095` 让 WMS 的
  `/login` 跳转保持在同源。公网 8443 只服务真正的浏览器、手机和机器人。
- **采集器不再把「服务离线」当成 unit 失败。** `edge check --write` 只要
  成功写入 `status.json` 就返回 0；156 次/天的
  `Failed with result 'exit-code'` 噪声消失。脚本要健康退出码时用
  `edge check --write --strict`。
- **同一健康地址只探测一次。** `health` 与 `liveness` 相同时复用结果；
  wmsout 每 30 秒少两次 404。
- **链路可观测性。** `status.json` 增加主/备隧道明细（端口、peer、
  lastrcv、notsent、backoff、WAN 字节）与相邻采样的上下行速率；服务增加
  `latency_p95_ms`。服务台链路面板直接显示实时吞吐，延迟 tooltip 带 p95。
- **备份状态与权限。** 备份 unit 补 `CAP_DAC_OVERRIDE`，`status.json`
  记录 `last_result` / `last_exit`，失败会在 warnings 中出现，而不是等
  48 小时后的旧归档超时。
- **发布目录收敛。** `deploy/update.sh` 成功后保留最近 8 个 release，
  不再无限增长。
- **主机参数。** 新增 `deploy/sysctl/90-edge.conf`（Fast Open、idle 后
  不重新慢启动、MTU 探测、keepalive、somaxconn）；不重复设置已有的
  BBR/fq。
- **wmsout readiness。** `/var/www/hub` 的 wmsout 项改探
  `http://127.0.0.1:9081/healthz`；公网 `/out/healthz` 显式 404。


## 1.3.1 — 2026-12-12

### 8443 relay auth

- **API bootstrap no longer depends on the tunnel.** `GET/HEAD /?k=…` now
  answers locally with a `wmsk` cookie and a tiny JSON body. Previously only
  browser navigations (`Accept: text/html`) got the cookie; JSON/XHR clients
  were proxied upstream and received only `SESSION-GLES`. Every Android and Go
  client bootstraps with JSON/XHR, so the key was valid while the app reported
  “公网 WMS 鉴权失败（404 或缺少 wmsk）”.
- **`+Set-Cookie`, never `Set-Cookie`.** The auth handler used `header
  Set-Cookie`, which replaces the upstream header. Caddy's additive form keeps
  the WMS `SESSION-GLES` cookie alongside `wmsk`.
- **No anonymous WMS session on bootstrap.** The old proxy path created a new
  `SESSION-GLES` for every key exchange; retries could overwrite the real
  session. The local auth response creates none.
- **8443 has a filtered access log.** Tokens are removed from `uri.query`; Caddy
  redacts cookies and authorization. Auth failures are now diagnosable instead
  of invisible.
- **Exact cookie matching.** `wmsk` is matched as a complete cookie pair, not a
  substring, for `/status`, `/backup` and all proxied traffic.
- **Deploy guard.** `deploy/install.sh` now fails if the API exchange does not
  return `wmsk`, or if browser navigation does not return `303`.

## 1.3.0 — 2026-12-11

### Hub 1.3

- **Icons are content-addressed and actually refresh.** The favicon, Apple
  touch icon, manifest icons and mask icon now use a content-hashed query
  generated at install time. The manifest carries an `id`, separate
  `any`/`maskable`/`monochrome` icons, a 192/512 pair, two shortcuts and
  `launch_handler`. The master art is a new M3E squircle mark shared by the
  header and the installed app, with a full-bleed maskable safe zone and a
  monochrome layer for Android themed icons.
- **Status schema 3.** Adds collector duration/probe count, per-service
  `state_since`/`state_age_s` (initialised from the systemd start time when
  available), 24h latency buckets, `latency_24h_ms` and `latency_recent`,
  backup freshness
  (`count`, `last_at`, `last_age_s`, `timer_active`), certificate issuer,
  swap and inode figures. Existing fields are unchanged.
- **More information per row, less repetition.** A single column header
  replaces per-cell labels on desktop; rows are 78 px, use a 24-slot timeline
  with a visible track, and add a restrained recent-probe latency sparkline
  (24h buckets remain in the JSON). The status
  column now answers “how long has it been like this” (`稳定 4 天`,
  `持续 13 分钟`) instead of repeating the unit state; the unit state remains
  in the tooltip and the accessible name.
- **Overview.** A fifth `最近备份` stat surfaces backup freshness and timer
  state; availability and latency notes identify the worst/slowest service;
  the foot shows collector time and probe count. Alert severity now switches to
  the danger role when a service is down or Caddy/TLS is unhealthy.
- **Layout stability.** The health ribbon is always present (checking, success,
  warning or danger) and keeps its height; the overview foot and live chip have
  stable widths. Data-arrival layout shift is effectively zero (local fixture
  CLS <0.001); live cold-load CLS measured ~0.05–0.06 at 1440 px, with the remaining
  shift coming from the stylesheet arriving after the initial HTML. The desktop
  row minimum rises to 80 px so the skeleton and real rows settle closer.
- **Interaction and accessibility.** Search has a visible clear control and
  keeps the `/` shortcut; filters are 44 px on coarse pointers; the theme
  change uses a small circular View Transition from the button; the
  service-list header is aria-hidden while every row keeps a complete
  `aria-label`. Axe-core is clean at 1440, 768, 390 and 320 px.
- **Mobile/layout.** The 5th stat spans the row as a horizontal strip, the
  service list becomes a compact card at ≤1000 px, the version column drops
  out when it would crowd, and the 320 px overview stays at two columns
  instead of collapsing to a long single column. `scrollbar-gutter` is
  disabled on small screens so the 320/390 px reflow uses the full width.
- **Delivery.** The installer now verifies CSP, manifest JSON, every icon file,
  PNG signatures and the `@hub` path coverage before staging, then injects
  CSS/JS/icon/manifest hashes and checks the manifest/icons through Caddy after
  install. Icon URLs are immutable; `manifest.webmanifest` is revalidated.
- **Operational durability.** `/var/lib/edge` (uptime, stability, restart
  state) is included in backups. `system_snapshot` tolerates platforms without
  `os.getloadavg` and statvfs implementations that report negative inode
  counts. The backup warning distinguishes “timer off” from “timer unknown”,
  and warns when the newest archive is older than 48 hours.
- **Docs**: refreshed screenshots and notes for icon cache refresh on Android
  and iOS.

## 1.2.1 — 2026-12-11

- Keep the hub search field at 16 px on every touch-sized viewport (up to
  1024 px), preventing iOS Safari from zooming the page when search is focused.
  The desktop field keeps the denser 13 px type.

## 1.2.0 — 2026-12-11

- **Hub redesign** around a Material 3 Expressive token system and Apple HIG
  interaction rules: compact overview, a single dense service list, inline
  infrastructure panels, 44 px controls, visible focus, reduced-motion /
  reduced-transparency / increased-contrast support, and a 320 px reflow.
- **More signal, less scrolling**: global 24h availability, mean probe latency,
  tunnel state and certificate runway in one band; services expose latency,
  24h availability, version, systemd state and a 24h availability strip. The
  warning banner now sits directly below the overview, not at the page bottom.
- **Search and filters**: `/` focuses search, `r` refreshes, `Esc` clears; all /
  online / attention / offline filters carry live counts. The last status is
  cached in `localStorage`, renders immediately on repeat visits and is marked
  as cached until the next fetch lands.
- **Performance**: inline pre-paint theme boot (CSP-hashed), no web fonts, no
  new runtime dependencies, skeleton rows that reserve layout before the first
  status response, ETag-revalidated `status.json`, and content-hashed CSS/JS
  served as immutable. HTML remains revalidated; `status.json` is no longer
  fetched with a cache-busting timestamp.
- **Correctness**: `status.json` schema 2 adds weighted
  `summary.availability_24h` and `summary.avg_latency_ms`; the service list
  renders the systemd `unit_active` state that was already collected but never
  shown. Stale collector output, failed fetches and offline state are visually
  distinct from a healthy page.
- **Security**: tighter CSP with `script-src-attr 'none'`, explicit object /
  worker / frame restrictions, and a deploy-time guard that fails the install if
  the inline boot script hash does not match `routes/10-hub.caddy`.
- **Docs**: refreshed dark, light and mobile screenshots; notes for the cache
  and verification model.

## 1.1.0 — 2026-12-11

- **Root is the service hub**: `/` serves the directory, `/status.json` and the
  hub shell; `/hub/*` 308s to `/`. `/chx/*` is the cockpit, `/yuantian/*` stays.
- **CHX moved to `/chx/`**: `routes/30-chx.caddy` strips the prefix; the app
  injects `<base href="/chx/">`, and its manifest, Service Worker, API/SSE and
  CSV links are base-path aware. Old root-scoped CHX workers/caches are cleaned.
- **Explicit 404**: `routes/99-default.caddy` replaces the old CHX catch-all;
  unknown paths no longer render the cockpit SPA.
- **Diagnostics**: `/chx/healthz` and `/chx/api/{health,access,refresh,version}`
  are blocked at the edge alongside the root equivalents.
- **Status**: the TLS probe now fetches `/`; installer health checks `/`,
  `/chx/` and `/yuantian/livez`; `edge add` reserves `/chx/`.

## 1.0.0 — 2026-12-11

First release of the consolidated edge.

- Single-owner `/etc/caddy` layout: global Caddyfile + `routes/` + `apps/`.
- Static service hub at `/hub/` with live status, latency, versions, 24h
  availability, tunnel, certificate and host resource panels.
- `edge` CLI: `validate`, `reload`, `add`, `remove`, `list`, `status`, `check`,
  `doctor`, `cert`, `backup`, `logs`.
- `edge-status.timer`: 30 s parallel probes, 24h hourly ring, 3-failure restart
  with 5-minute cooldown.
- `edge-backup.timer`: daily consistent SQLite + config + secret archive,
  30-day retention, restore hints.
- 8443 relay token moved to `/etc/caddy/edge.env` (0600); browser `?k=`
  navigation is redirected to a clean URL after planting the cookie; API
  clients are unchanged.
- HTTP/3 (h1/h2/h3), baseline security headers, journald access log with the
  relay token filtered.
- Upstream keepalive set to 55 s (below the Node/Python 65 s idle timeout).
- Installer validates before touching production, backs up config, health-checks
  all public routes and rolls Caddy back on failure.
- Hardening: Caddy sandbox (exposure score 8.8 → 3.4), SSH key-only baseline,
  journald 500 MB cap, hostname/kernel removed from the public status file.
- Correctness fixes found by end-to-end tests: private diagnostics must be a
  `handle` before the CHX catch-all; argon2id `basic_auth` needs its algorithm;
  `.webmanifest` needs an explicit content type; backup needs
  `CAP_DAC_READ_SEARCH` to read 0700 app state; the installer's health check
  must not roll back Caddy just because an app is unhealthy.
- `edge add` defaults to `Host: 127.0.0.1:<port>`; `--preserve-host` keeps the
  original Host. Auth is the only private mode; no misleading `--private`.
- Managed route/app pruning (`.edge-managed`) keeps removed built-ins from
  lingering while preserving user routes added by `edge add`.

## 1.0.1 — 2026-12-11

- **8443 relay compression**: zstd/gzip on the warehouse uplink; the uplink is
  the scarce path. PDFs and already-encoded bodies are left alone. Verified
  status JSON 672 B → 465 B gzip.
- Docs: hub screenshot and final hardening notes.
