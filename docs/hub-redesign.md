# 服务台重构记录

## 设计取舍

这次升级把服务台定义为一个轻量的运行观察面。首屏先回答系统是否正常，再给出服务入口，最后呈现主机、链路和证书细节。视觉语言取了几套成熟系统中适合这个场景的部分。

| 参考系统 | 采用的原则 |
| --- | --- |
| Material 3 Expressive | 用色彩层级和形状差异标记重要状态，动效只服务状态变化 |
| Apple HIG | 先呈现任务所需的关键信息，控制数量保持清晰，操作结果要有回应 |
| Fluent 2 | 以响应式布局适配不同设备，减少视觉噪声，保留熟悉的交互模式 |
| shadcn/ui、MUI、Mantine、Chakra UI、Park UI、daisyUI、Base UI、Ark UI、React Aria | 使用语义 token、键盘可达、明确的状态属性和可组合的基础行为 |

## 方案对比

关键布局做了三个版本的浏览器回放。测试数据固定为当前 `status.json`，视口为 1440 × 1000，暗色主题，动画降级为 reduced motion。

| 方案 | 处理方式 | 页面高度 | 结论 |
| --- | --- | ---: | --- |
| Expressive cards | 大色块、服务卡双列、较强形状对比 | 1185 px | 视觉吸引力强，服务卡需要额外的卡片语义，窄屏和长标题容易破坏对齐 |
| Dense instrument | 极简边框、缩短行高、最大信息密度 | 1171 px | 桌面效率最高，状态层级和触控舒适度不足 |
| Signal surface（采用） | 大状态面板、语义表格、适度留白、移动端堆叠 | 1293 px | 信息层级、触控目标、键盘路径和响应式表现最平衡 |

采用方案仍保留服务表的列结构，因为它让延迟、可用率、版本和入口在一条扫描路径上对齐。移动端自动切换为两行服务条，把状态放在右上角，把延迟和可用率放在第二行。

## 性能结果

本地 Chromium 回放使用同一台设备、同一份状态数据和静态 Python 服务器。数值是单次冷加载结果，重点用于比较方向，不代表公网 SLA。

| 指标 | 2.0.1 | 2.1.0 |
| --- | ---: | ---: |
| DOMContentLoaded | 115.6 ms | 88.1 ms |
| First Contentful Paint | 372 ms | 356 ms |
| Largest Contentful Paint | 372 ms | 356 ms |
| CLS | 0.00210 | 0.00059 |
| 服务行更新 | 每次轮询遍历 | 字段签名不变时跳过 |
| 隐藏标签页刷新 | 仍有周期回调 | 停止时钟和网络调度 |

构建产物保持无运行时依赖。页面继续只加载静态 HTML、CSS、JavaScript、状态 JSON 和图标。构建脚本使用临时文件加原子替换，发布脚本会先构建并检查 `hub/` 是否与提交一致。

## 验证清单

- 320、390、768、1440 px 没有横向溢出
- 暗色和浅色主题通过 axe WCAG 2.0、2.1、2.2 AA 检查
- `/`、Ctrl/⌘ K、Alt+R、Escape、主题切换、筛选、离线提示和缓存恢复均可用
- `prefers-reduced-motion`、`prefers-reduced-transparency`、`prefers-contrast`、forced colors 和打印样式均保留降级路径
- `npm run build`、`node --check hub-src/app.js`、Python 编译检查通过

参考文档

- [Material 3 Expressive 介绍](https://www.youtube.com/watch?v=n17dnMChX14)
- [Apple Human Interface Guidelines 设计原则](https://developer.apple.com/design/human-interface-guidelines/design-principles/)
- [Fluent 2 设计原则](https://fluent2.microsoft.design/design-principles)
- [React Aria 质量原则](https://react-aria.adobe.com/quality)
