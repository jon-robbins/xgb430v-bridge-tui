# xgb430v-bridge-tui

**Turn your DIGI Spain TP-Link XGB430v / XGB430v Pro into a clean GPON Bridge and lock down DIGI's operator access — directly from your terminal, with no browser extension and no opening the router.**

![xgb430v-bridge main overview and menu](docs/images/tui-overview.png)

---

## Why I built this

First, credit where it's due: **DIGI Spain's 10 Gbps fibre (*PRO-DIGI*) is a genuinely great deal.** One reason they can offer 10 Gbps service at such a low price, though, is that the bundled ISP router effectively limits how much of that bandwidth you can actually use in practice: four of its five Ethernet ports are capped at **1 GbE**, leaving only a **single 10G port** (the blue `WAN/LAN5` port), and DIGI makes it hard to hand that connection off cleanly to your own multi-gigabit or 10G router/switch:

- **No bridge mode in the stock UI:** DIGI hides bridge mode and most advanced settings so you are pushed into double NAT behind their box (and enabling features like DoS protection disables hardware NAT acceleration and tanks throughput).
- **Hidden operator backdoor:** The router ships with a hidden `admin` account (whose password is never shown to you) and an always-on **TR-069 / CWMP** remote-management channel running on a separate VLAN (`VLAN 2`), allowing DIGI to reach your router and silently overwrite your configuration even if you disconnect Internet PPPoE.
- **Locked-down UI over capable firmware:** Under the hood, TP-Link's firmware already includes native GPON Bridge Mode, per-port 10G binding, SSH/Telnet, advanced firewall, and QoS — DIGI simply hides them with client-side JavaScript flags (`INCLUDE_USER_RESTRICTION=1`).

I just wanted to use my own router (OpenWrt) at full speed without double NAT, without installing Tampermonkey/browser extensions, and without cracking open the router enclosure for UART. So I built this standalone TUI.

Tested live on **DIGI Spain TP-Link XGB430v Pro v1.0** (`0.2.0 3.2.1 v60c3.0 Build 250808 Rel.72518n`, Airoha EN7581) — verified at **2,338 / 2,330 Mbps** symmetric (2.5G OpenWrt `eth1` ceiling), **1.01 ms** idle latency, **0% packet loss**, and native **`/56` IPv6 Prefix Delegation**.

---

## Quick Start

### Option 1 — Standalone executable (no Python required)

Download the pre-built binary for **Windows (`.exe`)**, **macOS**, or **Linux** from the **Releases** page and run it in a terminal:

```bash
./xgb430v-bridge
```

### Option 2 — Run from source with [`uv`](https://docs.astral.sh/uv/) (Python 3.11+)

```bash
git clone https://github.com/jon-robbins/xgb430v-bridge-tui.git
cd xgb430v-bridge-tui
uv sync
uv run xgb430v-bridge
```

### What happens when you run it

1. **Auto-discovers your router** on `192.168.1.1` or `192.168.200.1` (or pass `--host <ip>`).
2. **Asks for one password** — just enter the regular `user` password printed on the sticker on the router (or your `admin` password). If you enter the `user` password, the tool automatically downloads and decrypts the router's config backup in memory to extract the hidden `admin` password and elevates itself to `admin`.
3. Choose **`Set up Bridge Mode (Guided)`** — it auto-detects your fibre Internet VLAN and port layout, saves a private backup, shows your DIGI PPPoE details *before* switching to Bridge Mode, verifies physical cable links live, and leaves DIGI landline VoIP untouched.

![xgb430v-bridge guided setup wizard and post-setup checks](docs/images/tui-wizard.png)

---

## Scriptable CLI

Every operation is also available as a non-interactive CLI subcommand with `--dry-run` and `--yes` (credentials can be passed via `XGB430V_HOST`, `XGB430V_USER`, and `XGB430V_PASSWORD`):

```bash
# Inspect router status (auto-detects IP and elevates `user` -> `admin`)
uv run xgb430v-bridge status

# Save encrypted config backup (0600) and show PPPoE / SIP / GPON SN / VLAN
uv run xgb430v-bridge backup --out ./xgb430v-backup.bin --show-creds

# Decrypt an offline _backupcfg.bin without connecting to the router
uv run xgb430v-bridge decrypt-backup ./xgb430v-backup.bin --show-creds

# Preview GPON Bridge Mode changes without writing
uv run xgb430v-bridge bridge --dry-run

# Apply GPON Bridge Mode on the blue 10G WAN/LAN5 port (auto-detected)
uv run xgb430v-bridge bridge

# Disable remote HTTP/HTTPS, Telnet, SSH (and optionally DIGI Wi-Fi radios)
uv run xgb430v-bridge harden --disable-wifi

# Revert back to stock routed PPPoE mode
uv run xgb430v-bridge revert
```

![xgb430v-bridge technical WAN status and extracted ONT credentials](docs/images/tui-technical.png)

---

## Technical Overview: How Bridge Mode works on the XGB430v Pro

### 1. Why it looked like GPON Bridge Mode didn't exist

Early investigations (including mine!) concluded the DIGI firmware had no GPON Bridge Mode for three misleading reasons:

1. `/main/ethWanEdit.htm` (the Ethernet WAN editor) hardcodes `accessMode = 'EWAN'`, making `Bridge` look EWAN-only.
2. Clicking **Edit** on DIGI's existing `pppoe_gpon_20_1` locks `connType` to `PPPoE`, and the router's restricted Telnet CLI (`wan set service --protocol ...`) omits `bridge`.
3. `INCLUDE_GPON_SFU = 0` and `TCSUPPORT_PON_SFU_HGU_HYBRID` is unset in the SDK, so pure SFU-ONT mode is not compiled in.

Inspecting `/main/wan.htm` revealed the missing piece: **GPON WAN does not use `ethWanEdit.htm` — it loads `/main/div.htm` and `/main/intfBindTS.htm`**. When clicking **Add** (`editingIndex == 0`), `div.htm` natively offers `<option value='Bridge'>Bridge</option>` for `INCLUDE_PON_GPON` (`connType = "Bridge"`, `maxMTUSize = 1500`, `NATEnabled = 0`), and `intfBindTS.htm` exposes per-port Ethernet binding whenever `serviceType` is `Others` (not `Internet`).

### 2. What is actually required on the router

A live read of `DEV2_ADT_WAN` on a stock DIGI Spain XGB430v Pro shows two separate PON WAN interfaces:

| Name | `accessMode` | `connType` | `serviceType` | VLAN / 802.1p | Interface |
| --- | --- | --- | --- | --- | --- |
| `ipoe_gpon_2_0_s` | `PON` | `StaticIP` | `VOIP,TR069` | `2` / `5` | `pon.2` |
| `pppoe_gpon_20_1` | `PON` | `PPPoE` | `Internet` | `20` / `0` | `ppp0` |

Because **TR-069 / CWMP and VoIP live on their own independent VLAN 2 (`pon.2`)**, four exact steps are needed:

1. **Disable TR-069 / CWMP first (`DEV2_MANAGEMENT_SERVER.enableCWMP = "0"`):** Because `pon.2` stays connected even when Internet PPPoE is down, leaving CWMP enabled lets DIGI's ACS remotely revert your bridge configuration. Leaving `ipoe_gpon_2_0_s` intact keeps DIGI landline VoIP working.
2. **Disable `pppoe_gpon_20_1` (`enable = "0"`):** DIGI allows only **one active PPPoE session** per fibre line. Keeping `pppoe_gpon_20_1` disabled (rather than deleting it) makes reverting instant.
3. **Create a port-bound GPON Bridge WAN (`DEV2_ADT_WAN` `add`):**
   ```json
   {
     "accessMode": "PON",
     "connType": "Bridge",
     "customConnName": "gpon-bridge",
     "serviceType": "Others",
     "enable": "1",
     "vlanEnabled": "1",
     "vlanMode": "2",
     "vlanID": "20",
     "vlanPr": "0",
     "vlanMcast": "0",
     "NATEnabled": "0",
     "fullconeNATEnabled": "0",
     "IGMPProxyEnabled": "0",
     "maxMTUSize": "1500",
     "boundTSEthList": "ETH__4",
     "disableDHCP": "1"
   }
   ```
   - `boundTSEthList` is **0-indexed** from `INCLUDE_WPB_ETH_PORT_MAP = "LAN1_LAN2_LAN3_LAN4_WAN/LAN5"`, so **`ETH__4`** binds **only** the blue 10G `WAN/LAN5` port (`eth0.8`, Realtek RTL8261N PHY).
   - `disableDHCP = "1"` ensures no router DHCP leaks onto the WAN.
   - `LAN1`–`LAN4` remain on the DIGI router's `br0` (`192.168.200.1/24`), cleanly isolated from the bridged 10G port.
4. **Close the operator backdoor & remote access:** Rotate the hidden `admin` password via `/cgi/auth`, and disable remote HTTP/HTTPS (`DEV2_HTTP_CFG`), local/remote Telnet (`DEV2_TELNET_CFG`), and SSH (`DEV2_SSH_CFG`). Optionally disable the DIGI Wi-Fi radios once you have a wired management link on `LAN1`–`LAN4`.

### 3. How this tool talks to the router without a browser extension

Rather than injecting JavaScript into the browser UI, `xgb430v-bridge-tui` speaks TP-Link's encrypted web API directly in pure Python:

1. **GDPR handshake (`crypto.py`, `client.py`):** `POST /cgi/getGDPRParm` fetches the router's 512-bit RSA public key (`nn`, `ee`) and `seq` counter. Each `/cgi_gdpr?9` request encrypts the JSON TR-181 envelope with **AES-128-CBC (PKCS#7)** using a 16-byte ASCII session key/IV, and signs `key=...&iv=...&h=md5(user+pwd)&s=seq+len(b64_data)` (login) or `h=...&s=...` (subsequent calls) using **512-bit raw RSA (`nopadding`, 64-byte right-zero-padded chunks)**. After `/cgi/login`, `GET /` extracts the session `TokenID`.
2. **Automatic `user` → `admin` elevation (`backup.py`):** On DIGI's firmware, `INCLUDE_AES_ENCRYPT_CONFIGFILE = 0` and `INCLUDE_DIGITAL_SIGNATURE = 0`. Logged in as `user`, the tool fetches `/cgi/<model>..._backupcfg.bin`, decrypts it with **DES-ECB** (`748da50bf93e2dcf XOR "40981e01"`), verifies the 16-byte MD5 header, runs TP-Link's variable-length **LZSS** decompressor, reads the `<Users><User>` `admin` password (plus `PPPoE`, `SIP`, and `GPON SN`), logs out of `user`, and logs back in as `admin`.

### 4. Why not UART / custom firmware?

Auditing TP-Link's GPL archive (`XGB430-PRO_US2_1.6_GPL`) and the official EU1 `.bin` image confirmed three independent hardware/boot locks:
- **Runtime UART gating:** `INCLUDE_CONSOLE_CONTROL = 1` gates UART TX/RX via `init_console.sh` → `/proc/tplink/console_control`.
- **ATF-locked U-Boot login:** `cmd_login.c` gates U-Boot CLI with PBKDF2-SHA512 (30,000 iterations) verified via ARM TrustZone SMC `0x82000004`.
- **ARM Secure Boot + RSA-2048 encrypted firmware:** `TCSUPPORT_ARM_SECURE_BOOT=y` verifies BL2/BL33 FIP headers in ATF, and firmware upgrades enforce a 256-byte RSA-2048 signature (`st_cls.rsa256`) over an encrypted payload (entropy 8.0). There is also no mainline OpenWrt support for this board.

Using the router's native TR-181 GPON Bridge path avoids brick risk completely, runs through EcoNet's hardware-accelerated PON-to-10G path, and is 100% reversible with a pinhole reset.

---

## Configuring Your Own Router (OpenWrt / Asus / MikroTik / UniFi / pfSense)

- **WAN port:** Plug your router's WAN into DIGI's **blue 10G port (`WAN/LAN5`)**.
- **PPPoE — UNTAGGED:** Because the XGB430v Pro bridge entry already handles `VLAN 20` on `pon.20`, configure your downstream router for **plain untagged PPPoE** (do **not** add a VLAN 20 tag on your router), MTU **`1492`**, and **DHCPv6-PD** (DIGI delegates a native **`/56`** IPv6 prefix).
- **Intel `I226-V` 2.5G NICs (OpenWrt):** Ensure Energy Efficient Ethernet (EEE) is disabled (`ethtool --set-eee eth1 eee off`) to prevent periodic 2.5G link resets reported on `bandaancha.eu`.
- **Keeping access to `http://192.168.200.1/`:** Because `WAN/LAN5` is cleanly isolated from the DIGI router's LAN bridge, plug a short patch cable from DIGI `LAN1`–`LAN4` into a spare port on your router configured as a static isolated interface (`192.168.200.2/24`, masquerade/NAT on, inbound rejected, no gateway).
- **CG-NAT note:** Bridge mode eliminates router double NAT. If DIGI assigns your PPPoE session a `100.64.0.0/10` CG-NAT IPv4 address and you need inbound IPv4 port forwards, enable DIGI's *Conexión Plus* option.

---

## Credits & Acknowledgements

Huge credit to the community researchers whose work made this tool possible:

- **[`tasarren/digi-router-unlocker`](https://github.com/tasarren/digi-router-unlocker)** — Created the browser extension / Tampermonkey userscript for the DIGI TP-Link XGB430v Pro that uncovered the client-side `INCLUDE_USER_RESTRICTION` lock, the DES-ECB backup key derivation (`40981e01`), the TP-Link LZSS backup decompressor, and the `DEV2_*` management OIDs. This TUI directly builds on those findings so users can run the entire setup cleanly from a terminal without needing a browser extension.
- **[`vvalencian/XGB430vProDigiDecrypt`](https://github.com/vvalencian/XGB430vProDigiDecrypt)** — Python credential extractor for DIGI XGB430v Pro backups.
- **[BandaAncha.eu](https://bandaancha.eu/)** community — Particularly *AsTuRkInG*, *Barquillo*, and the DIGI 10Gb fibre threads documenting GPON bridge mode, VLAN 20 behaviour, Intel `I226` EEE caveats, and XGS-PON OLT authentication.

## Licence

MIT — see [LICENSE](LICENSE).
