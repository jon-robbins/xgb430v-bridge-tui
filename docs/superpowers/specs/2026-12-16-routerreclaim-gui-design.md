# RouterReclaim Desktop GUI Design

**Date:** 2026-12-16  
**Repository:** `xgb430v-bridge-tui`  
**Status:** Ready for owner approval (builder check complete)

---

## 1. Intent and Why

The current `xgb430v-bridge-tui` terminal app solves a real problem for DIGI Spain TP-Link XGB430v / XGB430v Pro owners, but its terminal interface feels like a hacking tool and frames the entire workflow around GPON Bridge Mode.

The GUI — named **RouterReclaim** — makes the tool accessible to everyday users and shifts the product centre of gravity:

- **Security lockdown is the universal value add.** Almost any DIGI customer benefits from shutting off ISP remote control (TR-069/CWMP), closing remote/debug access, and replacing factory passwords — even if they intend to keep using the TP-Link box as their main Wi-Fi router.
- **Bridge Mode is optional.** Users who want to plug in their own downstream router should have a clean, safe Bridge Mode section, completely separated from security lockdown.
- **Free exploration replaces a forced linear script.** The CLI/TUI remains ideal for a step-by-step automated flow; the GUI lets users click freely between independent sections, inspect what is active, and change only what they understand and want.
- **Established desktop feel.** The app must look and read like a calm, mainstream desktop utility (such as macOS System Settings or AirPort Utility), not a terminal wrapper or an AI-generated web dashboard.

---

## 2. Goals, Non-Goals, and Anti-Goals

### Goals
- Ship a native-feeling **RouterReclaim** desktop GUI for **macOS (`.dmg`)** and **Windows (`.exe`)**.
- Keep **Linux** on the existing **TUI** (and preserve all scriptable `xgb430v-bridge` CLI subcommands across every platform).
- Separate **Reclaim & Security** from **Bridge Mode** as independent top-level sections.
- Present every setting using a three-part copy hierarchy: **plain-English title → plain-language overview → muted technical line** underneath.
- Reuse the verified Python core (`client.py`, `crypto.py`, `backup.py`, `operations.py`, `i18n.py`) without rewriting router wire protocol or backup decryption logic.
- Support **English, Catalan (`Català`), and Spanish (`Español`)**, auto-detected from OS locale with an in-app switcher.
- Provide safe guardrails for every state-changing action (confirmations, backup-before-bridge, credential copy before cutting WAN, Wi-Fi lockout warning, offline backup inspection).

### Non-Goals
- Rewriting the TP-Link GDPR crypto, LZSS backup decryptor, or TR-181 client in another language (Rust/Swift/TypeScript).
- Building a Linux GUI release binary (Linux stays TUI/CLI).
- Flashing custom firmware or unlocking UART/bootloader (native router settings only).
- Adding remote/cloud accounts, telemetry, auto-updaters, or multi-router fleet management.
- Breaking or renaming the GitHub repository URL, Python package name (`xgb430v-bridge-tui`), or existing CLI subcommands (`xgb430v-bridge status|backup|decrypt-backup|bridge|harden|revert`).

### Anti-Goals (what would make this a failure even if it works technically)
- **AI-dashboard clutter:** Coloured pill/bubble badges plastered across rows, heavy gradients, glowing shadows, or marketing fluff.
- **Jargon-first copy:** Leading with `TR-069`, `CWMP`, `DEV2_ADT_WAN`, `ETH__4`, or `PPPoE` without first explaining what the setting means in plain language.
- **Coupling lockdown to Bridge Mode:** Making users walk through Bridge Mode to disable DIGI remote control.
- **Generic packaging:** Shipping with a default PyInstaller icon or spawning a visible Terminal window on macOS/Windows.
- **Breaking Linux portability:** Pulling GUI frameworks into Linux installs or Linux CI builds.

---

## 3. Decisions Made by the Owner

1. **App name:** **RouterReclaim**.
2. **Platform split:** macOS (`.dmg`) and Windows (`.exe`) ship the GUI; Linux stays TUI.
3. **Primary focus:** Removing DIGI's operator access and securing the router for the owner stands alone as the primary value add, strictly separated from optional Bridge Mode.
4. **Navigation model:** Free exploration via a **left sidebar** with four independent sections:
   - **Overview**
   - **Reclaim & Security**
   - **Bridge Mode** *(labelled Optional)*
   - **Backups & Details**
5. **Visual style:** Native desktop utility look — hairline grouped inset lists, native toggle switches, crisp native-style buttons, plain status text with simple 7px solid status dots, OS-aware light and dark themes, and **no coloured pill/bubble badges**.
6. **Copy hierarchy:** Every user-facing setting and card uses:
   1. **Plain-English title** (human outcome, e.g. *"Block DIGI remote control"*)
   2. **Plain-language overview** (1–2 concise sentences explaining what it does and whether internet/landline stay up)
   3. **Technical line** (quiet muted monospace line underneath, e.g. `Technical: TR-069 / CWMP · ACS management server`)

---

## 4. Architecture and Design (Agent Calls Marked Explicitly)

### 4.1 Desktop Shell & Dependency Split *(Agent call — approved)*
- **Framework:** **PyWebView** (`pywebview>=5.0`), rendering local HTML/CSS/JS inside Apple's native `WKWebView` on macOS and Microsoft Edge `WebView2` on Windows.
- **In-process bridge:** UI communicates with Python strictly via PyWebView's JS-to-Python API (`window.pywebview.api`). Do **not** bind a local HTTP server port.
- **Zero frontend build toolchain:** Bundle self-contained static HTML, CSS, and vanilla ES-module JS assets inside `src/xgb430v_bridge/gui_assets/` so the codebase remains simple, auditable, and free of Node/npm build steps.
- **Optional dependency isolation:** Declare GUI packages under `[project.optional-dependencies]` as `gui = ["pywebview>=5.0"]` in `pyproject.toml`. Base installs and Linux builds do not install `pywebview`.
- **Entry points:**
  - Keep `xgb430v-bridge = "xgb430v_bridge.cli:main"` unchanged for CLI and TUI use.
  - Add `routerreclaim = "xgb430v_bridge.gui:main"` (and `src/xgb430v_bridge/gui.py` as the PyInstaller GUI entry point for macOS and Windows).
  - If someone invokes `routerreclaim` without the `gui` extra installed, print a clear message pointing them to `uv sync --extra gui` or `xgb430v-bridge` (TUI).

### 4.2 Concurrency & Router Session Safety *(Agent call)*
- `XGB430vClient` uses sequential TP-Link GDPR session state and sequence numbers and is **not thread-safe**.
- The GUI bridge controller (`GuiController`) must guard all router RPCs with a lock (`threading.Lock`) and run network/router calls off the main UI thread (PyWebView executes JS API calls on worker threads, which keeps the UI responsive; locking serialises concurrent clicks safely).
- Any operation that changes credentials (`/cgi/auth` via `rotate_password`) logs the router out automatically. The controller must immediately re-authenticate as `admin` with the new `admin` password so the GUI session stays seamlessly connected.
- Never auto-retry on `LoginLockedError` (router error `71234` lockout); surface a clear countdown/wait explanation immediately.

### 4.3 Core Engine Extensions (`operations.py`) *(Agent call)*
Reading `src/xgb430v_bridge/operations.py` and `tui.py` showed two gaps for standalone security control that must be closed cleanly in `operations.py` (shared by GUI, TUI, and CLI):

1. **Standalone CWMP control:** Today `DEV2_MANAGEMENT_SERVER.enableCWMP = "0"` is only set inside `enable_bridge()`, not inside `harden_router()`. Add:
   - `set_cwmp_enabled(client, enabled: bool, *, dry_run: bool = False) -> list[str]`
   - Add `disable_cwmp: bool = False` (or `True` for `Lock Down All` in GUI; keep existing `harden_router` default backward-compatible for CLI/tests unless explicitly passed as `disable_cwmp=True` so existing tests and `xgb430v-bridge harden` flags stay predictable). *(Builder note: verify existing tests in `tests/` and keep all existing signatures backward-compatible.)*
2. **Bidirectional Wi-Fi control:** Today `harden_router(disable_wifi=True)` can only turn radios off (`primaryEnable = "0"`). Add:
   - `set_wifi_enabled(client, enabled: bool, *, dry_run: bool = False) -> list[str]` so the GUI's Wi-Fi switch can turn radios both off and back on cleanly.
3. **Combined lock-only remote/debug hardening *(Agent call)*:** Keep `harden_router(...)` as a lock-only operation covering remote HTTP/HTTPS, Telnet, and SSH (the six flags in `DEV2_HTTP_CFG`, `DEV2_TELNET_CFG`, and `DEV2_SSH_CFG`). Do **not** add a GUI switch to re-enable plaintext WAN HTTP or Telnet — once closed, the UI shows `● Closed`.

### 4.4 Screens and User Flows

#### Screen 0: Connect (Launch Screen)
- Displayed on launch before connecting to a router.
- **Auto-discovery:** Runs `discover_router_ip()` in the background on launch (`192.168.1.1` / `192.168.200.1`), showing the detected address in a clean host field that the user can override with a custom IP if needed.
- **Single password sign-in:** One password input explaining in plain language: *"Enter the `user` password from the sticker on your router, or your `admin` password."* Uses `smart_login()` to elevate automatically to `admin` in memory when given the `user` password.
- **In-progress clarity:** Shows calm, human status text while connecting (e.g. *"Connecting to router…"* → *"Unlocking full administrator access…"*).
- **Clear error handling:**
  - Router unreachable → explain checking Ethernet/Wi-Fi connection to the router and offer to edit the IP address.
  - Wrong password → clear message without scary tracebacks.
  - Login locked (`LoginLockedError`) → explain the router temporarily locked sign-ins after failed attempts and to wait ~60 seconds before trying again.
  - AES-encrypted backup (`INCLUDE_AES_ENCRYPT_CONFIGFILE=1`) → explain that automatic `admin` elevation is unsupported on this firmware and the user can sign in directly if they already know their `admin` password.
- **Offline backup entry:** Quiet secondary action at the bottom: **"Open an offline backup file…"** — opens a native OS file picker, runs `decrypt_backup` + `extract_credentials`, and displays the extracted details in a clean read-only offline view without needing a router connection.
- **Language switcher:** Available in the title bar from the very first screen (`English`, `Català`, `Español`).

#### Persistent Window Shell (Once Connected)
- **Window chrome:** Standard OS title bar + custom in-window top bar showing `RouterReclaim` and the language selector (`English ▾`). Minimum window size ~860×580 (comfortable default ~960×640) so layouts never cramp.
- **Left sidebar (~205–220px):**
  - Top device block: router model (e.g. `TP-Link XGB430v Pro`), IP address, and signed-in role (`192.168.1.1 · Admin`).
  - Navigation buttons: **Overview**, **Reclaim & Security**, **Bridge Mode** *(Optional)*, **Backups & Details**.
  - Footer: live connection status (`● Connected`), firmware build string, and a **Disconnect** button (calls `client.logout()`, clears in-memory credentials/passwords, returns to Connect screen).
- **Default landing section after sign-in *(Agent call)*:** Land on **Reclaim & Security** if ISP remote access (CWMP or remote HTTP/Telnet/SSH) is still active, or **Overview** if the router is already reclaimed.

#### Section 1: Overview
- Header with **Refresh** button (`fetch_status`).
- **Summary** inset 2×2 key-value grid:
  - *Router mode:* Standard Router (Routed) vs Fibre Bridge Mode (showing bridged port).
  - *ISP remote access:* Plain status with 7px dot (`● Active — not yet reclaimed` / `● Blocked`).
  - *Landline phone:* Plain status (`● Configured & untouched` / `● Not configured`).
  - *Management address:* Current LAN IP (e.g. `192.168.1.1`).
- **Back-Panel Ethernet Ports** inset strip:
  - Dynamically renders every port from `status.eth_port_labels` / `eth_port_aliases` / `status.eth_ports` (works for 5-port XGB430v Pro with 10G blue WAN/LAN5 and sibling models with 2.5G or different port maps).
  - Highlights the recommended high-speed WAN/LAN port subtly with the accent border; shows live `● Up` / `● Empty` per port.
- Quiet recovery reassurance footer: *"RouterReclaim only changes built-in router settings — no firmware is flashed. Holding the recessed Reset pinhole for 10 seconds restores DIGI factory defaults."*

#### Section 2: Reclaim & Security *(Primary Section)*
- Header with a single primary button: **Lock Down All** (disabled/labelled appropriately once CWMP and remote/debug access are all off).
  - Clicking **Lock Down All** opens a plain-English confirmation dialog listing exactly what will be turned off (DIGI remote control + remote web/Telnet/SSH; does **not** touch Wi-Fi or Bridge Mode), with technical lines underneath. If the factory `admin` password is still active (`status.admin_default_pwd != "0"`), offers a follow-up step to rotate it.
- **Group: Operator & Remote Access**
  1. **Block DIGI remote control**
     - Overview: *"Stops your ISP from inspecting, changing, or resetting this router over the fibre line. Your internet and landline stay working normally."*
     - Technical: `TR-069 / CWMP · ACS management server`
     - Control: Plain status (`● Allowed` / `● Blocked`) + native two-way toggle switch via `set_cwmp_enabled` (with a plain confirmation dialog before toggling either way, including a warning if re-enabling ISP remote control).
  2. **Turn off remote login & debug access** *(Agent call: combined, lock-only)*
     - Overview: *"Closes remote web admin pages and hidden command-line access so the router can only be managed locally."*
     - Technical: `Remote HTTP/HTTPS, Telnet, SSH`
     - Control: Plain status (`● N open` + **`Close All…`** button when any of the six flags is enabled; plain `● Closed` status once all six are disabled). Intentionally lock-only so the app never accidentally re-opens plaintext remote HTTP or Telnet.
- **Group: Accounts & Wireless**
  3. **Replace factory admin password** *(Agent call: `admin` account only in v1)*
     - Overview: *"Changes the hidden administrator password so only you can sign in with full control."* (Scoped to the verified `admin` `/cgi/auth` flow; rotating the `user` account from an `admin` session is unverified on live firmware and deferred until tested on hardware.)
     - Technical: `Local admin web account (/cgi/auth)`
     - Control: **Change Password…** button opening a modal:
       - Option to **Generate strong password** (18 chars satisfying `validate_router_password`) or type manually with live rule validation (6–32 chars, no spaces, ≥2 character types, differs from current).
       - Copy button + mandatory checkbox *"I have saved this new password somewhere safe"* before the **Apply** button enables.
       - Calls `rotate_password(client, username="admin", ...)` and automatically re-authenticates as `admin` in the background after `/cgi/auth` logs out.
  4. **Router Wi-Fi radios**
     - Overview: *"Keep this on if you use this box as your main Wi-Fi router. Turn off only if you use another Wi-Fi system."*
     - Technical: Dynamically lists detected bands from `status.wifi_bands` (e.g. `2.4 GHz, 5 GHz, and 6 GHz wireless interfaces`).
     - Control: Plain status (`● On` / `● Off`) + native toggle switch.
     - **Lockout guardrail:** When toggling **Off**, check `active_mgmt_lan_ports(status, exclude_eth=bridged_eth)`. If no wired management LAN port is detected `Up`, show a strong warning confirmation explaining the user could lose access over Wi-Fi and need an Ethernet cable (or Reset pinhole) to reconnect.

#### Section 3: Bridge Mode *(Optional)*
- Lead copy explicitly clarifies: *"Optional. Only needed if you want to plug in your own router and let it handle internet, Wi-Fi, and firewall."*
- **Group: Pass Fibre Directly to Your Own Router**
  1. **Enable Fibre Bridge Mode** (or status indicator when already bridged)
     - Overview: *"Turns this box into a pure fibre converter on the blue 10G port so your own router gets a direct connection without double routing. Landline phone keeps working."*
     - Technical: Dynamically shows detected VLAN and recommended port (e.g. `GPON Bridge · VLAN 20 · Port ETH__4 (WAN/LAN5)`).
     - Clicking **Set Up Bridge…** opens a clean multi-stage modal/sheet (not forced until the user asks for Bridge Mode):
       - **Pre-flight & Backup:** Auto-detects internet VLAN (`20` / `2`) and port (user can choose another port from `eth_port_labels` if needed), offers a one-click **Save Safety Backup…** (native Save dialog) before making changes, and displays the user's **Internet login (PPPoE username, password, VLAN)** with **Copy** buttons *before* WAN is cut.
       - **Confirm & Apply:** Plain-English summary of changes (disable CWMP if still on, disable routed PPPoE WAN, create GPON Bridge WAN on chosen port, leave VoIP untouched) + Apply button calling `enable_bridge()`.
       - **Post-setup verification:** Shows live port link indicators for the bridged port and management LAN ports with a **Check Cable Links** button so the user can plug in their own router and confirm links are Up, plus a button to save a plain-text setup summary if desired.
  2. **Management address**
     - Overview: *"Change this router's local IP (for example to 192.168.200.1) so it does not clash with your own router on 192.168.1.1."*
     - Technical: `Default LAN IPv4 (currently <lan_ip>)`
     - Clicking **Change IP…** opens a modal pre-filled with `192.168.200.1` / `255.255.255.0`, validates via `change_lan_ip(..., dry_run=True)`, warns that the router address will change (and may drop the current connection), applies it, and returns gracefully to the Connect screen pre-filled with the new IP.
  3. **Return to standard router mode**
     - Overview: *"Undoes Bridge Mode and restores normal routed internet on this box."*
     - Technical: `Re-enable routed PPPoE WAN, remove bridge WAN`
     - Shown/enabled when a GPON Bridge WAN is active; confirmation modal calls `revert_bridge()`.

#### Section 4: Backups & Connection Details
- Header with **Save Backup…** primary button (opens native OS Save File dialog defaulting to `xgb430v-backup-YYYYMMDD-HHMMSS.bin`, calls `download_and_decrypt_backup(client, save_path=...)` with `0o600` permissions on POSIX, caches extracted credentials in memory for the session).
- **Group: Saved Connection Details**
  - All sensitive values are **masked by default** (`••••••••`) until the user clicks **Reveal & Copy** (or individual reveal/copy buttons). If credentials have not been fetched yet in this session (e.g. user signed in directly as `admin`), clicking Reveal fetches and decrypts the backup in memory on demand (handling AES error cleanly if applicable).
  1. **Internet login (for your own router)** — Overview + Technical (`PPPoE credentials · VLAN <id>`) → username, password, copy buttons.
  2. **Fibre serial & landline details** — Overview + Technical (`GPON SN · SIP VoIP credentials`) → GPON serial/password, SIP username/password, copy buttons.
  3. **Router accounts** — Overview + Technical (`Local admin & user passwords from backup`) → revealed only on demand.
  4. **Inspect an offline backup file** — Overview + Technical (`DES-ECB + TP-Link LZSS backup decryption`) → opens native OS Open File dialog (`*.bin`), decrypts locally without calling the router, and displays the extracted fields cleanly (with optional **Export Decrypted XML…** via Save dialog if helpful).

---

## 5. Internationalisation (i18n) *(Agent call)*

- Reuse `src/xgb430v_bridge/i18n.py` (`detect_language()`, `SUPPORTED_LANGS = ("en", "ca", "es")`) so locale detection on macOS (`AppleLanguages`), Windows (`GetUserDefaultUILanguage`), and `XGB430V_LANG` stays consistent across CLI, TUI, and GUI.
- Store GUI translation strings in a dedicated catalogue (e.g. `gui_i18n.py` or JSON files bundled in `gui_assets/locales/{en,ca,es}.json`) so every title, overview, technical line, modal, and error message is translated into natural English, Catalan, and Spanish — preserving the **Title → Overview → Technical** hierarchy in all three languages.
- Switching language in the title bar updates all visible UI text immediately without disconnecting from the router.

---

## 6. Visual Design, App Icon, and Packaging

### Visual Design Rules
- System font stack (`-apple-system, BlinkMacSystemFont, "SF Pro Text", "Segoe UI", system-ui, sans-serif`) and `ui-monospace` for technical lines, IPs, and credentials (`font-variant-numeric: tabular-nums`).
- Follow OS light/dark preference automatically via `prefers-color-scheme`.
- Neutral surfaces with 1px hairlines, tight native border radii (`6px` buttons, `8px` grouped inset containers), a single restrained system blue accent (`#0066cc` light / `#0a84ff` dark), and solid 7px status dots paired with plain status words.
- Disable accidental text selection on UI chrome (`user-select: none`) while keeping credentials, IPs, and technical lines selectable and copyable. Disable browser dev-menu right-click outside text inputs and selectable values.

### App Icon *(Agent call)*
- Create a clean, minimal geometric **RouterReclaim** vector icon (e.g. a restrained shield/lock combined with a subtle fibre/router motif in the app's slate-and-blue palette — no busy gradients or AI illustrations) stored in `packaging/icons/`:
  - Source SVG (`routerreclaim.svg`)
  - Generated macOS `RouterReclaim.icns`
  - Generated Windows `RouterReclaim.ico`

### Packaging & Release Artifacts
- **macOS (`scripts/build-macos-dmg.sh` and `.github/workflows/release.yml`):**
  - Build **`RouterReclaim.app`** directly via PyInstaller `--onedir --windowed` targeting `src/xgb430v_bridge/gui.py`, bundling `gui_assets/`, setting `CFBundleName` / `CFBundleDisplayName` = `RouterReclaim`, `CFBundleIdentifier` = `com.jonrobbins.routerreclaim`, `CFBundleIconFile` = `RouterReclaim`, and `LSMinimumSystemVersion` = `12.0`.
  - Remove the need for `packaging/macos/launcher.c` (Terminal.app wrapper) in the GUI app bundle (the `.app` opens the native `RouterReclaim` window directly!).
  - Preserve Developer ID signing of all nested Mach-O binaries with Hardened Runtime, notarisation, and stapling for both `RouterReclaim.app` and **`RouterReclaim-macos-arm64.dmg`**.
- **Windows (`.github/workflows/release.yml`):**
  - Build **`RouterReclaim-windows-x86_64.exe`** via PyInstaller `--onefile --windowed` targeting `src/xgb430v_bridge/gui.py` with `RouterReclaim.ico` and bundled `gui_assets/`.
  - If Microsoft Edge WebView2 Runtime is missing on an older Windows 10 host, catch the startup error and show a native Windows message box (`ctypes.windll.user32.MessageBoxW`) explaining how to install Microsoft Edge WebView2 Runtime with the official Microsoft URL rather than silently failing.
- **Linux (`.github/workflows/release.yml`):**
  - Unchanged: builds **`xgb430v-bridge-linux-x86_64`** (TUI + CLI) without installing the `gui` extra.
- **Git hygiene:** Add `.superpowers/` to `.gitignore`.

---

## 7. Testing and Verification

- **Automated tests (must pass in headless Linux CI without a display server):**
  - Unit tests for new `operations.py` helpers (`set_cwmp_enabled`, `set_wifi_enabled`, updated `harden_router` options).
  - Unit tests for `GuiController` API methods (connect/smart-login, status formatting, CWMP toggle, remote access lockdown, Wi-Fi lockout check, password rotation + auto-relogin, bridge preflight/apply/revert, LAN IP change, offline backup decryption, disconnect clearing secrets) using mocked `XGB430vClient`.
  - Translation parity tests verifying every GUI i18n key exists across `en`, `ca`, and `es` with no missing placeholders.
  - Existing CLI/TUI/crypto/backup/operations test suite continues to pass with `ruff check src tests` and `pytest -v`.
- **Manual visual & packaging verification on macOS:**
  - Launch `RouterReclaim` locally in light and dark modes; verify zero pill badges, proper **Title → Overview → Technical** hierarchy, responsive clicks, language switching (`en`/`ca`/`es`), native Save/Open dialogs, and offline backup decryption.
  - Build and inspect `RouterReclaim.app` and `RouterReclaim-macos-arm64.dmg` via `./scripts/build-macos-dmg.sh` (verifying icon, signature, and clean launch without Terminal.app).

---

## 8. Constraints and What Is Left to the Builder

### Constraints
- All existing CLI subcommands (`xgb430v-bridge ...`), TUI behaviour on Linux, and existing unit tests must remain backward-compatible.
- Sensitive values (passwords, PPPoE, SIP, GPON SN) must never be logged to stdout/stderr or written to disk unprompted; saved `.bin` backups must use `0o600` permissions on POSIX.
- No local HTTP server ports opened by the GUI; no telemetry or outbound internet calls (only LAN requests to the user's router).

### Left to the Builder
- Internal module layout inside `src/xgb430v_bridge/` (e.g. `gui.py` + `gui_api.py` + `gui_assets/`), exact JS/CSS file organisation, and modal markup mechanics.
- Exact implementation of PyInstaller data-file bundling (`--add-data` / `.spec` file) for `gui_assets/` on macOS and Windows.
- Whether `packaging/macos/launcher.c` is deleted or kept in git history only (delete cleanly if unused once `RouterReclaim.app` launches directly).
- Exact visual spacing, icon SVG geometry (within the minimal established constraint), and keyboard shortcut conveniences (e.g. `Esc` to close modals, `Cmd/Ctrl+R` to refresh status).
- README updates (`README.md`, `README.ca.md`, `README.es.md`) documenting the new macOS/Windows `RouterReclaim` downloads alongside the Linux TUI and CLI.
