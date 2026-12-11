(() => {
  "use strict";

  const REFRESH_MS = 15_000;
  const STATUS_URL = "./status.json";
  const ICONS = new Set(["hub", "chx", "yuantian", "relay", "outbox", "globe"]);
  const LABELS = { up: "在线", degraded: "降级", down: "离线", unknown: "未知" };

  const $ = (id) => document.getElementById(id);
  const fmtTime = new Intl.DateTimeFormat("zh-CN", {
    timeZone: "Asia/Shanghai",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  });
  const fmtShort = new Intl.DateTimeFormat("zh-CN", {
    timeZone: "Asia/Shanghai",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });

  let latest = null;
  let cards = new Map();
  let signature = "";
  let lastFetch = 0;
  let loading = false;

  /* ------------------------------ theme ------------------------------ */

  function preferredTheme() {
    const saved = localStorage.getItem("edge-theme");
    if (saved === "dark" || saved === "light") return saved;
    return window.matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark";
  }

  function applyTheme(theme) {
    document.documentElement.dataset.theme = theme;
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute("content", theme === "light" ? "#f2f5f3" : "#0f1214");
    const button = $("theme");
    const use = button?.querySelector("use");
    if (use) use.setAttribute("href", theme === "light" ? "#i-moon" : "#i-sun");
    if (button) button.setAttribute("aria-label", theme === "light" ? "切换到深色主题" : "切换到浅色主题");
  }

  function toggleTheme() {
    const next = document.documentElement.dataset.theme === "light" ? "dark" : "light";
    localStorage.setItem("edge-theme", next);
    applyTheme(next);
  }

  /* ------------------------------ clock ------------------------------ */

  function tickClock() {
    const clock = $("clock");
    if (clock) clock.textContent = fmtTime.format(new Date());
  }

  /* ------------------------------ helpers ------------------------------ */

  function icon(name) {
    return ICONS.has(name) ? name : "globe";
  }

  function setChip(el, state, text) {
    if (!el) return;
    el.dataset.state = state;
    el.textContent = text;
  }

  function statusText(state) {
    return LABELS[state] || "未知";
  }

  function latencyText(ms) {
    return typeof ms === "number" && Number.isFinite(ms) ? `${ms.toFixed(1)} ms` : "—";
  }

  function uptimeText(value) {
    return typeof value === "number" && Number.isFinite(value) ? `${value.toFixed(1)}%` : "—";
  }

  function versionText(value) {
    if (value === null || value === undefined || value === "") return "—";
    const text = String(value);
    return text.length > 16 ? `${text.slice(0, 15)}…` : text;
  }

  function duration(seconds) {
    if (typeof seconds !== "number" || !Number.isFinite(seconds) || seconds < 0) return "—";
    const days = Math.floor(seconds / 86400);
    const hours = Math.floor((seconds % 86400) / 3600);
    if (days > 0) return `${days} 天 ${hours} 小时`;
    const minutes = Math.floor((seconds % 3600) / 60);
    if (hours > 0) return `${hours} 小时 ${minutes} 分`;
    return `${minutes} 分`;
  }

  function ageText(seconds) {
    if (typeof seconds !== "number" || !Number.isFinite(seconds) || seconds < 0) return "—";
    if (seconds < 60) return `${Math.round(seconds)} 秒前`;
    if (seconds < 3600) return `${Math.round(seconds / 60)} 分钟前`;
    if (seconds < 86400) return `${(seconds / 3600).toFixed(1)} 小时前`;
    return `${(seconds / 86400).toFixed(1)} 天前`;
  }

  function bytes(value) {
    if (typeof value !== "number" || !Number.isFinite(value) || value <= 0) return "—";
    const units = ["B", "KiB", "MiB", "GiB", "TiB"];
    let index = 0;
    let number = value;
    while (number >= 1024 && index < units.length - 1) {
      number /= 1024;
      index += 1;
    }
    return `${number.toFixed(index ? 1 : 0)} ${units[index]}`;
  }

  function setMeter(el, pct, warn = 80, bad = 92) {
    if (!el) return;
    const value = typeof pct === "number" && Number.isFinite(pct) ? Math.max(0, Math.min(100, pct)) : 0;
    el.style.width = `${value}%`;
    el.classList.toggle("is-warn", value >= warn && value < bad);
    el.classList.toggle("is-bad", value >= bad);
  }

  function setText(id, value) {
    const el = $(id);
    if (el) el.textContent = value;
  }

  /* ------------------------------ rendering ------------------------------ */

  function cardSignature(services) {
    return services.map((item) => item.id).join("|");
  }

  function makeCard(service) {
    const template = $("service-template");
    const node = template.content.firstElementChild.cloneNode(true);
    const use = node.querySelector(".service-icon use");
    if (use) use.setAttribute("href", `#i-${icon(service.icon)}`);
    const link = node.querySelector(".service-open");
    const url = service.url;
    if (url) {
      link.href = url;
      if (service.id === "hub") {
        link.textContent = "当前页";
        link.setAttribute("aria-disabled", "true");
      } else if (service.auth) {
        link.textContent = "需登录";
      } else if (service.public === false) {
        link.textContent = "需凭据";
      }
      link.append(document.createTextNode(" "));
      const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
      svg.setAttribute("aria-hidden", "true");
      const arrow = document.createElementNS("http://www.w3.org/2000/svg", "use");
      arrow.setAttribute("href", "#i-arrow");
      svg.append(arrow);
      link.append(svg);
    } else {
      link.removeAttribute("href");
      link.textContent = "仅 API";
      link.setAttribute("aria-disabled", "true");
    }
    const bars = node.querySelector(".uptime-bars");
    for (let i = 0; i < 24; i += 1) bars.append(document.createElement("span"));
    return node;
  }

  function updateCard(node, service) {
    const state = service.status || "unknown";
    node.dataset.status = state;
    const use = node.querySelector(".service-icon use");
    if (use) use.setAttribute("href", `#i-${icon(service.icon)}`);
    const name = node.querySelector(".service-name");
    name.textContent = service.name || service.id;
    const desc = node.querySelector(".service-desc");
    desc.textContent = service.desc || "";
    const pill = node.querySelector(".status-pill");
    pill.querySelector("span").textContent = statusText(state);
    const latency = node.querySelector(".service-latency");
    latency.textContent = latencyText(service.latency_ms);
    const uptime = node.querySelector(".service-uptime");
    uptime.textContent = uptimeText(service.uptime_24h);
    const version = node.querySelector(".service-version");
    version.textContent = versionText(service.version);
    version.title = service.version ? String(service.version) : "";
    const detail = node.querySelector(".service-detail");
    detail.textContent = service.detail || (state === "up" ? "运行正常" : "—");
    detail.title = service.detail || "";

    const bars = node.querySelectorAll(".uptime-bars span");
    const buckets = Array.isArray(service.uptime_buckets) ? service.uptime_buckets : [];
    bars.forEach((bar, index) => {
      const value = buckets[index];
      if (typeof value !== "number" || !Number.isFinite(value)) {
        bar.style.setProperty("--h", "10%");
        bar.style.setProperty("--bar", "var(--faint)");
        bar.style.opacity = "0.35";
        return;
      }
      bar.style.setProperty("--h", `${Math.max(8, value)}%`);
      bar.style.setProperty("--bar", value >= 90 ? "var(--accent)" : value >= 60 ? "var(--warn)" : "var(--bad)");
      bar.style.opacity = "";
      bar.title = `${value}%`;
    });
  }

  function renderServices(services) {
    const grid = $("service-grid");
    const next = cardSignature(services);
    if (next !== signature) {
      signature = next;
      cards = new Map();
      grid.replaceChildren();
      services.forEach((service) => {
        const node = makeCard(service);
        cards.set(service.id, node);
        grid.append(node);
      });
    }
    services.forEach((service) => {
      const node = cards.get(service.id);
      if (node) updateCard(node, service);
    });
    if (!services.length) {
      grid.innerHTML = '<p class="service-detail">还没有服务。用 <code>edge add</code> 添加一个。</p>';
    }
  }

  function renderSummary(data) {
    const summary = data.summary || {};
    const services = Array.isArray(data.services) ? data.services : [];
    const up = Number(summary.up || 0);
    const degraded = Number(summary.degraded || 0);
    const down = Number(summary.down || 0);
    const total = Number(summary.total || services.length || 0);
    setText("up-count", String(up));
    setText("total-count", String(total));

    let state = "unknown";
    let text = "读取中";
    if (down > 0) {
      state = "down";
      text = `${down} 项离线`;
    } else if (degraded > 0) {
      state = "degraded";
      text = `${degraded} 项降级`;
    } else if (up > 0 && up === total) {
      state = "up";
      text = "全部在线";
    } else if (total === 0) {
      state = "unknown";
      text = "尚无服务";
    }
    const chip = $("overall");
    setChip(chip, state, text);

    const parts = [`${up} 在线`];
    if (degraded) parts.push(`${degraded} 降级`);
    if (down) parts.push(`${down} 离线`);
    if (summary.unknown) parts.push(`${summary.unknown} 未知`);
    const meta = $("summary-meta");
    const age = Math.max(0, Math.floor(Date.now() / 1000 - Number(data.generated_at || 0)));
    if (age > 90) {
      meta.textContent = `状态文件已 ${duration(age)}未更新 · ${parts.join(" · ")}`;
      chip.dataset.state = "degraded";
    } else {
      meta.textContent = parts.join(" · ");
    }
    $("pulse").style.setProperty("--pulse-color", state === "down" ? "var(--bad)" : state === "degraded" ? "var(--warn)" : "var(--ok)");
    $("pulse").style.visibility = state === "unknown" ? "hidden" : "visible";
    const generatedAt = Number(data.generated_at);
    if (Number.isFinite(generatedAt) && generatedAt > 0) {
      setText("generated", `采集 ${fmtShort.format(new Date(generatedAt * 1000))}`);
    }
  }

  function renderPanels(data) {
    const system = data.system || {};
    const caddy = data.caddy || {};
    const tunnel = data.tunnel || {};

    setText("system-host", system.host || "—");
    setText("system-load", `${system.load1 ?? "—"} / ${system.cpu ?? "—"} 核`);
    setText("system-mem", `${system.mem_pct ?? "—"}% · ${bytes(system.mem_used)} / ${bytes(system.mem_total)}`);
    setText("system-disk", `${system.disk_pct ?? "—"}% · ${bytes(system.disk_free)} 可用`);
    setMeter($("system-load-bar"), typeof system.load1 === "number" && system.cpu ? (system.load1 / system.cpu) * 100 : 0, 70, 90);
    setMeter($("system-mem-bar"), system.mem_pct, 80, 92);
    setMeter($("system-disk-bar"), system.disk_pct, 80, 92);
    setText("system-foot", `${system.cpu || "—"} 核 · 已运行 ${duration(system.uptime_s)}`);

    const tunnelState = tunnel.state || "unknown";
    setChip($("link-state"), tunnelState, tunnelState === "down" ? "中断" : tunnelState === "unknown" ? "未知" : tunnelState === "degraded" ? "备用" : "在线");
    setText("link-primary", tunnel.primary === "up" ? "在线" : tunnel.primary === "down" ? "离线" : "未知");
    setText("link-backup", tunnel.backup === "up" ? "在线" : tunnel.backup === "down" ? "离线" : "未知");
    setText("link-client", tunnel.client_version || "—");
    setText("link-report", ageText(tunnel.client_last_report_age_s));
    setText("link-foot", tunnel.verdict || tunnel.intranet || "等待隧道状态");

    const certDays = caddy.cert_days;
    setText("security-cert", typeof certDays === "number" ? `${certDays.toFixed(1)} 天` : "—");
    setText("security-tls", caddy.tls || "—");
    const h3 = caddy.h3_listener ? (caddy.alt_svc ? "已启用" : "监听中") : "未启用";
    setText("security-h3", h3);
    setText("security-caddy", caddy.version || "—");
    setChip($("security-state"), caddy.status || "unknown", caddy.status === "up" ? "正常" : caddy.status === "degraded" ? "注意" : "异常");
    setText(
      "security-foot",
      caddy.cert_not_after ? `证书到期 ${caddy.cert_not_after}${caddy.alt_svc ? ` · ${caddy.alt_svc}` : ""}` : "TLS 探测失败",
    );

    const warnings = Array.isArray(data.warnings) ? data.warnings : [];
    const box = $("warnings");
    const list = $("warning-list");
    setText("warning-count", String(warnings.length));
    list.replaceChildren(...warnings.map((item) => {
      const li = document.createElement("li");
      li.textContent = item;
      return li;
    }));
    box.hidden = warnings.length === 0;
  }

  function render(data) {
    latest = data;
    const services = Array.isArray(data.services) ? data.services : [];
    renderServices(services);
    renderSummary(data);
    renderPanels(data);
    setText("last-updated", `更新 ${fmtTime.format(new Date())}`);
    const edge = data.edge || {};
    setText("edge-version", edge.version ? `v${edge.version}` : "—");
    setText("hostname", edge.host || "—");
    document.body.dataset.connected = "true";
  }

  function fail(reason) {
    const chip = $("overall");
    setChip(chip, "down", "读取失败");
    const meta = $("summary-meta");
    meta.textContent = latest
      ? `无法读取最新状态（${reason}），以下为上次结果`
      : `无法读取 status.json（${reason}）`;
    const pulse = $("pulse");
    pulse.style.setProperty("--pulse-color", "var(--bad)");
    pulse.style.visibility = latest ? "visible" : "hidden";
  }

  async function refresh() {
    if (loading) return;
    loading = true;
    const button = $("refresh");
    button?.classList.add("is-busy");
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 6000);
    try {
      const response = await fetch(`${STATUS_URL}?t=${Date.now()}`, {
        cache: "no-store",
        signal: controller.signal,
        headers: { Accept: "application/json" },
      });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const data = await response.json();
      render(data);
      lastFetch = Date.now();
    } catch (error) {
      fail(error.name === "AbortError" ? "超时" : error.message);
    } finally {
      clearTimeout(timer);
      loading = false;
      button?.classList.remove("is-busy");
    }
  }

  function schedule() {
    window.setInterval(() => {
      if (document.visibilityState === "visible") refresh();
    }, REFRESH_MS);
  }

  function clearLegacyChxShell() {
    if (!("serviceWorker" in navigator)) return;
    navigator.serviceWorker.getRegistrations().then((regs) => {
      for (const reg of regs) {
        const script = reg.active?.scriptURL || reg.waiting?.scriptURL || reg.installing?.scriptURL || "";
        if (new URL(reg.scope).pathname === "/" && script.endsWith("/sw.js")) {
          reg.unregister().catch(() => {});
        }
      }
    }).catch(() => {});
    if ("caches" in window) {
      caches.keys()
        .then((keys) => Promise.all(keys.filter((key) => key.startsWith("chx-cockpit-shell-")).map((key) => caches.delete(key))))
        .catch(() => {});
    }
  }

  function init() {
    clearLegacyChxShell();
    applyTheme(preferredTheme());
    tickClock();
    window.setInterval(tickClock, 1000);
    $("theme")?.addEventListener("click", toggleTheme);
    $("refresh")?.addEventListener("click", refresh);
    document.addEventListener("visibilitychange", () => {
      if (document.visibilityState === "visible" && Date.now() - lastFetch > REFRESH_MS) refresh();
    });
    window.matchMedia("(prefers-color-scheme: light)").addEventListener("change", () => {
      if (!localStorage.getItem("edge-theme")) applyTheme(preferredTheme());
    });
    refresh();
    schedule();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init, { once: true });
  } else {
    init();
  }
})();
