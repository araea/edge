# Araea Edge

单机云服务器的边缘路由与运维层：Caddy 对外服务，单文件服务台由采集器每 30 秒服务端渲染，定时备份

## 安装

需要 Debian 13、Caddy 2.11+、systemd 与 SSH 别名 `bot`。

```sh
sh deploy/update.sh bot HEAD
```

## 使用

```sh
edge add notes --port 8790 --display-name "Notes" --icon globe --unit notes.service
edge status
edge doctor
edge backup
```

端口：`443` 服务台与应用路由，`8443` WMS 公网中继，`9095` 本机中继。

[运维](docs/operations.md) · [服务台](docs/hub.md) · [v3 重构记录](docs/hub-redesign.md) · [安全](docs/security.md)
