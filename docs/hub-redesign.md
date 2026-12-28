# 服务台 v3 重构记录

## 目标与标尺

服务台是每天多次打开的运行观察面，用户只关心三件事：**是否正常、哪里需要看、从哪进入**。
v3 以最终体验为唯一标尺，不再保留 2.x 的多层 CSS 覆盖与客户端渲染路径：设计系统重新选型，
图标重绘，页面改为采集器服务端渲染的单文件文档，客户端只做增量补丁。

## 设计系统选型

参考 2026–2027 年的主流系统，取各自最适合"运行控制台"的部分，而不是整套引入：

| 参考系统 | 采用的部分 |
| --- | --- |
| shadcn/ui v4（Base UI / React Aria 底座） | OKLCH 语义 token、radius 尺度、`data-tone` / `data-state`、源码自有 |
| Material 3 Expressive | 色调化主面板、spring 动效曲线（`linear()`）、强调型标题字阶、胶囊分段筛选、按状态着色的脉冲环 |
| Apple HIG / Liquid Glass | 清晰优先的层级；Liquid Glass 只用于功能性吸顶栏，不进入内容层；44 px 触控友好、透明/动态/对比降级 |
| Carbon / Spectrum | 等宽数字、五格遥测轨、24 槽可用率条、迷你曲线、环形证书表、状态不只靠颜色 |
| GOV.UK / React Aria / Base UI | 直白的状态结论、可见焦点、live region 播报、真实 `aria-pressed` 开关、键盘快捷键 |
| Vercel / Geist 式克制 | 安静的铬件、等宽微标签、留白 |

## 页面三方向实测对比

同一份状态数据、同一组视口（1440×1000 桌面、390×844 手机、明暗双主题），在 headless
Chromium 中截图回放：

| 方案 | 处理方式 | 优点 | 问题 | 结论 |
| --- | --- | --- | --- | --- |
| A · Liquid Aurora | 大面积毛玻璃、深空极光背景、超大状态标题、服务双列卡片、全 SVG 发光环 | 第一眼冲击最强、主题氛围浓 | 内容层叠玻璃违反 HIG 功能层原则且低端机模糊代价高；双列卡片降低扫读效率；手机端卡片信息溢出；首屏更长 | 否 |
| B · Field Console | 扁平点阵底、等宽仪表、5 格数字块、密集表格、编号分节（01/02） | 桌面信息密度与精确感最高 | 气质偏冷；手机端需要推倒重来另一套卡片且原型即出现挤压；浅色主题色块沉重 | 否 |
| **C · Porcelain & Abyss（采用）** | 吸顶玻璃栏 + 圆角观测面板（大标题 + 状态结论 + 五段脉冲环 + 五格遥测轨）+ 语义服务表 + 三张仪器面板；实色表面，仅 header 使用模糊 | 信息层级、触控目标、扫读路径、明暗双主题与 320–1440 响应式最均衡；绘制成本最低 | — | **采用** |

最终版在 C 的基础上补强：健康时不渲染"运行正常"横幅（结论已在首屏，避免重复占位）；
告警时出现带"定位"的警示条；24 小时条改为 4 条 SVG 路径（DOM 更少、可缩放）；证书表盘与
系统计量条同样使用 SVG 几何属性，页面中没有任何内联 `style` 属性，因此 CSP 可以同时
`style-src-attr 'none'` 与 `script-src-attr 'none'`。

## 图标三方向实测对比

在 16 / 32 / 48 / 192 / 512 px、浏览器明暗标签栏、iOS 圆角遮罩、Android 圆形/圆角矩形遮罩、
adaptive 72/108 可见区、monochrome 主题图标下逐一回放：

| 方案 | 描述 | 16 px 标签页 | PWA 安装 | 结论 |
| --- | --- | --- | --- | --- |
| A · Deep Signal A | 深海墨绿底 + 薄荷渐变 A + 信号点（2.2.0 思路的加粗版） | 暗色标签栏上偏暗，16 px 发灰 | 大图沉稳但启动器识别度一般 | 否 |
| **B · Mint Tile Ink A（采用）** | 明亮薄荷渐变方牌 + 深墨 A + 信号点 | 明暗标签栏都清晰、辨识度高 | 启动器中最醒目；全出血不透明底，遮罩安全 | **采用** |
| C · Orbital A | 外环轨道 + 内 A + 轨道节点 | 16 px 环与 A 糊在一起 | 圆形遮罩下外环被裁切、缩小后失效 | 否 |

同时比较了 B 的两个变体：信号点放在 A 上部三角内（16 px 显乱）与去掉信号点（只剩普通 A，
失去识别点）。定稿采用信号点在横杠下方的 B，并单独绘制 32 网格的 `favicon.svg` 用于标签页。

PWA logo 准确性保障：

- `icon.svg` 全出血不透明方牌，**不预切圆角**；派生 `any` / `apple-touch-icon` / `maskable`
  全部落为不透明 RGB / 256 色调色板 PNG（无 alpha 通道），启动器不可能看到白角或透明边；
- `icon-maskable.svg` 将标记整体缩放 0.82，脚本逐像素断言所有墨色像素都在 80% 安全圆内
  （实际最大半径 38.3% < 40%）；Chrome 将其映射为 Android adaptive 图标时自动留出
  约 15.5% 边距；
- `icon-monochrome.svg` 为白色剪影 + 透明底，使用同样的 0.82 安全缩放，Android 13+ 主题图标
  不会裁切；
- `favicon.ico` 含 16/32/48 三帧，补齐根路径 `/favicon.ico` 探测；`favicon.svg` 在
  16 px 下笔画更实；
- manifest 的 `background_color` / `theme_color` 取图标墨色 `#05201e`，启动屏与任务切换器
  与图标一致；`any` / `maskable` / `monochrome` 分开声明；所有图标 URL 带 `?v=<icon_hash>`，
  配合相对 `id` / `start_url` / `scope`。

## 架构重构

- **视图模型（schema 5）**：`lib/edge/view.py` 把采集器原始数据转成可直接显示的文档；所有
  文案、色调、脉冲环 dash 几何、24 槽条路径与 sparkline 路径都在 Python 侧计算一次。
- **服务端渲染**：`edge check --write` 每 30 秒写 `status.json` 后，立即由
  `lib/edge/render.py` 用 `/var/www/hub/shell.html` 渲染并原子替换 `index.html`。
- **单文件 shell**：`npm run build` 用 esbuild 压缩 CSS/JS 并内联，连同 374 字节的主题
  引导脚本一起进入 `hub/shell.html`；哈希后的图标与 manifest 链接写死在 shell 内；CSP 的
  style/script sha256 自动写回 `routes/10-hub.caddy`。
- **微型客户端**：`hub-src/app.js` 只负责下一次轮询后的字段级补丁、主题切换、搜索/筛选、
  键盘快捷键、离线与过期提示；首屏不请求 `status.json`，Disable JavaScript 时页面仍完整可读。
- **契约自动化**：`npm run verify` 与 `deploy/install.sh` 重新计算图标哈希、manifest 哈希、
  CSP 哈希与 SSR 标记，并重渲染 demo 页面比对字节；`deploy/update.sh` 同时检查 `hub/` 与
  `routes/10-hub.caddy` 是否与提交一致。

## 性能结果

同一台设备、同一份数据、本地 headless Chromium，三次运行取中位数（手机档：390×844、
CPU 4×、100 ms RTT、2 Mbps）：

| 指标 | 2.2.0 | 3.0.0 |
| --- | ---: | ---: |
| 首屏关键请求 | 4 | **1** |
| 关键传输（zstd） | 24.4 KB | **17.5 KB** |
| 页面数据就绪 · 桌面 | 342 ms | **135 ms** |
| 页面数据就绪 · 手机慢网 | 613 ms | **208 ms** |
| FCP · 桌面 | 376 ms | **268 ms** |
| FCP · 手机慢网 | 632 ms | **536 ms** |
| CLS | 0.000–0.050 | **0** |
| DOM 节点 | 578 | **472** |
| JS 堆 | 1193 KB | **932 KB** |
| 客户端脚本（压缩前 / gzip） | 31.3 / 10.8 KB | **13.8 / 5.5 KB** |
| 样式（压缩前 / gzip） | 33.5 / 7.4 KB | **27.0 / 6.6 KB** |
| 图标资产总量 | 203 KB | **108 KB** |
| 无 JS 首屏 | 仅占位 | **完整实时页面** |

结构性跃迁：首屏从"拉 HTML/CSS/JS → 再取 status.json → 客户端解析并构建大量节点"变为
"一个已经含数据的 HTML"，客户端首屏渲染工作量为 0；图表几何、文案与状态色全部前移到
30 秒一次的服务端渲染（Python 渲染约 1–2 ms）。

## 验证清单

- `npm test`：语法检查、图标生成与校验、构建、资产契约（CSP / manifest / SSR / 预算）全部通过
- 端到端 32 项交互检查通过：筛选、搜索、`/` 聚焦、明暗切换、告警增量补丁、恢复、断网失败与恢复
- axe-core 4.10.2 WCAG 2.0/2.1/2.2 AA：真实页面明暗主题与 390 px 均 **0 violations**
  （装饰性渐变伪元素为 incomplete，平底回放复核同样 0 violations）
- 320 / 390 / 768 / 1440 px、明暗主题、告警/离线状态截图复核；无横向溢出
- 禁用 JavaScript 截图复核：首屏含完整数据
- 线上验证：CSP 生效无控制台错误，`/`、`/status.json`、`/manifest.webmanifest`、全部图标 200

## 参考

- [Material 3 Expressive](https://m3.material.io/blog/2026-wrapped) · [Compose Material 3 1.5 stable](https://m3.material.io/blog/compose-material-3-is-stable)
- [Apple HIG — Adopting Liquid Glass](https://developer.apple.com/cn/documentation/technologyoverviews/adopting-liquid-glass) · [HIG Design Principles](https://developer.apple.com/design/human-interface-guidelines/design-principles/)
- [shadcn/ui changelog](https://ui.shadcn.com/docs/changelog) · [React Aria quality](https://react-aria.adobe.com/quality)
- [W3C Web App Manifest](https://www.w3.org/TR/2026/WD-appmanifest-20260324/) · maskable safe zone / Chromium WebAPK scaling
- [Fluent 2 design principles](https://fluent2.microsoft.design/design-principles)
