# 2026-12-12 · 全链路稳定性与协作优化

本文件记录本轮优化的证据、改动、收益与验收方法。所有数字来自现场
`journalctl`、`/var/www/hub/status.json`、`/var/lib/wmslink/*.json` 与
Caddy 访问日志，不是估算。

## 现场证据

### 1. 远天排序台在服务器内部绕公网回环

`/opt/yuantian/current/config.py` 的 `relay` 档案固定为
`https://120.26.241.127:8443`。远天服务在 ECS 本机，因此每个采集请求都：

```
127.0.0.1 -> 公网 IP:8443 (TLS) -> Caddy -> 127.0.0.1:9090 (SSH) -> 仓库 WMS
```

24 小时内 8443 共 **22,462** 个请求、**32.6 MB**；其中
`User-Agent: python-requests/2.32.3`（远天）占绝大多数。Caddy 日志里
24 小时有 **103 × 502、102 × 503、4 × 504、83 × 499**，最近 6 小时的
502 全部来自远天的 `/login` 与 `/wmoutboundhead/list`，响应头均为
`X-Wmslink-State: tunnel-offline`。远天自己的请求超时是 12 s，而 Caddy
的 GET `response_header_timeout` 是 8 s + `lb_try_duration 12s`，慢页面会
触发一次重试并在 12 s 返回 502，形成「隧道明明在线，采集却报网关离线」。

收益：把远天改为本机回环入口后，8443 不再承载这台服务器自己的采集流量，
Caddy 日志、TLS、公网 NAT 回环和 8 s 超时全部从热路径消失；仓库上行只
保留真正的浏览器 / 手机 / 机器人流量。

### 2. edge-status 把「服务降级」当成「采集器失败」

24 小时 `edge-status.service` 有 **156 次** `Failed with result 'exit-code'`。
实际每次都已成功写入 `/var/www/hub/status.json`，只是 `edge check` 在
任一服务 down 时返回 1。systemd 把它记成 unit 失败，`systemctl status`
和日志被污染，真正的采集器故障反而被淹没。

### 3. 同一健康地址被探测两次

`probe_service()` 对 `health` 和 `liveness` 各发一次请求；wmsout 的
`services.json` 里两者都是 `http://127.0.0.1:9081/`，所以每 30 秒白打
两次 404，wmsout 日志里每 30 秒固定出现两条 `GET / 404`。

### 4. CHX 把「已停用的分享」计成失败

线体分享 `9294885d-…` 已从源站删除（源站 404：
`分享信息[...]不存在或已删除`），CHX 正确地停用了线体内容，但日志仍写
`同步 7/10 · 失败 3`，与同一行的 `停用 line` 矛盾。这是统计口径错误，
不是数据错误。

### 5. 发布目录只增不减

服务器上 `edge` 39 个 release、`chx-cockpit` 30 个、`yuantian` 83 个。
每个 release 都是一份完整代码；长期会浪费 inode、拖慢人工排查，也让
「当前版本」更难确认。

### 6. 其它现场卫生

- `/tmp/srv2.py` 两个测试 HTTP 服务（19280/19281）已跑 5 小时以上，是
  调试遗留；同目录还有一批含 WMS 账号/接口调试代码的 `probe*.py`。
- `journalctl` 已占 308 MB（上限 500 MB），主要来自 8443 的全量访问日志。
- 备份当前可用（归档内含 CHX 状态与 yuantian SQLite），但 unit 只给了
  `CAP_DAC_READ_SEARCH`；一次安装期间的旧 unit 曾因 0700 状态目录报
  `PermissionError`。需要把能力补齐并把最后一次备份结果写进状态。

## 改动

### A. edge

1. `lib/edge/status.py`
   - `liveness` 与 `health` 相同时复用同一次探测。
   - 隧道状态增加主/备明细（端口、peer、lastrcv、notsent、backoff、
     WAN 字节、年龄）与基于相邻采样的 `rx_bps` / `tx_bps`。
   - 服务增加 `latency_p95_ms`（最近 24 个采样）。
   - 备份状态增加 `last_result` / `last_exit`，失败时进入 warnings。
2. `lib/edge/cli.py`
   - `edge check --write` 只要状态写成功就返回 0；`--strict` 才按健康
     状态返回非 0。`edge status` 仍严格。
3. `apps/15-wmslink-loopback.caddy`（新增）
   - `http://127.0.0.1:9095` → 9090/9080，保留 Host 为 9095，让 WMS 的
     `/login` 跳转仍落在同一 origin；无 TLS、无公网回环、无 8 s 超时。
   - 给服务器本机消费者（远天、后续脚本）一个稳定的本地入口。
4. `hub/`
   - 链路面板显示主隧道实时下行/上行吞吐。
   - 服务卡片的延迟 tooltip 增加 p95。
5. `systemd/edge-backup.service`
   - 补 `CAP_DAC_OVERRIDE`，保证 0700 状态目录可读。
6. `deploy/update.sh`
   - 成功切换后保留最近 8 个 release，清理更早的版本。
7. `deploy/sysctl/90-edge.conf`
   - 只放已经在现场验证过的低风险项（Fast Open、idle 后不重新慢启动、
     MTU 探测、keepalive）；不重复设置已有的 BBR/fq。

### B. wmslink

1. `cmd/wmsout/main.go`
   - 新增无鉴权 `GET /healthz`，只返回 `ok/version/uptime`，不探测上游，
     不暴露地址；`/api/v1/health` 保持原样。
   - 请求日志只记录非 2xx 或慢请求，去掉每 30 秒两条 404。
2. `scripts/wmsout_deploy.sh` / `scripts/wmslink_selfcheck.sh`
   - 健康检查改用 `/healthz`；公网 `/out/healthz` 在 Caddy 里显式 404，
     避免把内部 readiness 暴露出去。

### C. chx-cockpit

1. `src/poller.js`
   - 分享失效导致的 `skip` 不再计入 `failed`；单独记 `disabled`，日志
     改成「同步 10/10 · 停用 line」，不再自相矛盾。
2. `deploy/update.sh`
   - 成功切换后保留最近 8 个 release。

### D. 服务器现场（不属于仓库代码）

- 远天 `secret.toml` 增加 `origin_profile=auto` +
  `origin_relay=http://127.0.0.1:9095` +
  `origin_intranet=https://120.26.241.127:8443`。主入口走本机 9095，
  只有本机入口失败时才回退到公网 8443（保留容灾，不再承担日常流量）。
- 清理 `/tmp` 调试脚本与 19280/19281 测试服务；手工把 yuantian 历史
  release 收敛到最近 8 个。

## 验收

```sh
# 1. edge 采集器不再因“服务降级”被判失败
systemctl start edge-status && systemctl show edge-status -p Result
# Result=success；status.json 仍如实写 degraded/down

# 2. 本机 WMS 入口与远天
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:9095/login
curl -s http://127.0.0.1:8788/healthz | jq '.origin'
# active=relay，url=http://127.0.0.1:9095；不再出现 8443

# 3. 8443 日志不再被远天刷屏
journalctl -u caddy --since -10min -o cat | grep -c 'python-requests'   # 0
journalctl -u caddy --since -10min -o cat | grep -c 'tunnel-offline'     # 0（无故障时）

# 4. 备份
systemctl start edge-backup && systemctl show edge-backup -p Result
zstd -dc /var/backups/edge/edge-*.tar.zst | tar -tf - | grep orders.sqlite3

# 5. 发布收敛
ls /opt/edge/releases | wc -l        # <= 9
ls /opt/chx-cockpit/releases | wc -l # <= 9
ls /opt/yuantian/releases | wc -l    # <= 9

# 6. 端到端
bash scripts/wmslink_selfcheck.sh    # 0 或 2（仅隧道离线）
curl -sk https://120.26.241.127/chx/healthz
```

## 不做的事

- 不为了「看起来更快」缓存 WMS 的动态接口或会话响应；静态资源缓存需要
  单独的 ETag/授权策略，本轮不引入。
- 不降低远天的 3 s 快速轮询；它只改走本机入口，不牺牲现场实时性。
- 不修改 CHX 线体分享码本身：源站已删除该分享，必须由看板所有者重新
  生成；CHX 已按设计隐藏失效内容，本轮只修正日志口径。
