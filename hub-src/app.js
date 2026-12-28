/* Araea Edge hub client runtime.
   The document arrives fully rendered (SSR from hub/shell.html). This script
   only patches fields that changed on the next status.json sweep, and wires
   theme, search, filters, keyboard shortcuts and refresh scheduling. */
(() => {
  "use strict";

  const REFRESH_MS = 15_000;
  const FETCH_TIMEOUT = 6_000;
  const STALE_AFTER_S = 90;
  const THEME_KEY = "edge-theme";
  const THEME_COLORS = { light: "#eff5f5", dark: "#040d0e" };
  const DIAL_C = 2 * Math.PI * 22;
  const STRIP_LEVELS = ["g", "w", "b", "e"];
  const stripPath = (codes, level) => {
    let d = "";
    for (let i = 0; i < codes.length; i += 1) {
      if (codes[i] === level) d += `M${i * 5 + 1.5} 1.5V8.5`;
    }
    return d;
  };

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));
  const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)");
  const fmtClock = new Intl.DateTimeFormat("zh-CN", { timeZone: "Asia/Shanghai", hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false });

  const txt = (node, value) => { if (node && node.textContent !== value) node.textContent = value; };
  const attr = (node, name, value) => { if (node && node.getAttribute(name) !== value) node.setAttribute(name, value); };
  const tone = (node, value) => { if (node && node.dataset.tone !== value) node.dataset.tone = value; };
  const state = (node, value) => { if (node && node.dataset.state !== value) node.dataset.state = value; };

  let vm = null;
  let lastTag = null;
  let fetchedAt = 0;
  let failures = 0;
  let loading = false;
  let stale = false;
  let servedAt = Number(document.body.dataset.at) || Math.floor(Date.now() / 1000);
  let servedMeta = "";
  let refreshTimer = 0;
  let clockTimer = 0;
  let filter = "all";
  let query = "";
  let lastStateKey = "";
  let lastAnnouncement = "";

  /* theme */
  const store = {
    get(key) { try { return localStorage.getItem(key); } catch { return null; } },
    set(key, value) { try { localStorage.setItem(key, value); } catch {} },
  };
  const currentTheme = () => (document.documentElement.dataset.theme === "light" ? "light" : "dark");

  function applyTheme(theme, persist = false) {
    document.documentElement.dataset.theme = theme;
    for (const meta of $$('meta[name="theme-color"]')) meta.content = THEME_COLORS[theme];
    if (persist) store.set(THEME_KEY, theme);
    const button = $("#theme");
    if (!button) return;
    const label = theme === "light" ? "切换到深色主题" : "切换到浅色主题";
    attr(button, "aria-label", label);
    attr(button, "title", label);
    attr($("use", button), "href", theme === "light" ? "#i-moon" : "#i-sun");
  }

  function toggleTheme(event) {
    const next = currentTheme() === "light" ? "dark" : "light";
    const update = () => applyTheme(next, true);
    if (document.startViewTransition && !reducedMotion.matches) {
      const root = document.documentElement;
      const rect = event?.currentTarget?.getBoundingClientRect?.();
      const x = rect ? rect.left + rect.width / 2 : (event?.clientX ?? innerWidth - 44);
      const y = rect ? rect.top + rect.height / 2 : (event?.clientY ?? 44);
      const r = Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y));
      root.style.setProperty("--vt-x", `${Math.round(x)}px`);
      root.style.setProperty("--vt-y", `${Math.round(y)}px`);
      root.style.setProperty("--vt-r", `${Math.ceil(r)}px`);
      document.startViewTransition(update)?.finished?.catch(() => {});
    } else update();
  }

  /* clock + staleness */
  function tickClock() {
    if (document.hidden) return;
    txt($("#clock"), fmtClock.format(new Date()));
    checkStale();
  }

  function checkStale() {
    const at = vm ? vm.at : servedAt;
    const age = Date.now() / 1000 - at;
    const isStale = age > STALE_AFTER_S;
    if (isStale === stale) return;
    stale = isStale;
    if (stale) {
      if (!servedMeta) servedMeta = $("#summary-meta")?.textContent || "";
      tone($("#live-chip"), "warning");
      txt($("#live-text"), "状态过期");
      state($("#verdict"), "degraded");
      txt($("#summary-meta"), `${vm ? vm.overall.meta : servedMeta} · 状态文件已 ${Math.round(age)} 秒未更新`);
    } else if (vm) {
      applyOverview(vm);
    }
  }

  /* overview */
  function applyOverview(v) {
    const o = v.overall;
    state($("#overview"), o.state);
    state($("#verdict"), o.state);
    state($("#live-chip"), o.state);
    tone($("#live-chip"), o.tone);
    txt($("#live-text"), o.label);
    txt($("#verdict-text"), o.label);
    attr($("#verdict-icon"), "href", `#${o.icon}`);
    txt($("#summary-meta"), o.meta);
    txt($("#up-count"), String(o.up));
    txt($("#total-count"), String(o.total));
    txt($("#service-count"), String(o.total));
    txt($("#foot-updated"), o.updated);
    txt($("#foot-generated"), o.generated);
    txt($("#foot-collector"), o.collector);
    const segs = $$("#pulse-segs .seg");
    if (segs.length === o.tones.length) {
      segs.forEach((seg, index) => { if (seg.dataset.tone !== o.tones[index]) seg.dataset.tone = o.tones[index]; });
    }
    for (const stat of v.stats) {
      const node = $(`[data-stat="${stat.key}"]`);
      if (!node) continue;
      tone(node, stat.tone);
      txt($('[data-f="value"]', node), stat.value);
      const note = $('[data-f="note"]', node);
      txt(note, stat.note);
      if (note && stat.title) attr(note, "title", stat.title);
    }
    txt($("#edge-version"), v.edge.version);
    txt($("#edge-host"), v.edge.host);
  }

  /* warnings */
  function applyWarnings(w) {
    const alerts = $("#alerts");
    if (!alerts) return;
    const has = w.items.length > 0;
    alerts.hidden = !has;
    if (!has) {
      const locate = $("#locate");
      if (locate) locate.hidden = true;
      return;
    }
    tone(alerts, w.tone);
    txt($("#alerts-title"), w.title);
    attr($("#alerts-icon"), "href", `#${w.icon}`);
    const count = $("#warning-count");
    if (count) { count.hidden = false; txt(count, String(w.items.length)); }
    const list = $("#warning-list");
    if (list) {
      const sig = w.items.join("\u0001");
      if (list.dataset.sig !== sig) {
        list.dataset.sig = sig;
        const fragment = document.createDocumentFragment();
        for (const item of w.items) {
          const li = document.createElement("li");
          li.textContent = item;
          fragment.append(li);
        }
        list.replaceChildren(fragment);
      }
    }
    const locate = $("#locate");
    if (locate) {
      locate.hidden = !w.locate;
      if (w.locate) {
        locate.dataset.id = w.locate;
        attr(locate, "aria-label", w.locate_label);
      }
    }
  }

  function applyCounts(counts) {
    for (const node of $$("[data-count]")) {
      const key = node.dataset.count;
      if (key in counts) txt(node, String(counts[key]));
    }
  }

  /* service rows */
  function patchRow(row, s) {
    if (row.dataset.id !== s.id) return false;
    row.dataset.status = s.status;
    delete row.dataset.q;
    tone($(".pill", row), s.tone);
    txt($(".spill-text", row), s.status_text);
    const name = $(".sname", row);
    txt(name, s.name);
    attr(name, "title", s.name);
    const path = $(".spath", row);
    txt(path, s.path);
    path.hidden = !s.path;
    const desc = $(".sdesc", row);
    txt(desc, s.desc);
    if (s.desc) attr(desc, "title", s.desc); else desc.removeAttribute("title");
    const detail = $(".sdetail", row);
    if (detail) { detail.hidden = !s.detail; txt(detail, s.detail || ""); }
    const unit = $(".sunit", row);
    txt(unit, s.state_note);
    unit.hidden = !s.state_note;
    tone(unit, s.state_note_tone);
    if (s.note_title) attr(unit, "title", s.note_title); else unit.removeAttribute("title");
    const slat = $(".slat", row);
    txt($("b", slat), s.latency_text);
    if (s.latency_text === "—") slat.dataset.empty = "1"; else delete slat.dataset.empty;
    if (s.latency_title) attr(slat, "title", s.latency_title); else slat.removeAttribute("title");
    const spark = $(".spark", row);
    if (spark) {
      if (s.spark) {
        delete spark.dataset.empty;
        attr($("path", spark), "d", s.spark);
      } else {
        spark.dataset.empty = "1";
        $("path", spark).removeAttribute("d");
      }
    }
    const sup = $(".sup", row);
    txt($("b", sup), s.uptime_text);
    attr(sup, "title", s.uptime_title);
    const strip = $(".strip", sup);
    if (strip && strip.dataset.levels !== s.buckets) {
      strip.dataset.levels = s.buckets;
      for (const level of STRIP_LEVELS) attr($(`path[data-level="${level}"]`, strip), "d", stripPath(s.buckets, level));
    }
    const ver = $(".sver", row);
    txt(ver, s.version_text);
    if (s.version_title) attr(ver, "title", s.version_title); else ver.removeAttribute("title");
    txt($(".sact-text", row), s.action);
    const link = $(".slink", row);
    if (link.tagName === "A") {
      attr(link, "href", s.url || "#");
      if (s.current) attr(link, "aria-current", "page"); else link.removeAttribute("aria-current");
    }
    attr(link, "aria-label", s.aria_label);
    const icon = $(".sicon use", row);
    if (icon) attr(icon, "href", `#i-${s.icon}`);
    return true;
  }

  /* infrastructure */
  function patchMetricRow(list, row) {
    if (!list) return;
    const item = $(`[data-row="${row.key}"]`, list);
    if (!item) return;
    const dd = $("dd", item);
    tone(dd, row.tone);
    txt(dd, row.value);
    if (row.title) attr(dd, "title", row.title); else dd.removeAttribute("title");
  }

  function patchInfra(v) {
    const sys = v.system;
    txt($("#system-host"), sys.host);
    txt($("#system-foot"), sys.foot);
    if (sys.foot_title) attr($("#system-foot"), "title", sys.foot_title);
    for (const meter of sys.meters) {
      const node = $(`[data-meter="${meter.key}"]`);
      if (!node) continue;
      tone(node, meter.tone);
      txt($(".mval", node), meter.value);
      txt($(".mnote", node), meter.note);
      attr($(".mtrack", node), "aria-label", meter.aria);
      attr($(".mtrack-fill", node), "width", String(meter.pct));
    }
    const link = v.link;
    state($("#link-state"), link.state);
    txt($("#link-state"), link.state_text);
    txt($("#link-foot"), link.foot);
    if (link.foot_title) attr($("#link-foot"), "title", link.foot_title);
    for (const row of link.rows) patchMetricRow($("#link-rows"), row);
    const sec = v.security;
    state($("#security-state"), sec.state);
    txt($("#security-state"), sec.state_text);
    const dial = $("#cert-dial");
    tone(dial, sec.cert.tone);
    attr(dial, "aria-label", sec.cert.aria);
    txt($("#cert-value"), sec.cert.value);
    txt($("#cert-note"), sec.cert.note);
    attr($(".dial-fill", dial), "stroke-dasharray", `${((DIAL_C * sec.cert.pct) / 100).toFixed(2)} ${DIAL_C.toFixed(2)}`);
    for (const row of sec.rows) patchMetricRow($("#sec-rows"), row);
    txt($("#security-foot"), sec.foot);
    if (sec.foot_title) attr($("#security-foot"), "title", sec.foot_title);
  }

  /* apply a full view model */
  function patch(v) {
    vm = v;
    stale = false;
    applyOverview(v);
    applyWarnings(v.warnings);
    applyCounts(v.counts);
    const rows = $$("#service-list .srow");
    if (rows.length !== v.services.length) { location.reload(); return; }
    for (let i = 0; i < rows.length; i += 1) {
      if (!patchRow(rows[i], v.services[i])) { location.reload(); return; }
    }
    patchInfra(v);
    document.title = v.doc_title;
    document.body.dataset.at = String(v.at);
    servedAt = v.at;
    applyFilters();
    const o = v.overall;
    const stateKey = `${o.state}|${o.up}|${o.total}|${v.warnings.items.join("|")}`;
    if (lastStateKey && stateKey !== lastStateKey) {
      const bits = [];
      if (o.up) bits.push(`${o.up} 在线`);
      if (v.counts.attention) bits.push(`${v.counts.attention} 项注意`);
      if (v.counts.down) bits.push(`${v.counts.down} 离线`);
      if (v.warnings.items.length) bits.push(`${v.warnings.items.length} 项需注意`);
      if (bits.length) announce(`状态更新：${bits.join("，")}`);
    }
    lastStateKey = stateKey;
  }

  /* search + filters */
  function announce(message) {
    const node = $("#announcer");
    if (!node || message === lastAnnouncement) return;
    lastAnnouncement = message;
    node.textContent = message;
  }

  function updateSearchClear() {
    const search = $("#service-search");
    const hasValue = Boolean(search?.value);
    const clear = $("#search-clear");
    if (clear) clear.hidden = !hasValue;
    const kbd = $("#search-kbd");
    if (kbd) kbd.hidden = hasValue;
  }

  const rowQ = (row) => (row.dataset.q ??= `${row.textContent} ${row.dataset.id} ${row.dataset.kind || ""}`.toLowerCase().replace(/\s+/g, " ").trim());

  function applyFilters() {
    const rows = $$("#service-list .srow");
    let visible = 0;
    for (const row of rows) {
      const st = row.dataset.status || "unknown";
      const byFilter = filter === "all"
        || (filter === "up" && st === "up")
        || (filter === "attention" && (st === "degraded" || st === "unknown"))
        || (filter === "down" && st === "down");
      const show = byFilter && (!query || rowQ(row).includes(query));
      row.hidden = !show;
      if (show) visible += 1;
    }
    const list = $("#service-list");
    const empty = $("#list-empty");
    const noRows = rows.length === 0;
    if (empty) empty.hidden = !(noRows || visible === 0);
    if (list) list.hidden = !noRows && visible === 0;
    const text = $("p", empty);
    if (text) text.textContent = noRows ? "还没有服务。用 edge add 添加第一个服务。" : "没有匹配的服务。";
    const clear = $("#clear-filter");
    if (clear) clear.hidden = noRows;
    if (query || filter !== "all") {
      announce(noRows ? "还没有服务" : visible === 0 ? "没有匹配的服务" : `显示 ${visible} / ${rows.length} 个服务`);
    }
  }

  function clearFilters() {
    filter = "all";
    query = "";
    const search = $("#service-search");
    if (search) search.value = "";
    for (const button of $$(".seg button")) button.setAttribute("aria-pressed", button.dataset.filter === "all" ? "true" : "false");
    applyFilters();
    updateSearchClear();
  }

  function focusSearch() {
    const search = $("#service-search");
    if (search) { search.focus(); search.select(); }
  }

  /* fetch lifecycle */
  function setBusy(busy) {
    loading = busy;
    const main = $("#main");
    if (main) main.setAttribute("aria-busy", busy ? "true" : "false");
    const button = $("#refresh");
    if (button) {
      button.classList.toggle("is-busy", busy);
      button.setAttribute("aria-busy", busy ? "true" : "false");
    }
  }

  function markOnline() {
    document.body.dataset.connection = "online";
    const net = $("#net-state");
    if (net) net.hidden = true;
  }

  function markFailure(error) {
    const isOffline = navigator.onLine === false;
    const reason = isOffline ? "离线" : error?.name === "AbortError" ? "超时" : error instanceof TypeError ? "网络错误" : error?.message || "网络错误";
    document.body.dataset.connection = "offline";
    tone($("#live-chip"), "danger");
    txt($("#live-text"), isOffline ? "离线" : "更新失败");
    if (vm) {
      state($("#verdict"), "degraded");
      txt($("#summary-meta"), `无法读取最新状态（${reason}） · 显示 ${fmtClock.format(new Date(vm.at * 1000))} 的数据`);
      applyWarnings({
        tone: "warning",
        title: "连接中断",
        icon: "i-alert",
        items: [`无法读取最新状态（${reason}）`, ...vm.warnings.items],
        locate: vm.warnings.locate,
        locate_label: vm.warnings.locate_label,
      });
      document.title = `! Araea · 服务台`;
    }
    announce(`状态更新失败：${reason}`);
  }

  async function refresh() {
    if (loading) return;
    stopTimer();
    setBusy(true);
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), FETCH_TIMEOUT);
    try {
      const response = await fetch("./status.json", {
        cache: lastTag ? "no-cache" : "no-store",
        credentials: "same-origin",
        signal: controller.signal,
        headers: { Accept: "application/json" },
      });
      const tag = response.headers.get("ETag");
      if (response.status === 304 || (response.ok && tag && tag === lastTag)) {
        failures = 0;
        fetchedAt = Date.now();
        markOnline();
        if (vm) txt($("#foot-updated"), `更新 ${fmtClock.format(new Date(fetchedAt))}`);
        return;
      }
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const data = await response.json();
      if (data.v !== 5 || !Array.isArray(data.services) || !data.overall || !data.warnings) throw new Error("状态数据格式异常");
      if (data.sig !== $("#service-list")?.dataset.sig) { location.reload(); return; }
      failures = 0;
      lastTag = tag;
      fetchedAt = Date.now();
      patch(data);
      markOnline();
      txt($("#foot-updated"), `更新 ${fmtClock.format(new Date(fetchedAt))}`);
    } catch (error) {
      failures = Math.min(failures + 1, 3);
      markFailure(error);
    } finally {
      clearTimeout(timeout);
      setBusy(false);
      schedule(Math.min(60_000, REFRESH_MS * (2 ** Math.min(failures, 2))));
    }
  }

  function stopTimer() {
    if (!refreshTimer) return;
    clearTimeout(refreshTimer);
    refreshTimer = 0;
  }

  function schedule(delay = REFRESH_MS) {
    stopTimer();
    if (document.visibilityState !== "visible" || navigator.onLine === false) return;
    refreshTimer = setTimeout(() => {
      refreshTimer = 0;
      refresh();
    }, Math.max(0, delay));
  }

  function startClock() {
    if (!clockTimer) clockTimer = setInterval(tickClock, 1000);
  }

  function stopClock() {
    if (!clockTimer) return;
    clearInterval(clockTimer);
    clockTimer = 0;
  }

  function onKeydown(event) {
    if (event.defaultPrevented || event.isComposing || event.shiftKey) return;
    const target = event.target;
    const editable = target instanceof Element && target.closest("input, textarea, select, [contenteditable='true']");
    if ((event.metaKey || event.ctrlKey) && !event.altKey && event.key.toLowerCase() === "k") { event.preventDefault(); focusSearch(); return; }
    if (event.key === "/" && !event.metaKey && !event.ctrlKey && !event.altKey && !editable) { event.preventDefault(); focusSearch(); return; }
    if (event.altKey && !event.metaKey && !event.ctrlKey && event.code === "KeyR" && !editable) { event.preventDefault(); refresh(); return; }
    if (event.key === "Escape" && target === $("#service-search")) {
      const search = $("#service-search");
      if (search.value) {
        search.value = "";
        query = "";
        applyFilters();
        updateSearchClear();
      } else search.blur();
    } else if (event.key === "Escape" && !editable && (query || filter !== "all")) clearFilters();
  }

  function unregisterLegacyWorker() {
    if (!("serviceWorker" in navigator)) return;
    navigator.serviceWorker.getRegistrations().then((registrations) => {
      for (const registration of registrations) {
        const script = registration.active?.scriptURL || registration.waiting?.scriptURL || registration.installing?.scriptURL || "";
        if (new URL(registration.scope).pathname === "/" && script.endsWith("/sw.js")) registration.unregister().catch(() => {});
      }
    }).catch(() => {});
  }

  function init() {
    applyTheme(currentTheme());
    tickClock();
    startClock();
    $("#theme")?.addEventListener("click", toggleTheme);
    $("#refresh")?.addEventListener("click", refresh);
    if (/Mac|iPhone|iPad/.test(navigator.platform)) txt($("#search-kbd"), "⌘ K");
    $("#locate")?.addEventListener("click", (event) => {
      const id = event.currentTarget.dataset.id;
      if (!id) return;
      const row = $(`.srow[data-id="${CSS.escape(id)}"]`);
      if (!row) return;
      if (row.hidden) clearFilters();
      const link = $(".slink", row);
      link?.focus?.({ preventScroll: true });
      link?.scrollIntoView?.({ block: "center", behavior: reducedMotion.matches ? "auto" : "smooth" });
    });
    $("#clear-filter")?.addEventListener("click", () => { clearFilters(); focusSearch(); });
    const search = $("#service-search");
    if (search) {
      const onSearch = () => {
        query = search.value.trim().toLowerCase();
        applyFilters();
        updateSearchClear();
      };
      search.addEventListener("input", onSearch);
      search.addEventListener("search", onSearch);
      search.addEventListener("keydown", (event) => {
        if (event.key !== "Enter" || event.isComposing) return;
        const links = $$(".srow:not([hidden]) a.slink");
        if (links.length === 1 && query) links[0].click();
      });
    }
    $("#search-clear")?.addEventListener("click", () => {
      if (search) search.value = "";
      query = "";
      applyFilters();
      updateSearchClear();
      focusSearch();
    });
    for (const button of $$(".seg button")) {
      button.addEventListener("click", () => {
        filter = button.dataset.filter || "all";
        for (const other of $$(".seg button")) other.setAttribute("aria-pressed", other === button ? "true" : "false");
        applyFilters();
      });
    }
    document.addEventListener("keydown", onKeydown);
    document.addEventListener("visibilitychange", () => {
      if (document.visibilityState === "visible") {
        startClock();
        tickClock();
        const age = fetchedAt ? Date.now() - fetchedAt : Infinity;
        if (age > REFRESH_MS) refresh();
        else schedule(REFRESH_MS - age);
      } else {
        stopClock();
        stopTimer();
      }
    });
    window.addEventListener("online", refresh);
    window.addEventListener("offline", () => markFailure(new TypeError("offline")));
    window.addEventListener("pageshow", (event) => { if (event.persisted) refresh(); });
    const scheme = matchMedia("(prefers-color-scheme: light)");
    const onScheme = () => { if (!store.get(THEME_KEY)) applyTheme(scheme.matches ? "light" : "dark"); };
    if (scheme.addEventListener) scheme.addEventListener("change", onScheme);
    else scheme.addListener(onScheme);
    unregisterLegacyWorker();
    // The document already carries live SSR data: do not fetch on load. The
    // first poll runs one interval later (or immediately after a visibility
    // resume / online event / manual refresh).
    servedAt = Number(document.body.dataset.at) || Math.floor(Date.now() / 1000);
    fetchedAt = Date.now();
    document.body.dataset.connection = "online";
    updateSearchClear();
    lastStateKey = [
      $("#verdict")?.dataset.state,
      $("#up-count")?.textContent,
      $("#total-count")?.textContent,
      $$("#warning-list li").map((li) => li.textContent).join("|"),
    ].join("|");
    schedule(REFRESH_MS - Math.min(REFRESH_MS / 2, Math.max(0, Date.now() / 1000 - servedAt) * 1000));
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init, { once: true });
  else init();
})();
