# 服务台 v3 重构记录

## 目标与标尺

服务台是每天多次打开的运行观察面，用户只关心三件事：**是否正常、哪里需要看、从哪进入**。
v3 以最终体验为唯一标尺，不再保留 2.x 的多层 CSS 覆盖与客户端渲染路径：设计系统重新选型，
图标重绘，页面改为采集器服务端渲染的单文件文档，客户端只做增量补丁。

3.1.0 进一步重绘 logo（`极光星夜 A`，取代 3.0 的薄荷方牌）并加入自动休眠的元旦节日层。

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

## 图标实测对比（3.1.0 定稿：极光星夜 A）

3.0 的「薄荷底 + 墨色 A + 圆点」在 16 px 下醒目，但大面积高饱和薄荷在页头里偏轻、偏"糖果"，
少了一点运行台应有的夜色与质感。3.1.0 以「跨年星夜」为母题重新绘制，并在同一套对比图上实测
（16/32/48/192/512 px、明暗标签栏、iOS 圆角、Android 圆形 / 圆角 / maskable、monochrome）：

| 方案 | 描述 | 16 px 标签页 | 启动器 | 结论 |
| --- | --- | --- | --- | --- |
| 3.0 Mint Tile | 明亮薄荷方牌 + 墨色 A + 圆点 | 清晰但偏糖果色 | 醒目但质感平 | 淘汰 |
| **3.1 Aurora Starlight A（采用）** | 深海夜空方牌：墨蓝渐变 + 左上薄荷 / 右上紫罗兰极光 + 底部暖金余晖 + 1px 高光描边；A 为薄荷 → 冰蓝 → 淡紫渐变，节点改为金色四角星（3.1.1 页头缩至 28 px，3.1.2 起母版内标记缩放 0.78、maskable 缩放 0.66 留出充足呼吸边距） | 暗色标签栏上由描边与极光托出轮廓，A 与金星清晰分离 | 深色底在启动器中沉稳，金星与极光提供记忆点，与页面夜景一致 | **采用** |
| Porcelain Prism | 瓷白底 + 墨色 A + 金 / 紫星 | 明暗都清晰 | 干净但更像文档图标，夜间气质弱 | 备选 |
| Orbit A | 深底 + 环轨 + A + 星 | 环轨在 16 px 糊成斜线 | 圆形遮罩裁切环轨 | 淘汰 |

执行细节：

- 专用 32 网格 `favicon.svg`：A 加粗至 4 单位、四角星放大，16 px 下" A + 金星"仍可分辨；
  `favicon.ico` 含 16/32/48 三帧。
- `icon-maskable.svg` 标记缩放 0.66（Chrome 映射到 Android adaptive 后约占可见半径的 74%，
  安装后的应用图标不再顶边）；`generate-icons.py` 以 `<!--mark:start-->…<!--mark:end-->`
  标记渲染纯背景图，与完整图逐像素求差定位全部标记像素并断言落入 40% 安全圆（实测最大半径
  32.1%），同时用 0.95 / 1.0 缩放作越界负例自检。
- 不透明图标（`any` / `apple-touch-icon` / `maskable`）先断言全不透明再量化为 256 色无 alpha
  的调色板 PNG；`monochrome` 与 `mask-icon` 为 A + 四角星剪影。
- manifest `background_color` / `theme_color` 改为夜空底色 `#081120`，`mask-icon` 着色
  `#7cd8f5`；图标集总量 111 KB（2.2.0 为 203 KB，3.0 为 108 KB）。

## 元旦 2027 节日层（不重排页面，只加小装饰）

菜单式的红灯笼、彩带、礼花都不适合运行台。节日层沿用新 logo 的「星夜极光 + 金色星芒」，
由视图模型 `holiday_view()` 按 UTC+8 在 12/27–1/6 自动激活，通过 `body[data-holiday="newyear"]`
显隐，节后无需发版自动休眠：

- **首屏烟花**：脉冲环外侧一圈 1.5px 金色细线射线（主 / 次两级透明度）与 6 颗四角星，
  星点以 3.8s 错峰闪烁、射线 7s 缓慢呼吸；位于 hero 负 z-index 层，不遮挡环与文字，≤900px 隐藏；
- **「✦ 2027 元旦」徽章**：标题上方眉题末尾的香槟金胶囊，浅色 / 深色主题各有独立金色 token，
  对比度通过 axe 审核；≤420px 自动收紧字号与间距；
- **页脚「✦ 2027 · 新年快乐」**：金色小字，移动端自然换行；
- **暖金极光**：页面左下角一层极淡的暖金径向渐变，与夜空 logo 的底部余晖呼应；
- 全部装饰默认 `display:none`，仅在数据属性存在时显现；`prefers-reduced-motion` 下静止，
  打印时隐藏，不影响任何功能区域、搜索、筛选、告警与增量补丁。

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

| 指标 | 2.2.0 | 3.1.0 |
| --- | ---: | ---: |
| 首屏关键请求 | 4 | **1** |
| 关键传输（zstd） | 24.4 KB | **18.7 KB** |
| 页面数据就绪 · 桌面 | 342 ms | **186 ms** |
| 页面数据就绪 · 手机慢网 | 613 ms | **198 ms** |
| FCP · 桌面 | 376 ms | **276 ms** |
| FCP · 手机慢网 | 632 ms | **468 ms** |
| CLS | 0.000–0.050 | **0** |
| DOM 节点 | 578 | **497** |
| JS 堆 | 1193 KB | **932 KB** |
| 客户端脚本（压缩前 / gzip） | 31.3 / 10.8 KB | **13.8 / 5.5 KB** |
| 样式（压缩前 / gzip） | 33.5 / 7.4 KB | **29.1 / 7.0 KB** |
| 图标资产总量 | 203 KB | **111 KB** |
| 无 JS 首屏 | 仅占位 | **完整实时页面** |

结构性跃迁：首屏从"拉 HTML/CSS/JS → 再取 status.json → 客户端解析并构建大量节点"变为
"一个已经含数据的 HTML"，客户端首屏渲染工作量为 0；图表几何、文案与状态色全部前移到
30 秒一次的服务端渲染（Python 渲染约 1–2 ms）。

## 验证清单

- `npm test`：语法检查、图标生成与校验、构建、资产契约（CSP / manifest / SSR / 预算）全部通过
- 端到端 32 项交互检查通过：筛选、搜索、`/` 聚焦、明暗切换、告警增量补丁、恢复、断网失败与恢复
- axe-core 4.10.2 WCAG 2.0/2.1/2.2 AA：真实页面明暗主题与 390 px 均 **0 violations**
  （装饰性渐变伪元素为 incomplete，平底回放复核同样 0 violations）
- 320 / 390 / 768 / 1440 px、明暗主题、告警/离线状态与节日层截图复核；无横向溢出
- 节日层节外渲染（3 月快照）无 `data-holiday`、无未解析占位符，装饰默认隐藏
- 禁用 JavaScript 截图复核：首屏含完整数据
- 线上验证：CSP 生效无控制台错误，`/`、`/status.json`、`/manifest.webmanifest`、全部图标 200

## 参考

- [Material 3 Expressive](https://m3.material.io/blog/2026-wrapped) · [Compose Material 3 1.5 stable](https://m3.material.io/blog/compose-material-3-is-stable)
- [Apple HIG — Adopting Liquid Glass](https://developer.apple.com/cn/documentation/technologyoverviews/adopting-liquid-glass) · [HIG Design Principles](https://developer.apple.com/design/human-interface-guidelines/design-principles/)
- [shadcn/ui changelog](https://ui.shadcn.com/docs/changelog) · [React Aria quality](https://react-aria.adobe.com/quality)
- [W3C Web App Manifest](https://www.w3.org/TR/2026/WD-appmanifest-20260324/) · maskable safe zone / Chromium WebAPK scaling
- [Fluent 2 design principles](https://fluent2.microsoft.design/design-principles)
