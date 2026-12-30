# Araea Edge

Debian 边缘路由与运维服务，使用 Caddy、systemd 和定时备份。

## 使用

```sh
sh deploy/update.sh bot HEAD
edge add notes --port 8790 --display-name "Notes" --icon globe --unit notes.service
edge status
edge doctor
edge backup
```

- [部署脚本](deploy/)
- [服务台源码](hub/)
- [Caddy 配置](Caddyfile)
- [许可证](LICENSE)
