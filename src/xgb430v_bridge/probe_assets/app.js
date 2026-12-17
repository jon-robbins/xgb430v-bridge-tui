/* RouterReclaim Probe standalone frontend powered by window.pywebview.api */

(function () {
  "use strict";

  const state = {
    initialized: false,
    uploadEnabled: false,
    lastReport: null,
    lastMarkdown: "",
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
          node.className = String(value);
        } else {
          node.setAttribute(key, value === true ? "" : String(value));
        }
      }
    }
    for (const child of children) {
      if (child === null || child === undefined || child === false) {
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

  async function callApi(method, ...args) {
    const api = window.pywebview && window.pywebview.api;
    if (!api || typeof api[method] !== "function") {
      return { ok: false, error: "Desktop bridge is unavailable." };
    }
    try {
      return await api[method](...args);
    } catch (err) {
      return { ok: false, error: err && err.message ? err.message : String(err) };
    }
  }

  function showNotice(text, tone) {
    const box = $("probe-notice");
    if (!text) {
      box.textContent = "";
      box.className = "inline-notice hidden";
      return;
    }
    box.textContent = text;
    box.className = `inline-notice ${tone || ""}`.trim();
  }

  function setDetectStatus(kind, host) {
    const dot = $("detect-dot");
    const text = $("detect-text");
    if (kind === "detecting") {
      dot.className = "s-dot off";
      text.textContent = "Detecting router…";
    } else if (kind === "detected") {
      dot.className = "s-dot ok";
      text.textContent = `Detected ${host}`;
    } else {
      dot.className = "s-dot warn";
      text.textContent = "Not found automatically";
    }
  }

  function verdictPresentation(overall) {
    if (overall === "verified_exact") {
      return { dot: "ok", label: "Verified compatible" };
    }
    if (overall === "likely_compatible") {
      return { dot: "ok", label: "Likely compatible" };
    }
    if (overall === "partial_support") {
      return { dot: "warn", label: "Partial support" };
    }
    if (overall === "needs_auth") {
      return { dot: "info", label: "Password needed for full check" };
    }
    if (overall === "auth_failed") {
      return { dot: "bad", label: "Login failed" };
    }
    return { dot: "bad", label: "Unsupported platform" };
  }

  function statusDotClass(status) {
    if (status === "supported") {
      return "ok";
    }
    if (status === "partial") {
      return "warn";
    }
    if (status === "unsupported") {
      return "bad";
    }
    return "off";
  }

  function statusLabel(status) {
    if (status === "supported") {
      return "Supported";
    }
    if (status === "partial") {
      return "Partial";
    }
    if (status === "unsupported") {
      return "Unsupported";
    }
    return "Untested";
  }

  function renderResults(report, featureLabels, bundleInfo) {
    const feasibility = report.feasibility || {};
    const overall = feasibility.overall || "unsupported_platform";
    const vp = verdictPresentation(overall);

    $("verdict-dot").className = `s-dot ${vp.dot}`;
    $("verdict-text").textContent = vp.label;
    $("verdict-code").textContent = overall;

    const auth = (report.authenticated || {}).auth || {};
    const devFields =
      (((report.authenticated || {}).oids || {}).DEV2_DEV_INFO || {}).fields || {};
    const rootTitle = ((report.unauthenticated || {}).root || {}).title || "";
    const fallbackModel =
      overall === "needs_auth" || overall === "auth_failed" ? "Login required" : "Unknown";

    $("res-model").textContent = devFields.modelName || rootTitle || fallbackModel;
    $("res-hardware").textContent = devFields.hardwareVersion || "—";
    $("res-firmware").textContent = devFields.softwareVersion || "—";
    $("res-product-id").textContent = devFields.X_TP_ProductID || "—";

    const list = $("feature-list");
    const features = feasibility.features || {};
    const rows = [];
    for (const [key, label] of Object.entries(featureLabels || {})) {
      const item = features[key] || { status: "untested", reason: "" };
      rows.push(
        el(
          "div",
          { className: "feature-row" },
          el(
            "div",
            { className: "feature-main" },
            el("div", { className: "feature-name" }, label),
            el("div", { className: "feature-reason" }, item.reason || "")
          ),
          el(
            "span",
            { className: "feature-status" },
            el("span", { className: `s-dot ${statusDotClass(item.status)}` }),
            el("span", null, statusLabel(item.status))
          )
        )
      );
    }
    list.replaceChildren(...rows);

    const info = bundleInfo || {};
    const parts = ["report.md", "report.json", "probe.log"];
    const webCount = Number(info.web_asset_count || 0);
    if (webCount > 0) {
      parts.push(`${webCount} web JS/HTML file(s)`);
    }
    if (info.has_redacted_xml) {
      parts.push("redacted backup schema");
    }
    $("bundle-summary-text").textContent =
      `Diagnostic ZIP includes ${parts.join(", ")}. No IP addresses, MACs, passwords, or raw backups are included.`;

    const uploadBtn = $("btn-upload-report");
    if (uploadBtn) {
      uploadBtn.classList.toggle("hidden", !state.uploadEnabled);
    }

    const rawBox = $("raw-backup-opt-wrap");
    const rawChk = $("chk-include-raw-bin");
    rawChk.checked = false;
    rawBox.classList.toggle("hidden", !info.has_raw_backup);

    $("results-section").classList.remove("hidden");

    if (overall === "needs_auth") {
      showNotice(
        "TP-Link GDPR API detected. Enter your router password above to inspect model, firmware, and feature support.",
        ""
      );
    } else if (overall === "auth_failed") {
      showNotice(auth.error || "Router rejected the username or password.", "bad");
    }

    $("results-section").scrollIntoView({ behavior: "smooth", block: "start" });
  }

  async function runDetect() {
    setDetectStatus("detecting", "");
    const res = await callApi("discover");
    if (res && res.ok && res.discovered_host) {
      $("probe-host").value = res.discovered_host;
      setDetectStatus("detected", res.discovered_host);
    } else {
      if (!$("probe-host").value.trim()) {
        $("probe-host").value = "192.168.1.1";
      }
      setDetectStatus("not_found", "");
    }
  }

  async function handleRunProbe(event) {
    if (event) {
      event.preventDefault();
    }
    showNotice("");
    const btn = $("btn-run-probe");
    btn.disabled = true;
    btn.textContent = "Checking…";

    const host = $("probe-host").value.trim();
    const user = $("probe-user").value.trim() || "auto";
    const pwd = $("probe-password").value;

    const res = await callApi("run_probe", host, user, pwd);
    btn.disabled = false;
    btn.textContent = "Run Compatibility Check";

    if (!res || !res.ok || !res.report) {
      showNotice((res && res.error) || "Probe failed.", "bad");
      return;
    }

    state.lastReport = res.report;
    state.lastMarkdown = res.markdown || "";
    renderResults(res.report, res.feature_labels || {}, res.bundle_info || {});
  }

  async function handleSaveZip() {
    const includeRaw = Boolean($("chk-include-raw-bin").checked);
    const res = await callApi("save_report", "zip", includeRaw);
    if (!res) {
      return;
    }
    if (!res.ok) {
      showNotice(res.error || "Could not save diagnostic ZIP.", "bad");
      return;
    }
    if (!res.cancelled && res.path) {
      showNotice(`Saved diagnostic ZIP to ${res.path}`, "ok");
    }
  }

  async function handleUploadReport() {
    if (!state.uploadEnabled || !state.lastReport) {
      return;
    }
    const btn = $("btn-upload-report");
    btn.disabled = true;
    const orig = btn.textContent;
    btn.textContent = "Sending…";

    const res = await callApi("upload_report");
    btn.disabled = false;
    btn.textContent = orig;

    if (!res || !res.ok || !res.report_id) {
      showNotice(
        (res && res.error) || "Could not send report; use Save Report ZIP instead.",
        "bad"
      );
      return;
    }
    showNotice(
      `Report sent (ID: ${res.report_id}). Redacted bundle only — no IPs, passwords, or raw backup were sent.`,
      "ok"
    );
  }

  async function handleCopyMarkdown() {
    if (!state.lastMarkdown) {
      return;
    }
    const btn = $("btn-copy-md");
    let copied = false;
    if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
      try {
        await navigator.clipboard.writeText(state.lastMarkdown);
        copied = true;
      } catch {
        copied = false;
      }
    }
    if (!copied) {
      const ta = document.createElement("textarea");
      ta.value = state.lastMarkdown;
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
    if (copied) {
      const orig = btn.textContent;
      btn.textContent = "Copied";
      setTimeout(() => {
        btn.textContent = orig;
      }, 1500);
    } else {
      showNotice("Could not access clipboard; use Save Report ZIP instead.", "bad");
    }
  }

  function wireEvents() {
    $("probe-form").addEventListener("submit", (event) => {
      void handleRunProbe(event);
    });
    $("btn-redetect").addEventListener("click", () => {
      void runDetect();
    });
    $("btn-toggle-pwd").addEventListener("click", () => {
      const input = $("probe-password");
      const btn = $("btn-toggle-pwd");
      const show = input.type === "password";
      input.type = show ? "text" : "password";
      btn.setAttribute("aria-pressed", show ? "true" : "false");
    });
    $("btn-copy-md").addEventListener("click", () => {
      void handleCopyMarkdown();
    });
    $("btn-save-zip").addEventListener("click", () => {
      void handleSaveZip();
    });
    $("btn-upload-report").addEventListener("click", () => {
      void handleUploadReport();
    });
    $("btn-check-again").addEventListener("click", () => {
      showNotice("");
      $("probe-host").focus();
      window.scrollTo({ top: 0, behavior: "smooth" });
    });
  }

  async function init() {
    if (state.initialized) {
      return;
    }
    state.initialized = true;
    wireEvents();

    const boot = await callApi("bootstrap");
    if (boot && boot.ok) {
      state.uploadEnabled = Boolean(boot.upload_enabled);
      if (boot.discovered_host) {
        $("probe-host").value = boot.discovered_host;
        setDetectStatus("detected", boot.discovered_host);
      } else {
        $("probe-host").value = "192.168.1.1";
        setDetectStatus("not_found", "");
      }
      if (boot.mock_mode) {
        $("probe-password").placeholder = "Any password (mock mode)";
      }
    } else {
      $("probe-host").value = "192.168.1.1";
      setDetectStatus("not_found", "");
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
