(() => {
  "use strict";

  const REFRESH_MS = 15_000;
  const FETCH_TIMEOUT = 6_000;
  const STALE_AFTER_S = 90;
  const STATUS_URL = "./status.json";
  const THEME_KEY = "edge-theme";
  const CACHE_KEY = "edge-status-v3";
  const THEME_COLORS = { light: "#f3f0e9", dark: "#191a1c" };
  const ICONS = new Set(["hub", "chx", "yuantian", "relay", "outbox", "globe"]);

  const STATUS = {
    up: { label: "在线", tone: "success" },
    degraded: { label: "降级", tone: "warning" },
    down: { label: "离线", tone: "danger" },
    unknown: { label: "未知", tone: "neutral" },
  };
  const TUNNEL = {
    up: { label: "在线", tone: "success" },
    degraded: { label: "备用", tone: "warning" },
    down: { label: "中断", tone: "danger" },
    unknown: { label: "未知", tone: "neutral" },
  };

  const $ = (id) => document.getElementById(id);
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");

  const fmtClock = new Intl.DateTimeFormat("zh-CN", {
    timeZone: "Asia/Shanghai",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  });
  const fmtDateTime = new Intl.DateTimeFormat("zh-CN", {
    timeZone: "Asia/Shanghai",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
  const fmtHour = new Intl.DateTimeFormat("zh-CN", {
    timeZone: "Asia/Shanghai",
    hour: "2-digit",
    hour12: false,
  });

  let latest = null;
  let latestTag = null;
  let latestFetchedAt = 0;
  let lastFetch = 0;
  let loading = false;
  let cards = new Map();
  let serviceData = new Map();
  let signature = null;
  let filter = "all";
  let query = "";
  let lastStateKey = "";
  let lastAnnouncement = "";

  /* ------------------------------ theme ------------------------------ */

  function safeRead(key) {
    try {
      return localStorage.getItem(key);
    } catch {
      return null;
    }
  }

  function safeWrite(key, value) {
    try {
      localStorage.setItem(key, value);
    } catch {
      /* storage may be disabled */
    }
  }

  function systemTheme() {
    return window.matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark";
  }

  function storedTheme() {
    const value = safeRead(THEME_KEY);
    return value === "light" || value === "dark" ? value : null;
  }

  function currentTheme() {
    return document.documentElement.dataset.theme === "light" ? "light" : "dark";
  }

  function applyTheme(theme, { persist = false } = {}) {
    document.documentElement.dataset.theme = theme;
    const color = THEME_COLORS[theme] || THEME_COLORS.dark;
    for (const meta of document.querySelectorAll('meta[name="theme-color"]')) meta.content = color;
    if (persist) safeWrite(THEME_KEY, theme);

    const button = $("theme");
    if (!button) return;
    const use = button.querySelector("use");
    if (use) use.setAttribute("href", theme === "light" ? "#i-moon" : "#i-sun");
    const label = theme === "light" ? "切换到深色主题" : "切换到浅色主题";
    button.setAttribute("aria-label", label);
    button.title = label;
  }

  function toggleTheme(event) {
    const next = currentTheme() === "light" ? "dark" : "light";
    const update = () => applyTheme(next, { persist: true });
    if (document.startViewTransition && !reducedMotion.matches) {
      const root = document.documentElement;
      const rect = event?.currentTarget?.getBoundingClientRect?.();
      const x = rect ? rect.left + rect.width / 2 : (event?.clientX ?? window.innerWidth - 44);
      const y = rect ? rect.top + rect.height / 2 : (event?.clientY ?? 44);
      root.style.setProperty("--vt-x", `${Math.round(x)}px`);
      root.style.setProperty("--vt-y", `${Math.round(y)}px`);
      document.startViewTransition(update);
    } else {
      update();
    }
  }

  /* ------------------------------ clock ------------------------------ */

  function tickClock() {
    if (document.hidden) return;
    const clock = $("clock");
    if (clock) clock.textContent = fmtClock.format(new Date());
  }

  /* ------------------------------ helpers ------------------------------ */

  function num(value) {
    return typeof value === "number" && Number.isFinite(value) ? value : null;
  }

  function clamp(value, min = 0, max = 100) {
    return Math.min(max, Math.max(min, value));
  }

  function setText(id, value) {
    const node = $(id);
    if (node) node.textContent = value;
  }

  function setTone(node, tone) {
    if (!node) return;
    if (tone && tone !== "neutral") node.dataset.tone = tone;
    else delete node.dataset.tone;
  }

  function setStatusChip(node, state, text) {
    if (!node) return;
    node.dataset.state = state;
    node.textContent = text;
  }

  function setLiveChip(text, tone) {
    const chip = $("live-chip");
    if (!chip) return;
    chip.dataset.tone = tone || "neutral";
    setText("live-chip-text", text);
  }

  function statusMeta(state) {
    return STATUS[state] || STATUS.unknown;
  }

  function tunnelMeta(state) {
    return TUNNEL[state] || TUNNEL.unknown;
  }

  function iconName(value) {
    return ICONS.has(value) ? value : "globe";
  }

  function latencyText(value) {
    const ms = num(value);
    if (ms === null) return "—";
    if (ms >= 1000) return `${(ms / 1000).toFixed(2)} s`;
    return `${ms.toFixed(1)} ms`;
  }

  function pctText(value) {
    const pct = num(value);
    return pct === null ? "—" : `${pct.toFixed(1)}%`;
  }

  function versionText(value) {
    if (value === null || value === undefined || value === "") return "—";
    const text = String(value);
    return text.length > 18 ? `${text.slice(0, 17)}…` : text;
  }

  function fullVersion(value) {
    return value === null || value === undefined || value === "" ? "" : String(value);
  }

  function duration(seconds) {
    const value = num(seconds);
    if (value === null || value < 0) return "—";
    const days = Math.floor(value / 86400);
    const hours = Math.floor((value % 86400) / 3600);
    const minutes = Math.floor((value % 3600) / 60);
    if (days > 0) return `${days} 天 ${hours} 小时`;
    if (hours > 0) return `${hours} 小时 ${minutes} 分`;
    return `${minutes} 分`;
  }

  function ageText(seconds) {
    const value = num(seconds);
    if (value === null || value < 0) return "—";
    if (value < 5) return "刚刚";
    if (value < 60) return `${Math.round(value)} 秒前`;
    if (value < 3600) return `${Math.round(value / 60)} 分钟前`;
    if (value < 86400) return `${(value / 3600).toFixed(1)} 小时前`;
    return `${(value / 86400).toFixed(1)} 天前`;
  }

  function shortAge(seconds) {
    const value = num(seconds);
    if (value === null || value < 0) return "—";
    if (value < 60) return `${Math.max(0, Math.round(value))} 秒`;
    if (value < 3600) return `${Math.round(value / 60)} 分钟`;
    if (value < 86400) return `${(value / 3600).toFixed(1)} 小时`;
    return `${(value / 86400).toFixed(1)} 天`;
  }

  function compactDuration(seconds) {
    const value = num(seconds);
    if (value === null || value < 0) return "—";
    if (value < 60) return "刚刚";
    if (value < 3600) return `${Math.max(1, Math.round(value / 60))} 分钟`;
    if (value < 86400) return `${Math.floor(value / 3600)} 小时`;
    const days = Math.floor(value / 86400);
    return days < 100 ? `${days} 天` : `${Math.floor(days / 30)} 个月`;
  }

  function shortName(service) {
    const name = String(service?.name || service?.id || "").trim();
    return name.split("·")[0].trim() || name || "—";
  }

  function extremeService(services, key, mode = "max") {
    let best = null;
    for (const service of services) {
      const value = num(service?.[key]);
      if (value === null) continue;
      if (!best || (mode === "max" ? value > best.value : value < best.value)) best = { service, value };
    }
    return best;
  }

  function sparkPath(buckets) {
    if (!Array.isArray(buckets) || buckets.length < 2) return null;
    const values = buckets.map((value) => num(value));
    const points = values.map((value, index) => ({ value, index })).filter((point) => point.value !== null);
    if (points.length < 2) return null;
    const min = Math.min(...points.map((point) => point.value));
    const max = Math.max(...points.map((point) => point.value));
    const flat = max === min;
    const range = max - min || 1;
    return points
      .map((point, index) => {
        const x = 1 + (point.index / Math.max(1, values.length - 1)) * 62;
        const y = flat ? 8 : 14 - ((point.value - min) / range) * 12;
        return `${index === 0 ? "M" : "L"}${x.toFixed(1)} ${y.toFixed(1)}`;
      })
      .join(" ");
  }

  function renderSpark(svg, buckets) {
    if (!svg) return;
    const path = svg.querySelector("path");
    const d = sparkPath(buckets);
    if (!d) {
      svg.hidden = true;
      path?.removeAttribute("d");
      return;
    }
    svg.hidden = false;
    path?.setAttribute("d", d);
  }

  function bytes(value) {
    const size = num(value);
    if (size === null || size <= 0) return "—";
    const units = ["B", "KiB", "MiB", "GiB", "TiB"];
    let index = 0;
    let number = size;
    while (number >= 1024 && index < units.length - 1) {
      number /= 1024;
      index += 1;
    }
    return `${number.toFixed(index ? 1 : 0)} ${units[index]}`;
  }

  function rateText(value) {
    const rate = num(value);
    if (rate === null || rate < 0) return "—";
    if (rate < 1024) return `${Math.round(rate)} B/s`;
    return `${bytes(rate)}/s`;
  }

  function statusAge(data) {
    const generated = num(data?.generated_at);
    if (generated === null || generated <= 0) return null;
    return Math.max(0, Date.now() / 1000 - generated);
  }

  function parseTunnelUptime(value) {
    if (typeof value !== "string") return null;
    const match = value.match(/(\d+(?:\.\d+)?)%/);
    return match ? Number(match[1]) : null;
  }

  function formatCertDate(value) {
    if (!value) return "—";
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return String(value);
    return fmtDateTime.format(date);
  }

  function toneForPct(value, warn, bad) {
    if (value === null) return "neutral";
    if (value >= bad) return "danger";
    if (value >= warn) return "warning";
    return "neutral";
  }

  function formatGenerated(value) {
    const generated = num(value);
    if (generated === null || generated <= 0) return "—";
    return fmtClock.format(new Date(generated * 1000));
  }

  /* ------------------------------ cache ------------------------------ */

  function validPayload(data) {
    return Boolean(
      data &&
        typeof data === "object" &&
        Array.isArray(data.services) &&
        data.summary &&
        typeof data.summary === "object",
    );
  }

  function readCache() {
    const raw = safeRead(CACHE_KEY);
    if (!raw) return null;
    try {
      const item = JSON.parse(raw);
      if (!item || !validPayload(item.data)) return null;
      return {
        data: item.data,
        fetchedAt: num(item.fetchedAt) || 0,
      };
    } catch {
      return null;
    }
  }

  function writeCache(data, fetchedAt) {
    try {
      localStorage.setItem(CACHE_KEY, JSON.stringify({ fetchedAt, data }));
    } catch {
      /* quota or private mode */
    }
  }

  /* ------------------------------ overview ------------------------------ */

  function overallState(summary, total) {
    if (total <= 0) return "unknown";
    if (num(summary.down) > 0) return "down";
    if (num(summary.degraded) > 0) return "degraded";
    if (num(summary.unknown) > 0) return "unknown";
    return num(summary.up) >= total ? "up" : "degraded";
  }

  function overallText(state, summary) {
    if (state === "down") return `${num(summary.down) || 0} 项离线`;
    if (state === "degraded") return `${num(summary.degraded) || 0} 项降级`;
    if (state === "unknown") {
      const unknown = num(summary.unknown) || 0;
      return unknown > 0 ? `${unknown} 项未知` : "尚无服务";
    }
    return "全部在线";
  }

  function renderScore(services) {
    const track = $("score-track");
    if (!track) return;
    const next = services.map((item) => `${item.status || "unknown"}`).join("|");
    if (track.dataset.signature === next) return;
    track.dataset.signature = next;
    const fragment = document.createDocumentFragment();
    const rows = services.length ? services : [{ status: "unknown" }];
    rows.forEach((item) => {
      const bar = document.createElement("span");
      const tone = statusMeta(item.status).tone;
      if (tone !== "neutral") bar.dataset.tone = tone;
      fragment.append(bar);
    });
    track.replaceChildren(fragment);
  }

  function renderOverview(data, { cached = false } = {}) {
    const summary = data.summary || {};
    const services = Array.isArray(data.services) ? data.services : [];
    const total = num(summary.total) ?? services.length;
    const up = num(summary.up) ?? 0;
    const degraded = num(summary.degraded) ?? 0;
    const down = num(summary.down) ?? 0;
    const unknown = num(summary.unknown) ?? 0;
    const age = statusAge(data);
    const stale = age !== null && age > STALE_AFTER_S;
    const state = overallState(summary, total);

    setText("up-count", String(up));
    setText("total-count", String(total));
    setText("service-count", String(total));
    const chipState = stale ? "degraded" : state;
    const chipText = stale ? "状态过期" : overallText(state, summary);
    setStatusChip($("overall"), chipState, chipText);
    setTone($("live-chip"), statusMeta(chipState).tone);
    setLiveChip(chipText, statusMeta(chipState).tone);

    const overview = $("overview");
    if (overview) overview.dataset.state = chipState;
    renderScore(services);

    const parts = [];
    if (up) parts.push(`${up} 在线`);
    if (degraded) parts.push(`${degraded} 降级`);
    if (down) parts.push(`${down} 离线`);
    if (unknown) parts.push(`${unknown} 未知`);
    if (!parts.length) parts.push("尚无服务");

    let meta = parts.join(" · ");
    if (age !== null) {
      meta += stale
        ? ` · 状态文件 ${shortAge(age)}未更新`
        : ` · 采集于 ${ageText(age)}`;
    }
    if (cached) meta = `上次结果 · ${meta}`;
    setText("summary-meta", meta);

    const availability =
      num(summary.availability_24h) ??
      (() => {
        const values = services
          .map((item) => num(item.uptime_24h))
          .filter((value) => value !== null);
        return values.length ? values.reduce((a, b) => a + b, 0) / values.length : null;
      })();
    const worstAvailability = extremeService(services, "uptime_24h", "min");
    setText("stat-availability", pctText(availability));
    setText(
      "stat-availability-note",
      worstAvailability
        ? `最低 ${shortName(worstAvailability.service)} ${pctText(worstAvailability.value)}`
        : "等待采集",
    );
    setTone($("stat-availability-item"), availability !== null && availability < 95 ? "danger" : availability !== null && availability < 99 ? "warning" : "neutral");

    const latencies = services.map((item) => num(item.latency_ms)).filter((value) => value !== null);
    const averageLatency = latencies.length ? latencies.reduce((a, b) => a + b, 0) / latencies.length : null;
    const slowest = extremeService(services, "latency_ms", "max");
    setText("stat-latency", latencyText(averageLatency));
    setText(
      "stat-latency-note",
      slowest ? `最慢 ${shortName(slowest.service)} ${latencyText(slowest.value)}` : "等待探测",
    );
    setTone($("stat-latency-item"), averageLatency !== null && averageLatency > 500 ? "danger" : averageLatency !== null && averageLatency > 100 ? "warning" : "neutral");

    const tunnel = data.tunnel || {};
    const tunnelInfo = tunnelMeta(tunnel.state || "unknown");
    setText("stat-tunnel", tunnelInfo.label);
    setText("stat-tunnel-note", `主 ${tunnelMeta(tunnel.primary || "unknown").label} · 备 ${tunnelMeta(tunnel.backup || "unknown").label}`);
    setTone($("stat-tunnel-item"), tunnelInfo.tone);

    const caddy = data.caddy || {};
    const certDays = num(caddy.cert_days);
    setText("stat-cert", certDays === null ? "—" : `${certDays.toFixed(1)} 天`);
    setText("stat-cert-note", caddy.cert_not_after ? `至 ${formatCertDate(caddy.cert_not_after)}` : "TLS 探测失败");
    setTone($("stat-cert-item"), certDays === null ? "neutral" : certDays < 2 ? "danger" : certDays < 4 ? "warning" : "success");

    const backup = data.backup && typeof data.backup === "object" ? data.backup : null;
    const backupAge = num(backup?.last_age_s);
    const backupCount = num(backup?.count) || 0;
    const backupTimer = backup?.timer_active ?? null;
    if (!backup) {
      setText("stat-backup", "—");
      setText("stat-backup-note", "等待采集");
      setTone($("stat-backup-item"), "neutral");
    } else {
      setText("stat-backup", backupAge === null ? "—" : `${shortAge(backupAge)}前`);
      const noteParts = [backupCount ? `${backupCount} 份` : "尚未创建"];
      noteParts.push(backupTimer === true ? "定时器正常" : backupTimer === false ? "定时器停用" : "定时器未知");
      setText("stat-backup-note", noteParts.join(" · "));
      const backupTone =
        backupTimer === false || (backupAge !== null && backupAge > 72 * 3600)
          ? "danger"
          : backupTimer === null || backupAge === null || (backupAge !== null && backupAge > 36 * 3600)
            ? "warning"
            : "success";
      setTone($("stat-backup-item"), backupTone);
      const item = $("stat-backup-item");
      if (item) {
        item.title = backup.last_at
          ? `最近备份 ${fmtDateTime.format(new Date(backup.last_at * 1000))}`
          : "尚无备份归档";
      }
    }

    setText("last-updated", latestFetchedAt ? `更新 ${fmtClock.format(new Date(latestFetchedAt))}` : "尚未更新");
    setText("generated", caddy ? `采集 ${formatGenerated(data.generated_at)}` : "—");
    const collector = data.collector && typeof data.collector === "object" ? data.collector : null;
    const durationMs = num(collector?.duration_ms);
    setText(
      "collector-meta",
      durationMs === null
        ? "—"
        : `${num(collector?.probes) || services.length} 项 · ${Math.round(durationMs)} ms`,
    );
  }

  /* ------------------------------ alerts ------------------------------ */

  function renderAlerts(value, tone = "warning", success = null) {
    const warnings = Array.isArray(value) ? value.filter((item) => typeof item === "string" && item.trim()) : [];
    const box = $("alerts");
    const list = $("warning-list");
    if (!box || !list) return;
    const hasWarnings = warnings.length > 0;
    const successTone = success?.tone || "success";
    box.dataset.tone = hasWarnings ? tone : successTone;
    setText("alerts-title", hasWarnings ? "需要注意" : (success?.title || "运行正常"));
    setText("warning-count", String(warnings.length));
    const count = $("warning-count");
    if (count) count.hidden = !hasWarnings;
    const iconUse = box.querySelector(".alerts-icon use");
    const useAlert = hasWarnings || successTone === "warning" || successTone === "danger";
    if (iconUse) iconUse.setAttribute("href", useAlert ? "#i-alert" : "#i-check");
    const fragment = document.createDocumentFragment();
    (hasWarnings ? warnings : [success?.text || "所有服务在线，无告警"]).forEach((item) => {
      const li = document.createElement("li");
      li.textContent = item;
      fragment.append(li);
    });
    list.replaceChildren(fragment);
    const target = latest?.services?.find((s) => s.status === "down")
      || latest?.services?.find((s) => s.status !== "up");
    const locate = $("locate");
    locate.hidden = !target || !hasWarnings;
    if (!locate.hidden) {
      locate.dataset.id = target.id;
      locate.setAttribute("aria-label", `定位到${target.name}`);
    }
    box.hidden = false;
  }

  /* ------------------------------ services ------------------------------ */

  function cardSignature(services) {
    return services.map((item) => `${item.id}:${item.url || ""}:${item.public ? 1 : 0}:${item.auth ? 1 : 0}`).join("|");
  }

  function buildCard(service) {
    const template = $("service-template");
    if (!template) return null;
    const fragment = template.content.cloneNode(true);
    const row = fragment.querySelector(".service-row");
    let link = fragment.querySelector(".service-link");
    if (!service.url) {
      const staticLink = document.createElement("div");
      staticLink.className = `${link.className} is-static`;
      staticLink.innerHTML = link.innerHTML;
      row.replaceChild(staticLink, link);
      link = staticLink;
    }
    const strip = link.querySelector(".uptime-strip");
    for (let index = 0; index < 24; index += 1) {
      const bar = document.createElement("span");
      bar.setAttribute("aria-hidden", "true");
      strip.append(bar);
    }
    row.dataset.id = service.id;
    return { row, link };
  }

  function stateNote(service) {
    if (service.unit_active === false) return { text: "unit 未运行", tone: "danger" };
    const status = service.status || "unknown";
    const age = num(service.state_age_s);
    if (age !== null) {
      if (status === "up") return { text: age < 60 ? "刚刚恢复" : `稳定 ${compactDuration(age)}`, tone: "neutral" };
      if (status === "degraded") return { text: age < 60 ? "刚刚降级" : `持续 ${compactDuration(age)}`, tone: "warning" };
      if (status === "down") return { text: age < 60 ? "刚刚离线" : `持续 ${compactDuration(age)}`, tone: "danger" };
      return { text: age < 60 ? "刚刚变化" : `持续 ${compactDuration(age)}`, tone: "neutral" };
    }
    if (service.id === "hub") return { text: "静态页面", tone: "neutral" };
    if (service.unit_active === true) return { text: "unit 运行中", tone: "success" };
    if (service.kind === "relay") return { text: "外部链路", tone: "neutral" };
    return { text: "", tone: "neutral" };
  }

  function unitTitle(service) {
    if (!service.unit) return service.kind === "relay" ? "外部隧道链路" : "";
    const active = service.unit_active === true ? "运行中" : service.unit_active === false ? "未运行" : "状态未知";
    return `${service.unit} · ${active}`;
  }

  function serviceAction(service) {
    if (!service.url) return "仅 API";
    if (service.id === "hub") return "当前页";
    if (service.auth) return "需登录";
    if (service.public === false) return "需凭据";
    return "打开";
  }

  function pathLabel(service) {
    if (service.path) return service.path;
    if (service.url) {
      try {
        const url = new URL(service.url, window.location.href);
        if (url.port) return `:${url.port}`;
        if (url.pathname && url.pathname !== "/") return url.pathname;
      } catch {
        /* keep fallback */
      }
    }
    return service.kind === "api" ? "API" : "";
  }

  function updateCard(entry, service) {
    const state = service.status || "unknown";
    const info = statusMeta(state);
    const { row, link } = entry;
    row.dataset.status = state;

    const use = link.querySelector(".service-icon use");
    if (use) use.setAttribute("href", `#i-${iconName(service.icon)}`);

    const name = service.name || service.id;
    const desc = service.desc || "";
    const path = pathLabel(service);
    const action = serviceAction(service);
    const version = versionText(service.version);
    const latency = latencyText(service.latency_ms);
    const uptime = pctText(service.uptime_24h);
    const note = stateNote(service);

    const nameNode = link.querySelector(".service-name");
    nameNode.textContent = name;
    nameNode.title = name;
    const pathNode = link.querySelector(".service-path");
    pathNode.textContent = path;
    pathNode.hidden = !path;
    const descNode = link.querySelector(".service-desc");
    descNode.textContent = desc;
    descNode.title = desc;

    const detailNode = link.querySelector(".service-detail");
    const showDetail = Boolean(service.detail) && (state === "degraded" || state === "down");
    detailNode.textContent = showDetail ? service.detail : "";
    detailNode.hidden = !showDetail;

    const pill = link.querySelector(".status-pill");
    pill.querySelector("span").textContent = info.label;
    const unitNode = link.querySelector(".service-unit");
    unitNode.textContent = note.text;
    unitNode.hidden = !note.text;
    unitNode.title = unitTitle(service);
    setTone(unitNode, note.tone);

    link.querySelector(".service-latency b").textContent = latency;
    link.querySelector(".service-uptime b").textContent = uptime;
    const recentLatency = Array.isArray(service.latency_recent) ? service.latency_recent : null;
    const sparkData =
      state === "down" || num(service.latency_ms) === null
        ? null
        : recentLatency && recentLatency.length >= 2
          ? recentLatency
          : service.latency_buckets;
    renderSpark(link.querySelector(".spark"), sparkData);
    const latencyCell = link.querySelector(".service-latency");
    if (latencyCell) {
      const avg24 = latencyText(service.latency_24h_ms);
      const p95 = latencyText(service.latency_p95_ms);
      latencyCell.title =
        recentLatency && recentLatency.length >= 2
          ? `最近 ${recentLatency.length} 次探测 · p95 ${p95} · 24h 平均 ${avg24}`
          : `p95 ${p95} · 24h 平均 ${avg24}`;
    }
    const versionNode = link.querySelector(".service-version b");
    versionNode.textContent = version;
    versionNode.title = fullVersion(service.version);

    const actionNode = link.querySelector(".service-action-text");
    actionNode.textContent = action;

    if (link.tagName === "A") {
      link.href = service.url;
      if (service.id === "hub") link.setAttribute("aria-current", "page");
      else link.removeAttribute("aria-current");
    }
    link.classList.toggle("is-static", !service.url);

    const labelParts = [name, info.label];
    if (desc) labelParts.push(desc);
    if (path) labelParts.push(`路径 ${path}`);
    if (service.detail && (state === "degraded" || state === "down")) labelParts.push(service.detail);
    if (note.text) labelParts.push(note.text);
    if (latency !== "—") labelParts.push(`延迟 ${latency}`);
    if (uptime !== "—") labelParts.push(`24 小时可用率 ${uptime}`);
    if (version !== "—") labelParts.push(`版本 ${version}`);
    labelParts.push(action === "打开" ? "打开链接" : action);
    link.setAttribute("aria-label", labelParts.join("，"));

    const strip = link.querySelector(".uptime-strip");
    const bars = strip.querySelectorAll("span");
    const buckets = Array.isArray(service.uptime_buckets) ? service.uptime_buckets : [];
    const generated = num(service.uptime_reference_at) ?? num(latest?.generated_at);
    bars.forEach((bar, index) => {
      const value = num(buckets[index]);
      if (value === null) {
        bar.dataset.level = "empty";
        bar.title = "无数据";
        return;
      }
      const level = value >= 90 ? "good" : value >= 60 ? "warn" : "bad";
      bar.dataset.level = level;
      const date = generated === null ? null : new Date((generated - (23 - index) * 3600) * 1000);
      const hour = date ? fmtHour.format(date) : "—";
      bar.title = `${hour} 时 · ${value}%`;
    });
    strip.title = service.uptime_24h !== null && service.uptime_24h !== undefined
      ? `过去 24 小时可用率 ${uptime}`
      : "过去 24 小时暂无完整数据";
  }

  function renderSkeletons() {
    const list = $("service-list");
    if (!list || list.querySelector(".service-row")) return;
    const placeholder = $("list-placeholder");
    if (placeholder) placeholder.hidden = true;
    list.setAttribute("aria-busy", "true");
    const fragment = document.createDocumentFragment();
    for (let index = 0; index < 5; index += 1) {
      const row = document.createElement("li");
      row.className = "service-row skeleton-row";
      row.setAttribute("aria-hidden", "true");
      row.innerHTML = '<div class="service-link"><span class="skeleton-icon"></span><span class="skeleton-main"><span class="skeleton-line skeleton-line-title"></span><span class="skeleton-line skeleton-line-desc"></span></span><span class="skeleton-bar"></span><span class="skeleton-arrow"></span></div>';
      fragment.append(row);
    }
    list.append(fragment);
  }

  function clearSkeletons() {
    document.querySelectorAll(".skeleton-row").forEach((row) => row.remove());
    const list = $("service-list");
    if (list) list.removeAttribute("aria-busy");
  }

  function renderServices(services) {
    const list = $("service-list");
    const placeholder = $("list-placeholder");
    if (!list) return;
    list.removeAttribute("aria-busy");
    const next = cardSignature(services);
    if (next !== signature) {
      const focusedId = document.activeElement?.closest?.(".service-row")?.dataset.id || "";
      signature = next;
      cards = new Map();
      serviceData = new Map();
      list.querySelectorAll(".service-row").forEach((row) => row.remove());
      if (!services.length) {
        if (placeholder) {
          placeholder.textContent = "还没有服务。用 edge add 添加一个。";
          placeholder.hidden = false;
        }
      } else if (placeholder) {
        placeholder.hidden = true;
      }
      const fragment = document.createDocumentFragment();
      services.forEach((service) => {
        const entry = buildCard(service);
        if (!entry) return;
        cards.set(service.id, entry);
        fragment.append(entry.row);
      });
      list.append(fragment);
      if (focusedId && cards.has(focusedId)) cards.get(focusedId).link.focus({ preventScroll: true });
    }

    services.forEach((service) => {
      serviceData.set(service.id, service);
      const entry = cards.get(service.id);
      if (entry) updateCard(entry, service);
    });
    applyFilters();
  }

  function matchesFilter(service) {
    const state = service.status || "unknown";
    if (filter === "up" && state !== "up") return false;
    if (filter === "attention" && state !== "degraded" && state !== "unknown") return false;
    if (filter === "down" && state !== "down") return false;
    if (!query) return true;
    const haystack = [
      service.name,
      service.id,
      service.desc,
      service.path,
      service.detail,
      service.kind,
      service.version,
      service.url,
      statusMeta(state).label,
    ]
      .filter(Boolean)
      .join(" ")
      .toLocaleLowerCase("zh-CN");
    return haystack.includes(query);
  }

  function applyFilters() {
    updateSearchClear();
    const services = Array.from(serviceData.values());
    const counts = {
      all: services.length,
      up: services.filter((item) => (item.status || "unknown") === "up").length,
      attention: services.filter((item) => ["degraded", "unknown"].includes(item.status || "unknown")).length,
      down: services.filter((item) => (item.status || "unknown") === "down").length,
    };
    document.querySelectorAll(".filter").forEach((button) => {
      const key = button.dataset.filter;
      const value = button.querySelector("span");
      if (value) value.textContent = String(counts[key] ?? 0);
      button.setAttribute("aria-pressed", key === filter ? "true" : "false");
    });

    let visible = 0;
    cards.forEach((entry, id) => {
      const service = serviceData.get(id);
      if (!service) {
        entry.row.hidden = true;
        return;
      }
      const match = matchesFilter(service);
      entry.row.hidden = !match;
      if (match) visible += 1;
    });

    const list = $("service-list");
    const placeholder = $("list-placeholder");
    const empty = $("list-empty");
    if (!services.length) {
      if (list) list.hidden = false;
      if (placeholder) placeholder.hidden = false;
      if (empty) empty.hidden = true;
    } else if (visible === 0) {
      if (list) list.hidden = true;
      if (placeholder) placeholder.hidden = true;
      if (empty) empty.hidden = false;
    } else {
      if (list) list.hidden = false;
      if (placeholder) placeholder.hidden = true;
      if (empty) empty.hidden = true;
    }

    if (query || filter !== "all") {
      const text = visible === 0 ? "没有匹配的服务" : `显示 ${visible} / ${services.length} 个服务`;
      announce(text);
    }
  }

  /* ------------------------------ infrastructure ------------------------------ */

  function setGauge(node, value, tone, label) {
    if (!node) return;
    const pct = clamp(value ?? 0);
    node.style.setProperty("--gauge-value", pct.toFixed(1));
    setTone(node, tone);
    if (label) node.setAttribute("aria-label", label);
  }

  function setMetricTone(node, tone) {
    if (!node) return;
    if (tone && tone !== "neutral") node.dataset.tone = tone;
    else delete node.dataset.tone;
  }

  function renderPanels(data) {
    const system = data.system || {};
    const caddy = data.caddy || {};
    const tunnel = data.tunnel || {};

    setText("system-host", system.host || "—");
    const cpu = num(system.cpu) || 1;
    const load = num(system.load1);
    const loadPct = load === null ? 0 : clamp((load / cpu) * 100);
    setText("system-load-value", load === null ? "—" : load.toFixed(2));
    setText("system-load-note", `${cpu} 核`);
    setGauge($("gauge-load"), loadPct, toneForPct(loadPct, 70, 90), `1 分钟负载 ${load === null ? "未知" : load.toFixed(2)}，共 ${cpu} 核`);

    const memPct = num(system.mem_pct);
    setText("system-mem-value", memPct === null ? "—" : `${Math.round(memPct)}%`);
    setText("system-mem-note", system.mem_used ? `${bytes(system.mem_used)} 已用` : "—");
    setGauge(
      $("gauge-mem"),
      memPct,
      toneForPct(memPct, 80, 92),
      `内存使用率 ${memPct === null ? "未知" : memPct.toFixed(1) + "%"}，已用 ${bytes(system.mem_used)} / ${bytes(system.mem_total)}`,
    );

    const diskPct = num(system.disk_pct);
    setText("system-disk-value", diskPct === null ? "—" : `${Math.round(diskPct)}%`);
    setText("system-disk-note", `${bytes(system.disk_free)} 可用`);
    setGauge($("gauge-disk"), diskPct, toneForPct(diskPct, 80, 90), `磁盘使用率 ${diskPct === null ? "未知" : diskPct.toFixed(1) + "%"}`);
    const swapPct = num(system.swap_pct);
    const inodePct = num(system.disk_inode_pct);
    const systemExtras = [];
    if (swapPct !== null) systemExtras.push(`Swap ${Math.round(swapPct)}%`);
    if (inodePct !== null) systemExtras.push(`inode ${Math.round(inodePct)}%`);
    setText(
      "system-foot",
      `L5 ${num(system.load5)?.toFixed(2) ?? "—"} · L15 ${num(system.load15)?.toFixed(2) ?? "—"} · ${systemExtras.join(" · ")}${systemExtras.length ? " · " : ""}已运行 ${duration(system.uptime_s)}`,
    );

    const tunnelState = tunnel.state || "unknown";
    const tunnelInfo = tunnelMeta(tunnelState);
    setStatusChip($("link-state"), tunnelState, tunnelInfo.label);
    const primary = tunnelMeta(tunnel.primary || "unknown");
    const backup = tunnelMeta(tunnel.backup || "unknown");
    setText("link-primary", primary.label);
    setText("link-backup", backup.label);
    setMetricTone($("link-primary"), primary.tone);
    setMetricTone($("link-backup"), backup.tone);
    setText("link-client", tunnel.client_version || "—");
    setText("link-report", tunnel.client_last_report_age_s === null || tunnel.client_last_report_age_s === undefined ? "—" : ageText(tunnel.client_last_report_age_s));
    const tunnelUptime = parseTunnelUptime(tunnel.uptime_24h);
    setText("link-uptime", tunnelUptime === null ? "—" : `${tunnelUptime.toFixed(1)}%`);
    const uptimeNode = $("link-uptime");
    if (uptimeNode) uptimeNode.title = tunnel.uptime_24h || "";
    const primaryTraffic = tunnel.traffic?.primary || {};
    const rxRate = num(primaryTraffic.rx_bps);
    const txRate = num(primaryTraffic.tx_bps);
    setText(
      "link-rate",
      rxRate === null && txRate === null
        ? "—"
        : `${rateText(rxRate)} ↓ · ${rateText(txRate)} ↑`,
    );
    const rateNode = $("link-rate");
    if (rateNode) {
      rateNode.title = [
        num(primaryTraffic.rx_bytes) === null ? null : `本轮累计下行 ${bytes(primaryTraffic.rx_bytes)}`,
        num(primaryTraffic.tx_bytes) === null ? null : `上行 ${bytes(primaryTraffic.tx_bytes)}`,
        tunnel.traffic?.sampled_at ? `采样 ${formatGenerated(tunnel.traffic.sampled_at)}` : null,
      ].filter(Boolean).join(" · ");
    }
    const verdict = tunnel.intranet || tunnel.verdict || "等待隧道状态";
    setText("link-foot", verdict);
    const foot = $("link-foot");
    if (foot) foot.title = [tunnel.verdict, tunnel.intranet, tunnel.checked_at].filter(Boolean).join(" · ");

    const caddyState = caddy.status === "up" ? "up" : caddy.status === "degraded" ? "degraded" : "down";
    setStatusChip($("security-state"), caddyState, caddyState === "up" ? "正常" : caddyState === "degraded" ? "注意" : "异常");
    const certDays = num(caddy.cert_days);
    const certTone = certDays === null ? "neutral" : certDays < 2 ? "danger" : certDays < 4 ? "warning" : "success";
    setText("security-cert", certDays === null ? "—" : certDays.toFixed(1));
    setText("security-cert-note", caddy.cert_not_after ? `至 ${formatCertDate(caddy.cert_not_after)}` : "证书信息不可用");
    setGauge($("gauge-cert"), certDays === null ? 0 : certDays >= 7 ? 100 : (certDays / 7) * 100, certTone, `证书剩余 ${certDays === null ? "未知" : certDays.toFixed(1) + " 天"}`);
    setText("security-tls", caddy.tls || "—");
    const tlsNode = $("security-tls");
    if (tlsNode) tlsNode.title = caddy.cipher || "";
    const h3 = caddy.h3_listener ? (caddy.alt_svc ? "已启用" : "监听中") : "未启用";
    setText("security-h3", h3);
    setMetricTone($("security-h3"), caddy.h3_listener ? "success" : "warning");
    setText("security-caddy", caddy.version || "—");
    setText("security-issuer", caddy.cert_issuer || "—");
    const issuerNode = $("security-issuer");
    if (issuerNode) issuerNode.title = caddy.cert_issuer || "";
    setText(
      "security-foot",
      caddy.cert_not_after
        ? `${formatCertDate(caddy.cert_not_after)} · ${caddy.cipher || "—"} · ${num(caddy.probe_ms) === null ? "—" : num(caddy.probe_ms).toFixed(1) + " ms"}`
        : caddy.error || "TLS 探测失败",
    );
  }

  /* ------------------------------ status render ------------------------------ */

  function updateDocumentTitle() {
    const summary = latest?.summary || {};
    const down = num(summary.down) || 0;
    const degraded = num(summary.degraded) || 0;
    const prefix = down > 0 ? `(${down}) ` : degraded > 0 ? `(${degraded}) ` : "";
    document.title = `${prefix}Araea · 服务台`;
  }

  function announce(message) {
    const node = $("service-announcer");
    if (!node || message === lastAnnouncement) return;
    lastAnnouncement = message;
    node.textContent = message;
  }

  function render(data, { cached = false } = {}) {
    latest = data;
    if (!cached) latestFetchedAt = Date.now();
    const services = Array.isArray(data.services) ? data.services : [];
    const counts = data.summary || {};
    const caddyState = data.caddy?.status;
    const alertTone = (num(counts.down) || 0) > 0 || (caddyState && caddyState !== "up") ? "danger" : "warning";
    const unknownCount = num(counts.unknown) || 0;
    const totalCount = num(counts.total) ?? services.length;
    const successInfo =
      totalCount === 0
        ? { title: "尚无服务", text: "用 edge add 添加第一个服务", tone: "neutral" }
        : unknownCount > 0
          ? { title: "状态待确认", text: `${unknownCount} 项服务状态未知`, tone: "warning" }
          : { title: "运行正常", text: "所有服务在线，无告警", tone: "success" };
    renderOverview(data, { cached });
    renderAlerts(data.warnings, alertTone, successInfo);
    renderServices(services);
    renderPanels(data);

    const edge = data.edge || {};
    const version = edge.version ? String(edge.version) : "";
    setText("edge-version", version ? `v${version.replace(/^v/i, "")}` : "—");
    setText("hostname", edge.host || "—");

    const summary = data.summary || {};
    const warningKey = Array.isArray(data.warnings) ? data.warnings.join("|") : "";
    const stateKey = `${overallState(summary, num(summary.total) ?? services.length)}|${summary.up || 0}|${summary.degraded || 0}|${summary.down || 0}|${summary.unknown || 0}|${warningKey}`;
    if (stateKey !== lastStateKey) {
      lastStateKey = stateKey;
      const bits = [];
      if (num(summary.up)) bits.push(`${summary.up} 在线`);
      if (num(summary.degraded)) bits.push(`${summary.degraded} 降级`);
      if (num(summary.down)) bits.push(`${summary.down} 离线`);
      if (num(summary.unknown)) bits.push(`${summary.unknown} 未知`);
      const warnings = Array.isArray(data.warnings) ? data.warnings : [];
      if (warnings.length) bits.push(`${warnings.length} 项需注意`);
      if (bits.length) announce(`状态更新：${bits.join("，")}`);
    }

    updateDocumentTitle();
    document.body.dataset.connection = cached ? "cached" : "online";
    const liveChip = $("live-chip");
    if (liveChip) liveChip.dataset.loading = cached ? "true" : "false";
    if (!cached) lastFetch = Date.now();
  }

  /* ------------------------------ fetch lifecycle ------------------------------ */

  function setBusy(busy) {
    loading = busy;
    const button = $("refresh");
    if (button) {
      button.classList.toggle("is-busy", busy);
      button.setAttribute("aria-busy", busy ? "true" : "false");
    }
    const liveChip = $("live-chip");
    if (liveChip) liveChip.dataset.loading = busy ? "true" : "false";
  }

  function setOfflineUI() {
    const net = $("net-state");
    if (net) net.hidden = false;
    document.body.dataset.connection = "offline";
    const liveChip = $("live-chip");
    if (liveChip) liveChip.dataset.loading = "false";
    const summary = latest?.summary || {};
    const total = num(summary.total) ?? 0;
    const state = latest ? overallState(summary, total) : "down";
    setStatusChip($("overall"), latest ? "degraded" : "down", latest ? "连接中断" : "读取失败");
    setLiveChip("离线", "danger");
    if (latest) {
      const age = statusAge(latest);
      setText(
        "summary-meta",
        `无法读取最新状态（离线）${age === null ? "" : ` · 显示 ${shortAge(age)}前的数据`}`,
      );
      const staleWarnings = Array.isArray(latest.warnings) ? latest.warnings.slice() : [];
      staleWarnings.unshift("连接中断，显示上次结果");
      renderAlerts(staleWarnings, "warning");
    } else {
      setText("summary-meta", "无法读取 status.json（离线）");
      renderAlerts(["无法读取 status.json（离线）"], "danger");
    }
    const overview = $("overview");
    if (overview) overview.dataset.state = state === "down" ? "down" : "degraded";
  }

  function fail(error) {
    const reason = error?.name === "AbortError"
      ? "超时"
      : error instanceof TypeError
        ? "网络错误"
        : error?.message || "网络错误";
    document.body.dataset.connection = "offline";
    const liveChip = $("live-chip");
    if (liveChip) liveChip.dataset.loading = "false";
    setLiveChip("更新失败", "danger");

    if (latest) {
      setStatusChip($("overall"), "degraded", "连接中断");
      const overview = $("overview");
      if (overview) overview.dataset.state = "degraded";
      const age = statusAge(latest);
      setText(
        "summary-meta",
        `无法读取最新状态（${reason}）${age === null ? "" : ` · 显示 ${shortAge(age)}前的数据`}`,
      );
      const staleWarnings = Array.isArray(latest.warnings) ? latest.warnings.slice() : [];
      staleWarnings.unshift(`无法读取最新状态（${reason}）`);
      renderAlerts(staleWarnings, "warning");
      document.title = "! Araea · 服务台";
      announce(`状态更新失败：${reason}`);
      return;
    }

    setStatusChip($("overall"), "down", "读取失败");
    setText("summary-meta", `无法读取 status.json（${reason}）`);
    clearSkeletons();
    setText("up-count", "—");
    setText("total-count", "—");
    setText("service-count", "—");
    const overview = $("overview");
    if (overview) overview.dataset.state = "down";
    const placeholder = $("list-placeholder");
    if (placeholder) {
      placeholder.textContent = `无法读取 status.json（${reason}）`;
      placeholder.hidden = false;
    }
    const list = $("service-list");
    if (list) list.hidden = false;
    const empty = $("list-empty");
    if (empty) empty.hidden = true;
    renderAlerts([`无法读取 status.json（${reason}）`], "danger");
    document.title = "! Araea · 服务台";
    announce(`无法读取状态：${reason}`);
  }

  async function refresh() {
    if (loading) return;
    if (navigator.onLine === false) {
      setOfflineUI();
      return;
    }
    setBusy(true);
    if (!latest) setLiveChip("读取中", "neutral");

    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), FETCH_TIMEOUT);
    try {
      const response = await fetch(STATUS_URL, {
        cache: "no-cache",
        credentials: "same-origin",
        signal: controller.signal,
        headers: { Accept: "application/json" },
      });
      // The browser can turn an HTTP 304 into a 200 with a cached body.
      // Re-evaluate freshness, but leave the service rows and their focus alone.
      const tag = response.headers.get("ETag");
      if (latest && (response.status === 304 || (response.ok && tag && tag === latestTag))) {
        latestFetchedAt = Date.now();
        if (document.body.dataset.connection === "online") {
          lastFetch = latestFetchedAt;
          renderOverview(latest);
        } else {
          render(latest);
        }
        return;
      }
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const data = await response.json();
      if (!validPayload(data)) throw new Error("状态数据格式异常");
      latestFetchedAt = Date.now();
      latestTag = tag;
      writeCache(data, latestFetchedAt);
      render(data, { cached: false });
      const net = $("net-state");
      if (net) net.hidden = true;
    } catch (error) {
      fail(error);
    } finally {
      clearTimeout(timeout);
      setBusy(false);
      const liveChip = $("live-chip");
      if (liveChip) liveChip.dataset.loading = "false";
    }
  }

  /* ------------------------------ events ------------------------------ */

  function focusSearch() {
    const search = $("service-search");
    if (!search) return;
    search.focus();
    search.select();
  }

  function updateSearchClear() {
    const search = $("service-search");
    const clear = $("search-clear");
    const kbd = $("search-kbd");
    const hasValue = Boolean(search?.value);
    if (clear) clear.hidden = !hasValue;
    if (kbd) kbd.hidden = hasValue;
  }

  function clearFilters() {
    filter = "all";
    query = "";
    const search = $("service-search");
    if (search) search.value = "";
    applyFilters();
  }

  function onKeydown(event) {
    if (event.defaultPrevented || event.isComposing || event.shiftKey) return;
    const target = event.target;
    const editable = target instanceof Element && target.closest("input, textarea, select, [contenteditable='true']");
    if ((event.metaKey || event.ctrlKey) && !event.altKey && event.key === "k") {
      event.preventDefault();
      focusSearch();
      return;
    }
    if (event.altKey && !event.metaKey && !event.ctrlKey && event.code === "KeyR" && !editable) {
      event.preventDefault();
      refresh();
      return;
    }
    if (event.key === "Escape" && target === $("service-search")) {
      const search = $("service-search");
      if (search.value) {
        search.value = "";
        query = "";
        applyFilters();
      } else {
        search.blur();
      }
    } else if (event.key === "Escape" && !editable && (query || filter !== "all")) {
      clearFilters();
    }
  }

  function init() {
    applyTheme(storedTheme() || systemTheme());
    tickClock();
    window.setInterval(tickClock, 1000);

    $("theme")?.addEventListener("click", toggleTheme);
    $("refresh")?.addEventListener("click", refresh);
    if (/Mac|iPhone|iPad/.test(navigator.platform)) setText("search-kbd", "⌘ K");
    $("locate").addEventListener("click", (event) => {
      const entry = cards.get(event.currentTarget.dataset.id);
      if (!entry) return;
      if (entry.row.hidden) clearFilters();
      if (!entry.link.href) entry.link.tabIndex = -1;
      entry.link.focus({ preventScroll: true });
      entry.link.scrollIntoView({ block: "center" });
    });
    $("clear-filter")?.addEventListener("click", () => {
      clearFilters();
      focusSearch();
    });

    const search = $("service-search");
    if (search) {
      const onSearch = () => {
        query = search.value.trim().toLocaleLowerCase("zh-CN");
        applyFilters();
      };
      search.addEventListener("input", onSearch);
      search.addEventListener("search", onSearch);
      search.addEventListener("keydown", (event) => {
        if (event.key !== "Enter" || event.isComposing) return;
        const links = document.querySelectorAll(".service-row:not([hidden]) a.service-link");
        if (links.length === 1 && query) links[0].click();
      });
    }

    $("search-clear")?.addEventListener("click", () => {
      search.value = "";
      query = "";
      applyFilters();
      focusSearch();
    });

    document.querySelectorAll(".filter").forEach((button) => {
      button.addEventListener("click", () => {
        filter = button.dataset.filter || "all";
        applyFilters();
      });
    });

    document.addEventListener("keydown", onKeydown);

    document.addEventListener("visibilitychange", () => {
      if (document.visibilityState === "visible" && Date.now() - lastFetch > REFRESH_MS) refresh();
    });
    window.addEventListener("online", () => {
      const net = $("net-state");
      if (net) net.hidden = true;
      refresh();
    });
    window.addEventListener("offline", setOfflineUI);
    window.addEventListener("pageshow", (event) => {
      if (event.persisted) refresh();
    });

    const themeMedia = window.matchMedia("(prefers-color-scheme: light)");
    const onSchemeChange = () => {
      if (!storedTheme()) applyTheme(systemTheme());
    };
    if (themeMedia.addEventListener) themeMedia.addEventListener("change", onSchemeChange);
    else themeMedia.addListener(onSchemeChange);

    unregisterLegacyRootWorker();
    updateSearchClear();
    const cached = readCache();
    if (cached) {
      latest = cached.data;
      latestFetchedAt = cached.fetchedAt || 0;
      render(cached.data, { cached: true });
    } else {
      setLiveChip("读取中", "neutral");
      renderSkeletons();
    }

    refresh();
    window.setInterval(() => {
      if (document.visibilityState === "visible" && navigator.onLine !== false) refresh();
    }, REFRESH_MS);
  }

  // CHX used to live at / and registered a root-scope service worker. Remove
  // that worker so it cannot serve a stale CHX shell for the hub, but leave its
  // caches alone: current CHX caches share the same prefix and belong to /chx/.
  function unregisterLegacyRootWorker() {
    if (!("serviceWorker" in navigator)) return;
    navigator.serviceWorker
      .getRegistrations()
      .then((registrations) => {
        registrations.forEach((registration) => {
          const script = registration.active?.scriptURL || registration.waiting?.scriptURL || registration.installing?.scriptURL || "";
          if (new URL(registration.scope).pathname === "/" && script.endsWith("/sw.js")) {
            registration.unregister().catch(() => {});
          }
        });
      })
      .catch(() => {});
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init, { once: true });
  } else {
    init();
  }
})();
