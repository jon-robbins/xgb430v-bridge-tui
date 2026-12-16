# xgb430v-bridge-tui

**English** | [Català](README.ca.md) | [Español](README.es.md)

**Turn your DIGI Spain TP-Link XGB430v / XGB430v Pro into a clean GPON Bridge and lock down DIGI's operator access — directly from your terminal, with no browser extension and no opening the router.**

![xgb430v-bridge main overview and menu](docs/images/tui-overview.png)

---

## Why I built this

DIGI Spain's 10 Gbps fibre is a great deal, but the bundled TP-Link XGB430v Pro is sneaky: they sell 10 Gbps knowing most people will never use it, because four of its five Ethernet ports are capped at 1 GbE and DIGI hides the tools needed to hand off the single 10G port to your own router.

- **Hidden features:** Native GPON Bridge Mode, per-port 10G binding, and advanced settings are already in TP-Link's firmware — DIGI hides them with client-side JS (`INCLUDE_USER_RESTRICTION=1`).
- **Operator backdoor:** Ships with a hidden `admin` account and always-on TR-069/CWMP over VLAN 2 so DIGI can remotely access and overwrite your router.

I just wanted to use my own router without double NAT, browser extensions, or opening the case — so I built this. *(Verified live on DIGI XGB430v Pro v1.0 `Build 250808`: 2,338 / 2,330 Mbps on 2.5G OpenWrt, 1.01 ms latency, native `/56` IPv6, dedicated public IPv4 with Conexión Plus.)*

---

## Quick Start

> **Prefer manual clicks with minimal, auditable browser code?** Use **[`tasarren/digi-router-unlocker`](https://github.com/tasarren/digi-router-unlocker)** (Tampermonkey / browser extension) directly inside TP-Link's own web UI and follow the step-by-step **[Technical Bridge Mode How-To](docs/bridge-mode-howto.md)**. Use the standalone TUI below if you want the whole process automated with zero browser extension.

### Option 1 — Standalone download (no Python required)

Download from the **[Releases](https://github.com/jon-robbins/xgb430v-bridge-tui/releases)** page:

- **macOS (Apple Silicon):** Open `XGB430v-Bridge-macos-arm64.dmg` (Developer ID signed & Apple notarized) and double-click **`XGB430v Bridge.app`** (or drag it to Applications).
- **Windows:** Double-click `xgb430v-bridge-windows-x86_64.exe` (or run it from PowerShell / Terminal).
- **Linux:** `chmod +x xgb430v-bridge-linux-x86_64 && ./xgb430v-bridge-linux-x86_64`

### Option 2 — Run from source with [`uv`](https://docs.astral.sh/uv/) (Python 3.11+)

```bash
git clone https://github.com/jon-robbins/xgb430v-bridge-tui.git
cd xgb430v-bridge-tui
uv sync
uv run xgb430v-bridge
```

### What happens when you run it

1. **Auto-discovers your router** on `192.168.1.1` or `192.168.200.1` (or pass `--host <ip>`).
2. **Asks for one password** — enter the regular `user` password from the sticker on the router (or your `admin` password). If you enter `user`, it automatically decrypts the config backup in memory to extract the hidden `admin` password and elevates to `admin`.
3. Choose **`Set up Bridge Mode (Guided)`** — it auto-detects your fibre VLAN and port map, saves a private backup, shows your DIGI PPPoE details *before* cutting WAN, verifies physical cable links live, and leaves DIGI landline VoIP untouched.

![xgb430v-bridge guided setup wizard and post-setup checks](docs/images/tui-wizard.png)

---

## Scriptable CLI

Every action is also available as a CLI subcommand with `--dry-run` and `--yes` (credentials via `XGB430V_HOST`, `XGB430V_USER`, `XGB430V_PASSWORD`, or interactive prompt):

```bash
uv run xgb430v-bridge status                                           # inspect status (auto-elevates)
uv run xgb430v-bridge backup --out ./xgb430v-backup.bin --show-creds   # save backup + show PPPoE/SIP/GPON SN
uv run xgb430v-bridge decrypt-backup ./xgb430v-backup.bin --show-creds # decrypt an offline backup
uv run xgb430v-bridge bridge --dry-run                                 # preview GPON Bridge changes
uv run xgb430v-bridge bridge                                           # apply GPON Bridge on blue 10G port
uv run xgb430v-bridge harden --disable-wifi                            # disable remote access, CLI & Wi-Fi
uv run xgb430v-bridge revert                                           # revert back to routed PPPoE
```

![xgb430v-bridge technical WAN status and extracted ONT credentials](docs/images/tui-technical.png)

---

## Disclaimers & Compatibility Matrix

- **Tested on my unit only:** This tool was developed and verified on my own DIGI Spain router. ISPs ship multiple hardware revisions and push firmware updates that may change backup encryption (for example, switching from DES-ECB to AES), data-model fields, or port mappings without notice.
- **Use at your own risk:** Always save a `_backupcfg.bin` backup before making changes. Because this tool only uses native router settings (no firmware flashing), holding the recessed **Reset** pinhole for ~10 seconds restores factory DIGI defaults if anything goes wrong.
- **Verified on another model or firmware build?** Please open a PR updating the table below (and `recon/other-models.md`) with your exact model, hardware version, and firmware build string.

| Model | Hardware Rev | ISP / Region | Firmware Build | Status | Notes |
| --- | --- | --- | --- | --- | --- |
| **TP-Link XGB430v Pro** | `v1.0` | DIGI Spain | `0.2.0 3.2.1 v60c3.0 Build 250808 Rel.72518n` | **Verified** | Full flow: auto-elevation, GPON Bridge on `WAN/LAN5` (10G), CWMP off, hardening, backup decrypt |
| **TP-Link XGB430v** *(non-Pro, 2.5G)* | `v1.0` | DIGI Spain | *(untested)* | **Community testing needed** | Dynamic port map (`INCLUDE_WPB_ETH_PORT_MAP`) should detect the 2.5G port automatically — PRs welcome |
| **Other XGB430v / Aginet builds** | — | Any | *(untested)* | **Untested** | If `INCLUDE_AES_ENCRYPT_CONFIGFILE=1`, auto-elevation warns cleanly; direct `admin` login may still work |

---
## Documentation & Reverse-Engineering Notes

- **[Technical Bridge Mode How-To](docs/bridge-mode-howto.md)** — Exact step-by-step mechanics required to enable GPON Bridge Mode (`DEV2_ADT_WAN`, `VLAN 2` vs `VLAN 20`, `ETH__4` port binding, downstream OpenWrt/PPPoE setup, Intel `I226` EEE fix, wired management port, and GDPR/LZSS wire protocol).
- **[Reverse-Engineering & Cross-Model Recon (`recon/`)](recon/README.md)** — Agent- and developer-ready dossiers documenting verified wins, confirmed dead ends (UART/Secure Boot/SFU/PPPoE relay), full GPL/U-Boot/EU1 binary audit, TR-181 data-model map, sibling TP-Link Aginet models, and standalone XGS-PON ONT bypass options (`Huawei HN8010Ts-20`, `WAS-110` 8311):
  - [recon/xgb430v-pro.md](recon/xgb430v-pro.md) — Executive summary, wins & dead ends
  - [recon/firmware-and-gpl.md](recon/firmware-and-gpl.md) — EU1 `mkimage4_rsa2048` header, U-Boot/ATF Secure Boot SMC IDs, MTD layout, kernel modules & live DIGI vs GPL flag diffs
  - [recon/web-ui-and-datamodel.md](recon/web-ui-and-datamodel.md) — GDPR crypto quirks, `DEV2_*` OID schemas & `/main/*.htm` page map
  - [recon/other-models.md](recon/other-models.md) — Sibling TP-Link Aginet models, other DIGI 10G boxes, own-ONT hardware & verified BandaAncha threads
---

## AI disclosure
CLI app and features were developed by AI (Qwen4 35B + DeepSeek Flash 4.1 1214 + Gemini 4 Neon), but I audited all code. Also I told the model "make no mistakes" so it should be fine. 

---

## Credits & Useful Threads

Huge credit to the community researchers whose work made this tool possible:

- **[`tasarren/digi-router-unlocker`](https://github.com/tasarren/digi-router-unlocker)** — Created the browser extension / Tampermonkey userscript for the DIGI TP-Link XGB430v Pro that uncovered the client-side `INCLUDE_USER_RESTRICTION` lock, the DES-ECB backup key derivation (`40981e01`), the TP-Link LZSS backup decompressor, and the `DEV2_*` management OIDs. This TUI directly builds on those findings so users can run the entire setup cleanly from a terminal without needing a browser extension.
- **[`vvalencian/XGB430vProDigiDecrypt`](https://github.com/vvalencian/XGB430vProDigiDecrypt)** — Python credential extractor for DIGI XGB430v Pro backups.
- **[BandaAncha.eu](https://bandaancha.eu/) community threads (Spanish, verified links):**
  - [Ver datos PPPoE, GPON SN y activar modo Bridge en el router Tp-Link XGB430v de Digi](https://bandaancha.eu/foros/obtener-datos-pppoe-activar-modo-bridge-1759153) — Main UI bridge-mode & PPPoE/GPON SN thread (*AsTuRkInG* / *Barquillo*)
  - [Script para extraer credenciales admin del router Tp-Link XGB430v Pro de Digi](https://bandaancha.eu/foros/script-python-extraer-credenciales-admin-1761260) — Python admin credential extraction discussion
  - [Reseteo de interfaz WAN con Tp-Link XGB430v modo bridge y intel I226 en OpenWrt](https://bandaancha.eu/foros/reseteo-interfaz-wan-tp-link-xgb430v-1761619) — Intel `I226-V` 2.5G bridge-mode link-reset troubleshooting under OpenWrt
  - [Tp-Link XGB430v Pro modo Bridge con Asus rt-be88u Fibra 10Gbit](https://bandaancha.eu/foros/tp-link-xgb430v-pro-modo-bridge-asus-rt-1759615) — 10 Gbps bridge setup with third-party Asus router
  - [Cómo sustituir el router de la fibra Digi 10Gb por un ONT XGS-PON y router propio](https://bandaancha.eu/foros/sustituir-router-zte-f8648p-ont-xgspon-1749897) — Replacing the DIGI router completely with an external XGS-PON ONT + own 10G router
  - [FAQ configuraciones y soluciones para Digi: router propio, telefonía, etc.](https://bandaancha.eu/foros/hilos-sobre-configuraciones-soluciones-1742255) — Master DIGI third-party router & VoIP FAQ index
  - [Cómo es el router TP-Link XGB430v de fibra Pro-Digi 10 Gb](https://bandaancha.eu/articulos/digi-estrena-nuevo-router-wifi-7-fibra-11577) — Hardware overview article

## Licence

MIT — see [LICENSE](LICENSE).
