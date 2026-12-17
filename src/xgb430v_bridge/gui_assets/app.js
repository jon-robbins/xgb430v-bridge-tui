/* RouterReclaim desktop frontend powered by window.pywebview.api */

(function () {
  "use strict";

  const state = {
    initialized: false,
    locale: {
      lang: "en",
      supported: ["en", "ca", "es"],
      labels: { en: "English", ca: "Català", es: "Español" },
      strings: {},
    },
    view: "connect", // "connect" | "offline" | "app"
    tab: "overview", // "overview" | "reclaim" | "bridge" | "backups"
    detectState: "detecting", // "detecting" | "detected" | "not_found"
    status: null,
    credentials: null,
    credMeta: null,
    drawersOpen: {
      pppoe: false,
      gpon: false,
      accounts: false,
    },
    offline: {
      filename: "",
      credentials: null,
    },
    modalBusy: false,
    modalCloseHandler: null,
    modalRerender: null,
  };

  function $(id) {
    return document.getElementById(id);
  }

  /** Build a DOM element safely; string children always assign textContent. */
  function el(tag, attrs, ...children) {
    const node = document.createElement(tag);
    if (attrs) {
      for (const [key, value] of Object.entries(attrs)) {
        if (value === undefined || value === null || value === false) {
          continue;
        }
        if (key === "className") {
          node.className = value;
        } else if (key === "dataset") {
          for (const [dk, dv] of Object.entries(value)) {
            node.dataset[dk] = dv;
          }
        } else if (key.startsWith("on") && typeof value === "function") {
          node.addEventListener(key.slice(2).toLowerCase(), value);
        } else if (value === true) {
          node.setAttribute(key, "");
        } else {
          node.setAttribute(key, String(value));
        }
      }
    }
    for (const child of children.flat()) {
      if (child === undefined || child === null || child === false) {
        continue;
      }
      if (typeof child === "string" || typeof child === "number") {
        node.appendChild(document.createTextNode(String(child)));
      } else {
        node.appendChild(child);
      }
    }
    return node;
  }

  function t(key, params) {
    const dict = state.locale.strings || {};
    let text = Object.prototype.hasOwnProperty.call(dict, key) ? dict[key] : key;
    if (params) {
      for (const [k, v] of Object.entries(params)) {
        text = text.replaceAll(`{${k}}`, String(v ?? ""));
      }
    }
    return text;
  }

  async function callApi(method, ...args) {
    const api = window.pywebview && window.pywebview.api;
    if (!api || typeof api[method] !== "function") {
      return {
        ok: false,
        error_code: "generic",
        detail: "Desktop bridge API is unavailable.",
      };
    }
    try {
      return await api[method](...args);
    } catch (err) {
      return {
        ok: false,
        error_code: "generic",
        detail: err && err.message ? err.message : String(err),
      };
    }
  }

  function formatError(res) {
    if (!res) {
      return t("err_generic", { detail: "Unknown error" });
    }
    const code = res.error_code || "generic";
    const key = `err_${code}`;
    if (Object.prototype.hasOwnProperty.call(state.locale.strings, key)) {
      return t(key, { detail: res.detail || "" });
    }
    return res.detail || t("err_generic", { detail: code });
  }

  function showNotice(elementId, message, tone) {
    const box = $(elementId);
    if (!box) {
      return;
    }
    if (!message) {
      box.textContent = "";
      box.className = "inline-notice hidden";
      return;
    }
    box.textContent = message;
    box.className = `inline-notice ${tone || ""}`.trim();
  }

  function clearAllNotices() {
    showNotice("connect-status", "");
    showNotice("offline-notice", "");
    showNotice("workspace-notice", "");
  }

  function createSvgEyeIcon(visible) {
    const NS = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(NS, "svg");
    svg.setAttribute("class", "eye-svg");
    svg.setAttribute("width", "16");
    svg.setAttribute("height", "16");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("fill", "none");
    svg.setAttribute("stroke", "currentColor");
    svg.setAttribute("stroke-width", "1.8");
    svg.setAttribute("stroke-linecap", "round");
    svg.setAttribute("stroke-linejoin", "round");
    svg.setAttribute("aria-hidden", "true");
    if (visible) {
      const p1 = document.createElementNS(NS, "path");
      p1.setAttribute("d", "M17.9 17.9A10.9 10.9 0 0 1 12 18c-6.4 0-10-6-10-6a18.5 18.5 0 0 1 5.1-5.9");
      const p2 = document.createElementNS(NS, "path");
      p2.setAttribute("d", "M9.9 4.2A10.4 10.4 0 0 1 12 4c6.4 0 10 8 10 8a18.5 18.5 0 0 1-2.2 3.2");
      const p3 = document.createElementNS(NS, "path");
      p3.setAttribute("d", "M14.1 14.1a3 3 0 1 1-4.2-4.2");
      const p4 = document.createElementNS(NS, "path");
      p4.setAttribute("d", "M3 3l18 18");
      svg.append(p1, p2, p3, p4);
    } else {
      const p1 = document.createElementNS(NS, "path");
      p1.setAttribute("d", "M2 12s3.6-6 10-6 10 6 10 6-3.6 6-10 6-10-6-10-6z");
      const c1 = document.createElementNS(NS, "circle");
      c1.setAttribute("cx", "12");
      c1.setAttribute("cy", "12");
      c1.setAttribute("r", "3");
      svg.append(p1, c1);
    }
    return svg;
  }

  function syncConnectPasswordEye(show) {
    const eyeOpen = $("connect-eye-open");
    const eyeClosed = $("connect-eye-closed");
    const toggle = $("btn-toggle-connect-pwd");
    if (eyeOpen && eyeClosed) {
      eyeOpen.classList.toggle("hidden", show);
      eyeClosed.classList.toggle("hidden", !show);
    }
    if (toggle) {
      toggle.setAttribute("aria-label", t(show ? "btn_hide" : "btn_reveal"));
    }
  }

  function resetConnectPasswordInput() {
    const input = $("connect-password");
    if (input) {
      input.value = "";
      input.type = "password";
    }
    syncConnectPasswordEye(false);
  }

  async function copyToClipboard(text, btn) {
    const value = String(text ?? "");
    let copied = false;
    if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
      try {
        await navigator.clipboard.writeText(value);
        copied = true;
      } catch {
        copied = false;
      }
    }
    if (!copied) {
      const ta = document.createElement("textarea");
      ta.value = value;
      ta.setAttribute("readonly", "");
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      try {
        copied = document.execCommand("copy");
      } catch {
        copied = false;
      }
      document.body.removeChild(ta);
    }
    if (copied && btn) {
      const originalKey = btn.dataset.i18n || "btn_copy";
      btn.textContent = t("btn_copied");
      window.setTimeout(() => {
        if (document.body.contains(btn)) {
          btn.textContent = t(originalKey);
        }
      }, 1500);
    }
  }

  let activeHelpBtn = null;

  function closeHelpPopover() {
    const pop = $("help-popover");
    if (pop) {
      pop.classList.add("hidden");
      pop.replaceChildren();
    }
    if (activeHelpBtn) {
      activeHelpBtn.setAttribute("aria-expanded", "false");
      activeHelpBtn = null;
    }
  }

  function openHelpPopover(btn) {
    if (activeHelpBtn === btn) {
      closeHelpPopover();
      return;
    }
    closeHelpPopover();
    const overviewKey = btn.getAttribute("data-help-overview");
    const techKey = btn.getAttribute("data-help-tech");
    const pop = $("help-popover");
    if (!pop) {
      return;
    }
    const nodes = [];
    if (overviewKey) {
      nodes.push(el("div", { className: "help-popover-overview" }, t(overviewKey)));
    }
    if (techKey) {
      nodes.push(el("div", { className: "help-popover-tech" }, t(techKey)));
    }
    if (!nodes.length) {
      return;
    }
    pop.replaceChildren(...nodes);
    pop.classList.remove("hidden");
    const rect = btn.getBoundingClientRect();
    const popRect = pop.getBoundingClientRect();
    const margin = 12;
    let top = rect.bottom + 6;
    if (top + popRect.height > window.innerHeight - margin) {
      top = Math.max(margin, rect.top - popRect.height - 6);
    }
    const left = Math.max(margin, Math.min(rect.left, window.innerWidth - popRect.width - margin));
    pop.style.top = `${top}px`;
    pop.style.left = `${left}px`;
    btn.setAttribute("aria-expanded", "true");
    activeHelpBtn = btn;
  }

  function applyLocale(localePayload) {
    closeHelpPopover();
    if (!localePayload) {
      return;
    }
    state.locale = localePayload;
    document.documentElement.lang = localePayload.lang || "en";

    const select = $("lang-select");
    if (select && Array.isArray(localePayload.supported)) {
      select.textContent = "";
      for (const code of localePayload.supported) {
        const label = (localePayload.labels && localePayload.labels[code]) || code;
        select.appendChild(el("option", { value: code }, label));
      }
      select.value = localePayload.lang;
    }

    document.querySelectorAll("[data-i18n]").forEach((node) => {
      const key = node.getAttribute("data-i18n");
      if (key) {
        node.textContent = t(key);
      }
    });
    document.querySelectorAll("[data-i18n-placeholder]").forEach((node) => {
      const key = node.getAttribute("data-i18n-placeholder");
      if (key) {
        node.setAttribute("placeholder", t(key));
      }
    });

    const connectPwdInput = $("connect-password");
    if (connectPwdInput) {
      syncConnectPasswordEye(connectPwdInput.type !== "password");
    }

    renderDetectStatus();
    if (state.view === "offline") {
      renderOfflineView();
    } else if (state.view === "app" && state.status) {
      renderWorkspace();
    }
    if (typeof state.modalRerender === "function") {
      state.modalRerender();
    }
  }

  function setView(viewName) {
    state.view = viewName;
    $("view-connect").classList.toggle("hidden", viewName !== "connect");
    $("view-offline").classList.toggle("hidden", viewName !== "offline");
    $("view-app").classList.toggle("hidden", viewName !== "app");

    const langSelect = $("lang-select");
    const slotId =
      viewName === "app"
        ? "sidebar-lang-slot"
        : viewName === "offline"
          ? "offline-lang-slot"
          : "connect-lang-slot";
    const slot = $(slotId);
    if (langSelect && slot && langSelect.parentElement !== slot) {
      slot.appendChild(langSelect);
    }
  }

  function setTab(tabName) {
    closeHelpPopover();
    state.tab = tabName;
    document.querySelectorAll(".nav-item[data-tab]").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.tab === tabName);
    });
    ["overview", "reclaim", "bridge", "backups"].forEach((name) => {
      $(`pane-${name}`).classList.toggle("hidden", name !== tabName);
    });
  }

  function renderDetectStatus() {
    const dot = $("connect-detect-dot");
    const text = $("connect-detect-text");
    if (!dot || !text) {
      return;
    }
    if (state.detectState === "detecting") {
      dot.className = "s-dot off";
      text.textContent = t("connect_host_detecting");
    } else if (state.detectState === "detected") {
      dot.className = "s-dot ok";
      text.textContent = t("connect_host_detected");
    } else {
      dot.className = "s-dot warn";
      text.textContent = t("connect_host_not_found");
    }
  }

  async function runDiscover() {
    state.detectState = "detecting";
    renderDetectStatus();
    $("btn-redetect").disabled = true;
    const res = await callApi("discover");
    $("btn-redetect").disabled = false;
    if (res && res.ok && res.discovered_host) {
      $("connect-host").value = res.discovered_host;
      state.detectState = "detected";
    } else {
      if (!$("connect-host").value.trim()) {
        $("connect-host").value = "192.168.1.1";
      }
      state.detectState = "not_found";
    }
    renderDetectStatus();
  }

  function showModalOrSessionError(res, notice) {
    if (res && res.error_code === "not_connected") {
      handleSessionError(res, "connect-status");
      return false;
    }
    notice.textContent = formatError(res);
    notice.className = "inline-notice bad";
    return true;
  }

  function handleSessionError(res, noticeId) {
    if (res && res.error_code === "not_connected" && state.view === "app") {
      state.status = null;
      state.credentials = null;
      state.credMeta = null;
      closeModal(true);
      setView("connect");
      showNotice("connect-status", formatError(res), "bad");
      return true;
    }
    showNotice(noticeId || "workspace-notice", formatError(res), "bad");
    return false;
  }

  /** Build a masked-by-default credential row with an embedded eye toggle and Copy button. */
  function buildCredentialRow({ label, value, secret = false, copyable = true }) {
    const raw = String(value ?? "");
    let revealed = !secret;
    const initialText = secret && !raw ? "—" : revealed ? raw : "••••••••";
    const valNode = el("div", { className: "cred-val selectable" }, initialText);
    const actions = el("div", { className: "cred-actions" });

    let valueCell = valNode;
    if (secret && raw) {
      const eyeBtn = el(
        "button",
        {
          type: "button",
          className: "cred-eye-btn",
          "aria-label": t("btn_reveal"),
          onClick: () => {
            revealed = !revealed;
            valNode.textContent = revealed ? raw : "••••••••";
            eyeBtn.textContent = "";
            eyeBtn.appendChild(createSvgEyeIcon(revealed));
            eyeBtn.setAttribute("aria-label", t(revealed ? "btn_hide" : "btn_reveal"));
          },
        },
        createSvgEyeIcon(false)
      );
      valueCell = el("div", { className: "cred-secret-wrap" }, valNode, eyeBtn);
    }

    if (copyable && raw) {
      const copyBtn = el(
        "button",
        {
          type: "button",
          className: "btn btn-sm",
          dataset: { i18n: "btn_copy" },
          onClick: () => copyToClipboard(raw, copyBtn),
        },
        t("btn_copy")
      );
      actions.appendChild(copyBtn);
    }

    return el(
      "div",
      { className: "cred-item" },
      el("div", { className: "cred-key" }, label),
      valueCell,
      actions
    );
  }

  function renderCredentialSections(container, creds, meta) {
    container.textContent = "";
    const data = creds || {
      accounts: [],
      pppoe: [],
      sip: [],
      gpon_sn: "",
      gpon_password: "",
    };

    // PPPoE group
    const pppRows = [];
    if (meta && meta.vlan_id) {
      const vlanStr =
        meta.vlan_pr && meta.vlan_pr !== "0"
          ? `${meta.vlan_id} (P${meta.vlan_pr})`
          : String(meta.vlan_id);
      pppRows.push(buildCredentialRow({ label: t("field_vlan"), value: vlanStr, copyable: true }));
    }
    if (data.pppoe && data.pppoe.length > 0) {
      data.pppoe.forEach((entry) => {
        pppRows.push(
          buildCredentialRow({ label: t("field_username"), value: entry.username || "" })
        );
        pppRows.push(
          buildCredentialRow({
            label: t("field_password"),
            value: entry.password || "",
            secret: true,
          })
        );
      });
    } else {
      pppRows.push(el("div", { className: "cred-empty" }, t("field_none_found")));
    }

    // GPON & SIP group
    const gponRows = [];
    if (data.gpon_sn) {
      gponRows.push(buildCredentialRow({ label: t("field_gpon_sn"), value: data.gpon_sn }));
    }
    if (data.gpon_password) {
      gponRows.push(
        buildCredentialRow({
          label: t("field_gpon_pwd"),
          value: data.gpon_password,
          secret: true,
        })
      );
    }
    if (data.sip && data.sip.length > 0) {
      data.sip.forEach((entry) => {
        gponRows.push(
          buildCredentialRow({ label: t("field_username"), value: entry.username || "" })
        );
        gponRows.push(
          buildCredentialRow({
            label: t("field_password"),
            value: entry.password || "",
            secret: true,
          })
        );
      });
    }
    if (gponRows.length === 0) {
      gponRows.push(el("div", { className: "cred-empty" }, t("field_none_found")));
    }

    // Local accounts group
    const acctRows = [];
    if (data.accounts && data.accounts.length > 0) {
      data.accounts.forEach((entry) => {
        acctRows.push(
          buildCredentialRow({
            label: entry.username || t("field_username"),
            value: entry.password || "",
            secret: true,
          })
        );
      });
    } else {
      acctRows.push(el("div", { className: "cred-empty" }, t("field_none_found")));
    }

    const sections = [
      { titleKey: "bak_pppoe_title", rows: pppRows },
      { titleKey: "bak_gpon_sip_title", rows: gponRows },
      { titleKey: "bak_accounts_title", rows: acctRows },
    ];

    sections.forEach((sec) => {
      container.appendChild(el("h2", { className: "group-heading" }, t(sec.titleKey)));
      container.appendChild(
        el("div", { className: "inset-group" }, el("div", { className: "cred-drawer" }, sec.rows))
      );
    });
  }

  function renderOfflineView() {
    $("offline-filename").textContent = t("offline_subtitle", {
      filename: state.offline.filename || "",
    });
    renderCredentialSections($("offline-content"), state.offline.credentials, null);
  }

  function renderWorkspace() {
    const s = state.status;
    if (!s) {
      return;
    }

    // Sidebar
    $("sb-model").textContent = s.model || "XGB430v";
    $("sb-host").textContent = s.host || s.lan_ip || "";
    $("sb-role").textContent =
      s.role === "user" ? t("status_user_role") : t("status_admin_role");
    $("sb-firmware").textContent = s.firmware_version || "—";

    renderOverviewPane(s);
    renderReclaimPane(s);
    renderBridgePane(s);
    renderBackupsPane();
  }

  function renderOverviewPane(s) {
    const banner = $("overview-untested-banner");
    if (s.firmware_verified === false) {
      banner.textContent = t("overview_untested_firmware_banner", {
        model: s.model || "—",
        firmware: s.firmware_version || "—",
      });
      banner.classList.remove("hidden");
    } else {
      banner.textContent = "";
      banner.classList.add("hidden");
    }

    const grid = $("overview-summary-grid");
    grid.textContent = "";

    const isBridged = Boolean(s.mode && s.mode.is_bridged);
    const cwmpOn = Boolean(s.security && s.security.cwmp_enabled);
    const voipOn = Boolean(s.mode && s.mode.voip_configured);

    const modeValueText = isBridged
      ? `${t("overview_mode_bridge")}${s.mode.bridge_port_label ? ` (${s.mode.bridge_port_label})` : ""}`
      : t("overview_mode_routed");

    const cells = [
      {
        label: t("overview_mode_label"),
        dot: isBridged ? "ok" : "off",
        value: modeValueText,
      },
      {
        label: t("overview_isp_label"),
        dot: cwmpOn ? "warn" : "ok",
        value: cwmpOn ? t("overview_isp_active") : t("overview_isp_blocked"),
      },
      {
        label: t("overview_voip_label"),
        dot: voipOn ? "ok" : "off",
        value: voipOn ? t("overview_voip_active") : t("overview_voip_none"),
      },
      {
        label: t("overview_mgmt_ip_label"),
        dot: "ok",
        value: s.lan_ip && s.lan_mask ? `${s.lan_ip} / ${s.lan_mask}` : s.lan_ip || s.host || "—",
        mono: true,
      },
    ];

    cells.forEach((cell) => {
      grid.appendChild(
        el(
          "div",
          { className: "summary-cell" },
          el("div", { className: "summary-label" }, cell.label),
          el(
            "div",
            { className: `summary-value ${cell.mono ? "mono selectable" : ""}`.trim() },
            el("span", { className: `s-dot ${cell.dot}` }),
            cell.value
          )
        )
      );
    });

    const strip = $("overview-ports-strip");
    strip.textContent = "";
    const ports = Array.isArray(s.ports) ? s.ports : [];
    if (ports.length > 0 && ports.length !== 5) {
      strip.style.gridTemplateColumns = `repeat(${ports.length}, minmax(0, 1fr))`;
    } else {
      strip.style.gridTemplateColumns = "";
    }

    function formatSpeed(mbps) {
      const n = Number(mbps);
      if (!Number.isFinite(n) || n <= 0) {
        return "";
      }
      if (n >= 1000) {
        const gbps = n / 1000;
        return `${Number.isInteger(gbps) ? gbps : gbps.toFixed(1)} Gbps`;
      }
      return `${n} Mbps`;
    }

    ports.forEach((port) => {
      const linked = String(port.status || "").toLowerCase() === "up";
      const speedText = linked ? formatSpeed(port.speed_mbps) : "";
      const statusText = linked ? speedText || t("port_up") : t("port_empty");

      let tagText = "";
      if (port.is_bridged) {
        tagText = t("bridge_active_label");
      } else if (port.is_recommended) {
        tagText = t("port_blue_tag");
      }

      strip.appendChild(
        el(
          "div",
          { className: `port-tile${port.is_bridged ? " is-bridged" : ""}` },
          el("div", { className: "port-name" }, port.name || port.alias || port.eth_id),
          tagText ? el("div", { className: "port-tag" }, tagText) : null,
          el(
            "div",
            { className: "port-status-row" },
            el("span", { className: `s-dot ${linked ? "ok" : "off"}` }),
            statusText
          )
        )
      );
    });
  }

  const REMOTE_SERVICES = [
    {
      service: "remote_web",
      secKey: "remote_web_enabled",
      dotId: "remote-web-dot",
      textId: "remote-web-state-text",
      switchId: "switch-remote-web",
      disableTitleKey: "modal_remote_web_disable_title",
      disableBodyKey: "modal_remote_web_disable_body",
      enableTitleKey: "modal_remote_web_enable_title",
      enableBodyKey: "modal_remote_web_enable_body",
    },
    {
      service: "telnet",
      secKey: "telnet_enabled",
      dotId: "telnet-dot",
      textId: "telnet-state-text",
      switchId: "switch-telnet",
      disableTitleKey: "modal_telnet_disable_title",
      disableBodyKey: "modal_telnet_disable_body",
      enableTitleKey: "modal_telnet_enable_title",
      enableBodyKey: "modal_telnet_enable_body",
    },
    {
      service: "ssh",
      secKey: "ssh_enabled",
      dotId: "ssh-dot",
      textId: "ssh-state-text",
      switchId: "switch-ssh",
      disableTitleKey: "modal_ssh_disable_title",
      disableBodyKey: "modal_ssh_disable_body",
      enableTitleKey: "modal_ssh_enable_title",
      enableBodyKey: "modal_ssh_enable_body",
    },
  ];

  function renderProtectionSwitch(dotId, textId, switchId, blocked) {
    $(dotId).className = `s-dot ${blocked ? "ok" : "warn"}`;
    $(textId).textContent = blocked ? t("state_blocked") : t("state_allowed");
    const sw = $(switchId);
    sw.classList.toggle("on", blocked);
    sw.setAttribute("aria-checked", blocked ? "true" : "false");
  }

  function renderReclaimPane(s) {
    const sec = s.security || {};
    const cwmpOn = Boolean(sec.cwmp_enabled);
    const openCount = Number(sec.remote_open_count || 0);
    const wifiOn = Boolean(sec.wifi_enabled);
    const allLocked = !cwmpOn && openCount === 0;

    const lockBtn = $("btn-lock-all");
    lockBtn.textContent = allLocked ? t("reclaim_all_locked_btn") : t("reclaim_lock_all_btn");
    lockBtn.disabled = allLocked;
    lockBtn.classList.toggle("btn-primary", !allLocked);

    // Operator & remote access switches: ON (blue) + green Blocked = safe
    renderProtectionSwitch("cwmp-dot", "cwmp-state-text", "switch-cwmp", !cwmpOn);
    REMOTE_SERVICES.forEach((cfg) => {
      renderProtectionSwitch(cfg.dotId, cfg.textId, cfg.switchId, !Boolean(sec[cfg.secKey]));
    });

    // Default admin password indicator
    $("admin-pwd-indicator").classList.toggle("hidden", !sec.admin_default_pwd);

    // Wi-Fi switch
    $("wifi-dot").className = `s-dot ${wifiOn ? "ok" : "off"}`;
    $("wifi-state-text").textContent = wifiOn ? t("state_on") : t("state_off");
    const wifiSwitch = $("switch-wifi");
    wifiSwitch.classList.toggle("on", wifiOn);
    wifiSwitch.setAttribute("aria-checked", wifiOn ? "true" : "false");
  }

  function renderBridgePane(s) {
    const mode = s.mode || {};
    const isBridged = Boolean(mode.is_bridged);
    $("bridge-active-indicator").classList.toggle("hidden", !isBridged);
    if (isBridged) {
      const portSuffix = mode.bridge_port_label ? ` · ${mode.bridge_port_label}` : "";
      const vlanSuffix = mode.vlan_id ? ` · VLAN ${mode.vlan_id}` : "";
      $("bridge-active-text").textContent = `${t("bridge_active_label")}${portSuffix}${vlanSuffix}`;
    }

    const setupBtn = $("btn-open-bridge-modal");
    setupBtn.classList.toggle("btn-primary", !isBridged);

    $("bridge-current-ip").textContent = s.lan_ip || s.host || "";
    $("btn-open-revert-modal").disabled = !isBridged;
  }

  function renderDrawerContent(kind) {
    const drawer = $(`drawer-${kind}`);
    const toggleBtn = $(`btn-toggle-${kind}`);
    const isOpen = Boolean(state.drawersOpen[kind]);
    toggleBtn.textContent = t(isOpen ? "btn_hide" : "btn_show");
    drawer.classList.toggle("hidden", !isOpen);
    if (!isOpen) {
      return;
    }

    drawer.textContent = "";
    const creds = state.credentials;
    if (!creds) {
      drawer.appendChild(el("div", { className: "cred-empty" }, t("field_none_found")));
      return;
    }

    const table = el("div", { className: "cred-table" });
    if (kind === "pppoe") {
      if (state.credMeta && state.credMeta.vlan_id) {
        const vlanStr =
          state.credMeta.vlan_pr && state.credMeta.vlan_pr !== "0"
            ? `${state.credMeta.vlan_id} (P${state.credMeta.vlan_pr})`
            : String(state.credMeta.vlan_id);
        table.appendChild(buildCredentialRow({ label: t("field_vlan"), value: vlanStr }));
      }
      if (creds.pppoe && creds.pppoe.length > 0) {
        creds.pppoe.forEach((entry) => {
          table.appendChild(
            buildCredentialRow({ label: t("field_username"), value: entry.username || "" })
          );
          table.appendChild(
            buildCredentialRow({
              label: t("field_password"),
              value: entry.password || "",
              secret: true,
            })
          );
        });
      } else {
        table.appendChild(el("div", { className: "cred-empty" }, t("field_none_found")));
      }
    } else if (kind === "gpon") {
      if (creds.gpon_sn) {
        table.appendChild(buildCredentialRow({ label: t("field_gpon_sn"), value: creds.gpon_sn }));
      }
      if (creds.gpon_password) {
        table.appendChild(
          buildCredentialRow({
            label: t("field_gpon_pwd"),
            value: creds.gpon_password,
            secret: true,
          })
        );
      }
      if (creds.sip && creds.sip.length > 0) {
        creds.sip.forEach((entry) => {
          table.appendChild(
            buildCredentialRow({ label: t("field_username"), value: entry.username || "" })
          );
          table.appendChild(
            buildCredentialRow({
              label: t("field_password"),
              value: entry.password || "",
              secret: true,
            })
          );
        });
      }
      if (!creds.gpon_sn && !creds.gpon_password && (!creds.sip || creds.sip.length === 0)) {
        table.appendChild(el("div", { className: "cred-empty" }, t("field_none_found")));
      }
    } else if (kind === "accounts") {
      if (creds.accounts && creds.accounts.length > 0) {
        creds.accounts.forEach((entry) => {
          table.appendChild(
            buildCredentialRow({
              label: entry.username || t("field_username"),
              value: entry.password || "",
              secret: true,
            })
          );
        });
      } else {
        table.appendChild(el("div", { className: "cred-empty" }, t("field_none_found")));
      }
    }
    drawer.appendChild(table);
  }

  function renderBackupsPane() {
    ["pppoe", "gpon", "accounts"].forEach(renderDrawerContent);
  }

  async function toggleCredentialDrawer(kind) {
    if (state.drawersOpen[kind]) {
      state.drawersOpen[kind] = false;
      renderDrawerContent(kind);
      return;
    }
    if (!state.credentials) {
      const btn = $(`btn-toggle-${kind}`);
      btn.disabled = true;
      const res = await callApi("get_credentials");
      btn.disabled = false;
      if (!res || !res.ok) {
        handleSessionError(res, "workspace-notice");
        return;
      }
      state.credentials = res.credentials;
      state.credMeta = {
        vlan_id: res.vlan_id,
        vlan_pr: res.vlan_pr,
        olt_mode: res.olt_mode,
      };
    }
    state.drawersOpen[kind] = true;
    renderDrawerContent(kind);
  }

  /* Modal System */
  function openModal({ title, bodyNodes, footerNodes, onClose, rerender }) {
    $("modal-title").textContent = title || "";
    const body = $("modal-body");
    const footer = $("modal-footer");
    body.textContent = "";
    footer.textContent = "";
    (bodyNodes || []).forEach((n) => {
      if (n) {
        body.appendChild(n);
      }
    });
    (footerNodes || []).forEach((n) => {
      if (n) {
        footer.appendChild(n);
      }
    });
    state.modalCloseHandler = onClose || null;
    state.modalRerender = rerender || null;
    $("modal-overlay").classList.remove("hidden");
  }

  function closeModal(force) {
    if (state.modalBusy && !force) {
      return;
    }
    $("modal-overlay").classList.add("hidden");
    $("modal-body").textContent = "";
    $("modal-footer").textContent = "";
    const cb = state.modalCloseHandler;
    state.modalCloseHandler = null;
    state.modalRerender = null;
    if (typeof cb === "function") {
      cb();
    }
  }

  function openConfirmModal({ titleKey, bodyKey, confirmKey, onConfirm }) {
    const notice = el("div", { className: "inline-notice bad hidden" });
    const cancelBtn = el(
      "button",
      { type: "button", className: "btn", onClick: () => closeModal() },
      t("btn_cancel")
    );
    const confirmBtn = el(
      "button",
      {
        type: "button",
        className: "btn btn-primary",
        onClick: async () => {
          state.modalBusy = true;
          cancelBtn.disabled = true;
          confirmBtn.disabled = true;
          try {
            const keepOpen = await onConfirm(notice);
            if (!keepOpen) {
              closeModal(true);
            }
          } finally {
            state.modalBusy = false;
            if (document.body.contains(cancelBtn)) {
              cancelBtn.disabled = false;
            }
            if (document.body.contains(confirmBtn)) {
              confirmBtn.disabled = false;
            }
          }
        },
      },
      t(confirmKey || "btn_confirm")
    );

    openModal({
      title: t(titleKey),
      bodyNodes: [el("p", null, t(bodyKey)), notice],
      footerNodes: [cancelBtn, confirmBtn],
    });
  }

  function openDefaultPwdPromptModal() {
    const cancelBtn = el(
      "button",
      { type: "button", className: "btn", onClick: () => closeModal() },
      t("btn_cancel")
    );
    const ctaBtn = el(
      "button",
      {
        type: "button",
        className: "btn btn-primary",
        onClick: () => {
          closeModal(true);
          openAdminPasswordModal();
        },
      },
      t("modal_default_pwd_prompt_cta")
    );
    openModal({
      title: t("modal_default_pwd_prompt_title"),
      bodyNodes: [el("p", null, t("modal_default_pwd_prompt_body"))],
      footerNodes: [cancelBtn, ctaBtn],
    });
  }

  function openAdminPasswordModal() {
    let validationSeq = 0;
    let isServerValid = false;
    let pwdVisible = false;

    const usernameInput = el("input", {
      type: "text",
      className: "native-input mono selectable",
      value: "admin",
      readOnly: true,
    });
    const copyUserBtn = el(
      "button",
      {
        type: "button",
        className: "btn",
        dataset: { i18n: "btn_copy" },
        onClick: () => copyToClipboard("admin", copyUserBtn),
      },
      t("btn_copy")
    );
    const inputPwd = el("input", {
      type: "password",
      className: "native-input mono selectable",
      autocomplete: "new-password",
    });
    const inputConfirm = el("input", {
      type: "password",
      className: "native-input mono selectable",
      autocomplete: "new-password",
    });
    const toggleBtn = el(
      "button",
      {
        type: "button",
        className: "input-eye-btn",
        "aria-label": t("btn_reveal"),
        onClick: () => {
          pwdVisible = !pwdVisible;
          const nextType = pwdVisible ? "text" : "password";
          inputPwd.type = nextType;
          inputConfirm.type = nextType;
          toggleBtn.textContent = "";
          toggleBtn.appendChild(createSvgEyeIcon(pwdVisible));
          toggleBtn.setAttribute("aria-label", t(pwdVisible ? "btn_hide" : "btn_reveal"));
        },
      },
      createSvgEyeIcon(false)
    );
    const pwdWrap = el("div", { className: "password-field" }, inputPwd, toggleBtn);
    const copyBtn = el(
      "button",
      {
        type: "button",
        className: "btn",
        dataset: { i18n: "btn_copy" },
        onClick: () => copyToClipboard(inputPwd.value, copyBtn),
      },
      t("btn_copy")
    );
    const genBtn = el(
      "button",
      {
        type: "button",
        className: "btn",
        onClick: async () => {
          genBtn.disabled = true;
          const res = await callApi("generate_password");
          genBtn.disabled = false;
          if (res && res.ok && res.password) {
            inputPwd.value = res.password;
            inputConfirm.value = res.password;
            await runValidation();
          }
        },
      },
      t("modal_pwd_generate_btn")
    );

    const hintNode = el("div", { className: "validation-hint" }, t("modal_pwd_rules"));
    let validHintText = t("modal_pwd_rules");
    let validHintClass = "validation-hint";
    const savedCheck = el("input", { type: "checkbox" });
    const notice = el("div", { className: "inline-notice bad hidden" });
    const cancelBtn = el(
      "button",
      { type: "button", className: "btn", onClick: () => closeModal() },
      t("btn_cancel")
    );
    const applyBtn = el(
      "button",
      { type: "button", className: "btn btn-primary", disabled: true },
      t("btn_apply")
    );

    function updateApplyDisabled() {
      const matches = Boolean(inputPwd.value) && inputPwd.value === inputConfirm.value;
      if (inputConfirm.value && !matches) {
        hintNode.textContent = t("modal_pwd_mismatch");
        hintNode.className = "validation-hint bad";
      } else {
        hintNode.textContent = validHintText;
        hintNode.className = validHintClass;
      }
      applyBtn.disabled = !(isServerValid && matches && savedCheck.checked);
    }

    async function runValidation() {
      const seq = ++validationSeq;
      const val = inputPwd.value;
      isServerValid = false;
      if (!val) {
        validHintText = t("modal_pwd_rules");
        validHintClass = "validation-hint";
        updateApplyDisabled();
        return;
      }
      updateApplyDisabled();
      const res = await callApi("validate_new_password", val);
      if (seq !== validationSeq) {
        return;
      }
      isServerValid = Boolean(res && res.valid);
      if (isServerValid) {
        validHintText = t("modal_pwd_rules");
        validHintClass = "validation-hint ok";
      } else {
        validHintText = res && res.detail ? res.detail : t("err_invalid_input");
        validHintClass = "validation-hint bad";
      }
      updateApplyDisabled();
    }

    inputPwd.addEventListener("input", () => {
      void runValidation();
    });
    inputConfirm.addEventListener("input", updateApplyDisabled);
    savedCheck.addEventListener("change", updateApplyDisabled);

    applyBtn.addEventListener("click", async () => {
      if (applyBtn.disabled) {
        return;
      }
      state.modalBusy = true;
      cancelBtn.disabled = true;
      applyBtn.disabled = true;
      const res = await callApi("rotate_admin_password", inputPwd.value);
      state.modalBusy = false;
      if (!res || !res.ok) {
        if (res && (res.error_code === "not_connected" || res.error_code === "auth_failed")) {
          // Server clears session on failed re-auth; return cleanly to connect view.
          state.status = null;
          state.credentials = null;
          state.credMeta = null;
          closeModal(true);
          setView("connect");
          showNotice("connect-status", formatError(res), "bad");
          return;
        }
        notice.textContent = formatError(res);
        notice.className = "inline-notice bad";
        cancelBtn.disabled = false;
        updateApplyDisabled();
        return;
      }
      state.status = res.status;
      state.credentials = null;
      closeModal(true);
      renderWorkspace();
      showNotice("workspace-notice", t("modal_pwd_success"), "ok");
    });

    openModal({
      title: t("modal_pwd_title"),
      bodyNodes: [
        el("p", null, t("modal_pwd_lead")),
        el(
          "div",
          { className: "modal-field" },
          el("label", { className: "field-label" }, t("modal_pwd_username_label")),
          el("div", { className: "input-with-btn" }, usernameInput, copyUserBtn)
        ),
        el("div", { className: "modal-field" }, genBtn),
        el(
          "div",
          { className: "modal-field" },
          el("label", { className: "field-label" }, t("modal_pwd_input_label")),
          el("div", { className: "input-with-btn" }, pwdWrap, copyBtn)
        ),
        el(
          "div",
          { className: "modal-field" },
          el("label", { className: "field-label" }, t("modal_pwd_confirm_label")),
          inputConfirm
        ),
        hintNode,
        el(
          "label",
          { className: "checkbox-row" },
          savedCheck,
          el("span", null, t("modal_pwd_saved_check"))
        ),
        notice,
      ],
      footerNodes: [cancelBtn, applyBtn],
    });
  }

  async function openBridgeSetupModal() {
    showNotice("workspace-notice", "");
    const setupBtn = $("btn-open-bridge-modal");
    setupBtn.disabled = true;
    const preflight = await callApi("bridge_preflight");
    setupBtn.disabled = false;
    if (!preflight || !preflight.ok) {
      handleSessionError(preflight, "workspace-notice");
      return;
    }

    const ports = Array.isArray(preflight.ports) ? preflight.ports : [];
    const defaultPort = preflight.default_port || (ports[0] && ports[0].eth_id) || "ETH__1";
    const pppoeEntries = Array.isArray(preflight.pppoe) ? preflight.pppoe : [];
    const primaryPppUser = (pppoeEntries[0] && pppoeEntries[0].username) || "";

    const portSelect = el("select", { className: "native-select" });
    ports.forEach((p) => {
      const rec =
        p.eth_id === defaultPort || p.is_recommended
          ? ` — ${t("port_recommended_bridge")}`
          : "";
      const opt = el("option", { value: p.eth_id }, `${p.label || p.name || p.eth_id}${rec}`);
      if (p.eth_id === defaultPort) {
        opt.selected = true;
      }
      portSelect.appendChild(opt);
    });

    const vlanInput = el("input", {
      type: "text",
      className: "native-input mono selectable",
      value: preflight.vlan_id || "20",
    });
    const prioInput = el("input", {
      type: "text",
      className: "native-input mono selectable",
      value: preflight.vlan_pr || "0",
    });

    const backupNotice = el("div", { className: "inline-notice ok hidden" });
    const backupBtn = el(
      "button",
      {
        type: "button",
        className: "btn",
        onClick: async () => {
          backupBtn.disabled = true;
          const res = await callApi("save_backup");
          backupBtn.disabled = false;
          if (!res || !res.ok) {
            backupNotice.textContent = formatError(res);
            backupNotice.className = "inline-notice bad";
          } else if (!res.cancelled) {
            backupNotice.textContent = t("backup_saved_notice", { path: res.path || "" });
            backupNotice.className = "inline-notice ok";
          }
        },
      },
      t("btn_save_backup")
    );

    const pppContainer = el("div", { className: "cred-table" });
    if (pppoeEntries.length > 0) {
      pppoeEntries.forEach((entry) => {
        pppContainer.appendChild(
          buildCredentialRow({ label: t("field_username"), value: entry.username || "" })
        );
        pppContainer.appendChild(
          buildCredentialRow({
            label: t("field_password"),
            value: entry.password || "",
            secret: true,
          })
        );
      });
    } else if (preflight.backup_error) {
      pppContainer.appendChild(
        el("div", { className: "cred-empty" }, formatError({ error_code: preflight.backup_error }))
      );
    } else {
      pppContainer.appendChild(el("div", { className: "cred-empty" }, t("field_none_found")));
    }

    const stepNotice = el("div", { className: "inline-notice bad hidden" });
    const cancelBtn = el(
      "button",
      { type: "button", className: "btn", onClick: () => closeModal() },
      t("btn_cancel")
    );
    const applyBtn = el(
      "button",
      {
        type: "button",
        className: "btn btn-primary",
        onClick: async () => {
          state.modalBusy = true;
          cancelBtn.disabled = true;
          applyBtn.disabled = true;
          const res = await callApi(
            "apply_bridge",
            portSelect.value,
            vlanInput.value.trim(),
            prioInput.value.trim() || "0"
          );
          state.modalBusy = false;
          if (!res || !res.ok) {
            cancelBtn.disabled = false;
            applyBtn.disabled = false;
            showModalOrSessionError(res, stepNotice);
            return;
          }
          state.status = res.status;
          renderWorkspace();
          showBridgeStep2(portSelect.value, pppoeEntries, primaryPppUser);
        },
      },
      t("modal_bridge_apply_btn")
    );

    openModal({
      title: t("modal_bridge_title"),
      bodyNodes: [
        el("div", { className: "modal-section-title" }, t("modal_bridge_step1_title")),
        el(
          "div",
          { className: "modal-field" },
          el("label", { className: "field-label" }, t("modal_bridge_port_label")),
          portSelect
        ),
        el(
          "div",
          { className: "modal-field-row" },
          el(
            "div",
            { className: "modal-field" },
            el("label", { className: "field-label" }, t("modal_bridge_vlan_label")),
            vlanInput
          ),
          el(
            "div",
            { className: "modal-field" },
            el("label", { className: "field-label" }, "802.1p"),
            prioInput
          )
        ),
        el(
          "div",
          { className: "modal-section" },
          el("p", null, t("modal_bridge_backup_hint")),
          el("div", null, backupBtn),
          backupNotice
        ),
        el(
          "div",
          { className: "modal-section" },
          el("div", { className: "modal-section-title" }, t("modal_bridge_pppoe_heading")),
          pppContainer
        ),
        stepNotice,
      ],
      footerNodes: [cancelBtn, applyBtn],
    });
  }

  function showBridgeStep2(selectedEth, pppoeEntries, primaryPppUser) {
    const linkStatusBox = el("div", { className: "cred-table" });
    const step2Notice = el("div", { className: "inline-notice ok hidden" });

    function renderLinkCheck(statusObj) {
      linkStatusBox.textContent = "";
      const s = statusObj || state.status;
      if (!s) {
        return;
      }
      const ports = Array.isArray(s.ports) ? s.ports : [];
      const targetEth = (s.mode && s.mode.bridge_eth) || selectedEth;
      const bridgedPort = ports.find((p) => p.eth_id === targetEth);
      const bridgedUp = bridgedPort && String(bridgedPort.status || "").toLowerCase() === "up";
      const mgmtPorts = (s.security && s.security.wired_mgmt_ports) || [];

      linkStatusBox.appendChild(
        el(
          "div",
          { className: "summary-value" },
          el("span", { className: `s-dot ${bridgedUp ? "ok" : "off"}` }),
          `${t("modal_bridge_link_bridged")}: ${bridgedUp ? t("port_up") : t("port_empty")}`
        )
      );
      linkStatusBox.appendChild(
        el(
          "div",
          { className: "summary-value" },
          el("span", { className: `s-dot ${mgmtPorts.length > 0 ? "ok" : "off"}` }),
          `${t("modal_bridge_link_mgmt")}: ${
            mgmtPorts.length > 0 ? mgmtPorts.join(", ") : t("port_empty")
          }`
        )
      );
    }

    renderLinkCheck(state.status);

    const checkBtn = el(
      "button",
      {
        type: "button",
        className: "btn",
        onClick: async () => {
          checkBtn.disabled = true;
          const res = await callApi("refresh_status");
          checkBtn.disabled = false;
          if (!res || !res.ok) {
            step2Notice.textContent = formatError(res);
            step2Notice.className = "inline-notice bad";
            return;
          }
          state.status = res.status;
          renderWorkspace();
          renderLinkCheck(res.status);
        },
      },
      t("modal_bridge_check_links_btn")
    );

    const summaryBtn = el(
      "button",
      {
        type: "button",
        className: "btn",
        onClick: async () => {
          const s = state.status || {};
          const mode = s.mode || {};
          const portDesc = mode.bridge_port_label
            ? `${mode.bridge_port_label} (${mode.bridge_eth || selectedEth})`
            : selectedEth;
          const mgmtIp = s.lan_ip || s.host || "192.168.1.1";
          summaryBtn.disabled = true;
          const res = await callApi("save_setup_summary", portDesc, mgmtIp, primaryPppUser);
          summaryBtn.disabled = false;
          if (!res || !res.ok) {
            step2Notice.textContent = formatError(res);
            step2Notice.className = "inline-notice bad";
          } else if (!res.cancelled) {
            step2Notice.textContent = t("summary_saved_notice", { path: res.path || "" });
            step2Notice.className = "inline-notice ok";
          }
        },
      },
      t("modal_bridge_save_summary_btn")
    );

    const pppCopySection = el("div", { className: "cred-table" });
    if (pppoeEntries.length > 0) {
      pppoeEntries.forEach((entry) => {
        pppCopySection.appendChild(
          buildCredentialRow({ label: t("field_username"), value: entry.username || "" })
        );
        pppCopySection.appendChild(
          buildCredentialRow({
            label: t("field_password"),
            value: entry.password || "",
            secret: true,
          })
        );
      });
    }

    const doneBtn = el(
      "button",
      { type: "button", className: "btn btn-primary", onClick: () => closeModal() },
      t("btn_close")
    );

    openModal({
      title: t("modal_bridge_title"),
      bodyNodes: [
        el("div", { className: "modal-section-title" }, t("modal_bridge_done_title")),
        el("p", null, t("modal_bridge_done_lead")),
        pppoeEntries.length > 0 ? el("div", { className: "modal-section" }, pppCopySection) : null,
        el("div", { className: "modal-section" }, linkStatusBox, el("div", null, checkBtn)),
        step2Notice,
      ],
      footerNodes: [summaryBtn, doneBtn],
    });
  }

  function openChangeIpModal() {
    const s = state.status || {};
    const ipInput = el("input", {
      type: "text",
      className: "native-input mono selectable",
      value: s.lan_ip || s.host || "192.168.1.1",
    });
    const maskInput = el("input", {
      type: "text",
      className: "native-input mono selectable",
      value: s.lan_mask || "255.255.255.0",
    });
    const notice = el("div", { className: "inline-notice bad hidden" });
    const cancelBtn = el(
      "button",
      { type: "button", className: "btn", onClick: () => closeModal() },
      t("btn_cancel")
    );
    const applyBtn = el(
      "button",
      {
        type: "button",
        className: "btn btn-primary",
        onClick: async () => {
          state.modalBusy = true;
          cancelBtn.disabled = true;
          applyBtn.disabled = true;
          const res = await callApi(
            "change_management_ip",
            ipInput.value.trim(),
            maskInput.value.trim() || "255.255.255.0"
          );
          state.modalBusy = false;
          if (!res || !res.ok) {
            cancelBtn.disabled = false;
            applyBtn.disabled = false;
            showModalOrSessionError(res, notice);
            return;
          }
          state.status = null;
          state.credentials = null;
          state.credMeta = null;
          closeModal(true);
          setView("connect");
          $("connect-host").value = res.new_ip;
          state.detectState = "detected";
          renderDetectStatus();
          showNotice("connect-status", t("modal_ip_applied", { ip: res.new_ip }), "ok");
        },
      },
      t("btn_apply")
    );

    openModal({
      title: t("modal_ip_title"),
      bodyNodes: [
        el("p", null, t("modal_ip_lead")),
        el(
          "div",
          { className: "modal-field" },
          el("label", { className: "field-label" }, t("modal_ip_field_label")),
          ipInput
        ),
        el(
          "div",
          { className: "modal-field" },
          el("label", { className: "field-label" }, t("modal_ip_mask_label")),
          maskInput
        ),
        el("div", { className: "inline-notice warn" }, t("modal_ip_warning")),
        notice,
      ],
      footerNodes: [cancelBtn, applyBtn],
    });
  }

  async function openOfflineBackupFlow(fromNoticeId) {
    showNotice(fromNoticeId, "");
    const res = await callApi("open_offline_backup");
    if (!res || !res.ok) {
      showNotice(fromNoticeId, formatError(res), "bad");
      return;
    }
    if (res.cancelled) {
      return;
    }
    state.offline = {
      filename: res.filename || "",
      credentials: res.credentials || null,
    };
    setView("offline");
    renderOfflineView();
  }

  async function exportOfflineXmlFlow(noticeId) {
    showNotice(noticeId, "");
    const res = await callApi("export_offline_xml");
    if (!res || !res.ok) {
      handleSessionError(res, noticeId);
      return;
    }
    if (!res.cancelled) {
      showNotice(noticeId, t("xml_saved_notice", { path: res.path || "" }), "ok");
    }
  }

  async function refreshStatus() {
    if (state.view !== "app") {
      return;
    }
    const btn = $("btn-refresh");
    btn.disabled = true;
    const res = await callApi("refresh_status");
    btn.disabled = false;
    if (!res || !res.ok) {
      handleSessionError(res, "workspace-notice");
      return;
    }
    state.status = res.status;
    renderWorkspace();
  }

  function wireEvents() {
    // Disable browser context menu outside text inputs and .selectable values
    document.addEventListener("contextmenu", (event) => {
      if (!event.target.closest("input, textarea, .selectable")) {
        event.preventDefault();
      }
    });

    // Global keyboard shortcuts: Escape closes popover/modal, Cmd/Ctrl+R refreshes router status
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape") {
        if (activeHelpBtn) {
          event.preventDefault();
          closeHelpPopover();
          return;
        }
        if (!$("modal-overlay").classList.contains("hidden")) {
          event.preventDefault();
          closeModal();
          return;
        }
      }
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "r") {
        event.preventDefault();
        if (state.view === "app" && state.status) {
          void refreshStatus();
        }
      }
    });

    document.addEventListener("click", (event) => {
      const helpBtn = event.target.closest(".help-btn");
      if (helpBtn) {
        event.stopPropagation();
        openHelpPopover(helpBtn);
        return;
      }
      if (activeHelpBtn && !event.target.closest("#help-popover")) {
        closeHelpPopover();
      }
    });

    window.addEventListener("resize", closeHelpPopover);
    const workspaceMain = document.querySelector(".workspace-main");
    if (workspaceMain) {
      workspaceMain.addEventListener("scroll", closeHelpPopover, { passive: true });
    }

    // Language selector
    $("lang-select").addEventListener("change", async (event) => {
      const res = await callApi("set_language", event.target.value);
      if (res && res.ok && res.locale) {
        applyLocale(res.locale);
      }
    });

    // Connect screen events
    $("btn-redetect").addEventListener("click", () => {
      void runDiscover();
    });

    $("btn-toggle-connect-pwd").addEventListener("click", () => {
      const input = $("connect-password");
      const show = input.type === "password";
      input.type = show ? "text" : "password";
      syncConnectPasswordEye(show);
    });

    $("connect-form").addEventListener("submit", async (event) => {
      event.preventDefault();
      const host = $("connect-host").value.trim();
      const username = $("connect-username").value.trim() || "user";
      const password = $("connect-password").value;
      const btn = $("btn-connect");
      btn.disabled = true;
      showNotice("connect-status", t("connect_busy_connecting"), "");

      const elevateTimer =
        username.toLowerCase() === "admin"
          ? null
          : window.setTimeout(() => {
              if (btn.disabled && state.view === "connect") {
                showNotice("connect-status", t("connect_busy_elevating"), "");
              }
            }, 1500);

      const res = await callApi("connect", host, password, username);
      if (elevateTimer !== null) {
        window.clearTimeout(elevateTimer);
      }
      btn.disabled = false;

      if (!res || !res.ok) {
        showNotice("connect-status", formatError(res), "bad");
        return;
      }

      resetConnectPasswordInput();
      clearAllNotices();
      state.status = res.status;
      state.credentials = null;
      state.credMeta = null;
      state.drawersOpen = { pppoe: false, gpon: false, accounts: false };
      setView("app");
      setTab(res.initial_tab === "overview" ? "overview" : "reclaim");
      renderWorkspace();
    });

    $("btn-connect-offline").addEventListener("click", () => {
      void openOfflineBackupFlow("connect-status");
    });

    // Offline view events
    $("btn-offline-back").addEventListener("click", () => {
      showNotice("offline-notice", "");
      if (state.status) {
        setView("app");
      } else {
        setView("connect");
      }
    });
    $("btn-offline-open-another").addEventListener("click", () => {
      void openOfflineBackupFlow("offline-notice");
    });
    $("btn-offline-export-xml").addEventListener("click", () => {
      void exportOfflineXmlFlow("offline-notice");
    });

    // Sidebar navigation & disconnect
    document.querySelectorAll(".nav-item[data-tab]").forEach((btn) => {
      btn.addEventListener("click", () => {
        setTab(btn.dataset.tab);
      });
    });

    $("btn-disconnect").addEventListener("click", async () => {
      await callApi("disconnect");
      state.status = null;
      state.credentials = null;
      state.credMeta = null;
      resetConnectPasswordInput();
      clearAllNotices();
      setView("connect");
    });

    // Overview
    $("btn-refresh").addEventListener("click", () => {
      void refreshStatus();
    });

    // Reclaim & Security
    $("btn-lock-all").addEventListener("click", () => {
      openConfirmModal({
        titleKey: "modal_lock_all_title",
        bodyKey: "modal_lock_all_body",
        confirmKey: "reclaim_lock_all_btn",
        onConfirm: async (notice) => {
          const res = await callApi("lock_down_all");
          if (!res || !res.ok) {
            return showModalOrSessionError(res, notice);
          }
          state.status = res.status;
          renderWorkspace();
          if (res.prompt_rotate_admin) {
            closeModal(true);
            openDefaultPwdPromptModal();
            return true;
          }
          return false;
        },
      });
    });

    $("switch-cwmp").addEventListener("click", () => {
      if (!state.status) {
        return;
      }
      const currentlyBlocked = !(state.status.security && state.status.security.cwmp_enabled);
      const nextEnableCwmp = currentlyBlocked;
      openConfirmModal({
        titleKey: nextEnableCwmp ? "modal_cwmp_enable_title" : "modal_cwmp_disable_title",
        bodyKey: nextEnableCwmp ? "modal_cwmp_enable_body" : "modal_cwmp_disable_body",
        confirmKey: "btn_confirm",
        onConfirm: async (notice) => {
          const res = await callApi("set_cwmp", nextEnableCwmp);
          if (!res || !res.ok) {
            return showModalOrSessionError(res, notice);
          }
          state.status = res.status;
          renderWorkspace();
          return false;
        },
      });
    });

    REMOTE_SERVICES.forEach((cfg) => {
      $(cfg.switchId).addEventListener("click", () => {
        if (!state.status) {
          return;
        }
        const currentlyEnabled = Boolean(state.status.security && state.status.security[cfg.secKey]);
        const nextEnable = !currentlyEnabled;
        openConfirmModal({
          titleKey: nextEnable ? cfg.enableTitleKey : cfg.disableTitleKey,
          bodyKey: nextEnable ? cfg.enableBodyKey : cfg.disableBodyKey,
          confirmKey: "btn_confirm",
          onConfirm: async (notice) => {
            const res = await callApi("set_remote_service", cfg.service, nextEnable);
            if (!res || !res.ok) {
              return showModalOrSessionError(res, notice);
            }
            state.status = res.status;
            renderWorkspace();
            if (res.prompt_rotate_admin) {
              closeModal(true);
              openDefaultPwdPromptModal();
              return true;
            }
            return false;
          },
        });
      });
    });

    $("btn-open-pwd-modal").addEventListener("click", openAdminPasswordModal);

    $("switch-wifi").addEventListener("click", () => {
      if (!state.status) {
        return;
      }
      const sec = state.status.security || {};
      const currentlyOn = Boolean(sec.wifi_enabled);
      const nextOn = !currentlyOn;
      const hasWiredMgmt = Array.isArray(sec.wired_mgmt_ports) && sec.wired_mgmt_ports.length > 0;
      const bodyKey = nextOn
        ? "modal_wifi_on_body"
        : hasWiredMgmt
          ? "modal_wifi_off_wired_body"
          : "modal_wifi_off_lockout_body";

      openConfirmModal({
        titleKey: nextOn ? "modal_wifi_on_title" : "modal_wifi_off_title",
        bodyKey,
        confirmKey: "btn_confirm",
        onConfirm: async (notice) => {
          const res = await callApi("set_wifi", nextOn);
          if (!res || !res.ok) {
            return showModalOrSessionError(res, notice);
          }
          state.status = res.status;
          renderWorkspace();
          return false;
        },
      });
    });

    // Bridge Mode
    $("btn-open-bridge-modal").addEventListener("click", () => {
      void openBridgeSetupModal();
    });
    $("btn-open-ip-modal").addEventListener("click", openChangeIpModal);
    $("btn-open-revert-modal").addEventListener("click", () => {
      openConfirmModal({
        titleKey: "modal_revert_title",
        bodyKey: "modal_revert_body",
        confirmKey: "btn_revert_bridge",
        onConfirm: async (notice) => {
          const res = await callApi("revert_bridge_mode", "");
          if (!res || !res.ok) {
            return showModalOrSessionError(res, notice);
          }
          state.status = res.status;
          renderWorkspace();
          return false;
        },
      });
    });

    // Backups & Details
    $("btn-save-backup").addEventListener("click", async () => {
      const btn = $("btn-save-backup");
      btn.disabled = true;
      const res = await callApi("save_backup");
      btn.disabled = false;
      if (!res || !res.ok) {
        handleSessionError(res, "workspace-notice");
        return;
      }
      if (!res.cancelled) {
        showNotice("workspace-notice", t("backup_saved_notice", { path: res.path || "" }), "ok");
      }
    });

    $("btn-toggle-pppoe").addEventListener("click", () => {
      void toggleCredentialDrawer("pppoe");
    });
    $("btn-toggle-gpon").addEventListener("click", () => {
      void toggleCredentialDrawer("gpon");
    });
    $("btn-toggle-accounts").addEventListener("click", () => {
      void toggleCredentialDrawer("accounts");
    });
    $("btn-backups-open-file").addEventListener("click", () => {
      void openOfflineBackupFlow("workspace-notice");
    });
    $("btn-backups-export-xml").addEventListener("click", () => {
      void exportOfflineXmlFlow("workspace-notice");
    });

    // Modal overlay close controls
    $("modal-close-x").addEventListener("click", () => closeModal());
    $("modal-overlay").addEventListener("click", (event) => {
      if (event.target === $("modal-overlay")) {
        closeModal();
      }
    });
  }

  async function init() {
    if (state.initialized) {
      return;
    }
    state.initialized = true;
    setView("connect");
    wireEvents();

    const boot = await callApi("bootstrap");
    if (boot && boot.ok) {
      if (boot.locale) {
        applyLocale(boot.locale);
      }
      if (boot.discovered_host) {
        $("connect-host").value = boot.discovered_host;
        state.detectState = "detected";
      } else {
        $("connect-host").value = "192.168.1.1";
        state.detectState = "not_found";
      }
      renderDetectStatus();
    } else {
      state.detectState = "not_found";
      renderDetectStatus();
    }
  }

  function startWhenReady() {
    if (window.pywebview && window.pywebview.api) {
      void init();
      return;
    }
    window.addEventListener("pywebviewready", () => {
      void init();
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", startWhenReady);
  } else {
    startWhenReady();
  }
})();
