# Technical How-To: Enabling GPON Bridge Mode on the DIGI TP-Link XGB430v Pro

This guide explains **exactly what is required** to turn a DIGI Spain TP-Link XGB430v / XGB430v Pro into a clean GPON Bridge on the blue 10G port (`WAN/LAN5`), keep DIGI landline VoIP working, close DIGI's remote management backdoor, and connect your own downstream router.

## Ways to apply these steps

1. **Option 1 — Browser extension (recommended if you want the smallest, most transparent, auditable code):** Install **[`tasarren/digi-router-unlocker`](https://github.com/tasarren/digi-router-unlocker)** (Tampermonkey / browser extension). It decrypts the router backup to log in as `admin` and unlocks TP-Link's hidden web UI menus in your browser so you can click every setting below yourself — or run `$.dm` calls directly in your browser's DevTools Console.
2. **Option 2 — Automated standalone TUI/CLI (no browser extension):** Run **[`xgb430v-bridge`](../README.md#quick-start)** and choose **Set up Bridge Mode (Guided)**, which automates the exact same steps over the router's `/cgi_gdpr?9` API.

---

## 1. Architecture of a stock DIGI XGB430v Pro

A stock DIGI Spain XGB430v Pro (firmware `0.2.0 3.2.1 v60c3.0 Build 250808`) runs two independent PON WAN connections in `DEV2_ADT_WAN`:

| Name | `accessMode` | `connType` | `serviceType` | VLAN / 802.1p | Linux iface | Purpose |
| --- | --- | --- | --- | --- | --- | --- |
| `ipoe_gpon_2_0_s` | `PON` | `StaticIP` | `VOIP,TR069` | `2` / `5` | `pon.2` | DIGI landline VoIP **and** DIGI TR-069/CWMP remote management |
| `pppoe_gpon_20_1` | `PON` | `PPPoE` | `Internet` | `20` / `0` | `ppp0` | Internet PPPoE (NAT) |

The firmware exposes five physical Ethernet ports (defined by the router's **read-only** firmware constant `INCLUDE_WPB_ETH_PORT_MAP = "LAN1_LAN2_LAN3_LAN4_WAN/LAN5"` in `/js/oid_str.js` — you do **not** need to set this; it simply tells the UI and API that the port IDs are **0-indexed** `ETH__0`–`ETH__4`):

| API Port ID (`boundTSEthList`) | UI Checkbox Label | Speed | Linux Interface |
| --- | --- | --- | --- |
| `ETH__0` | `LAN1` | 1 GbE | `eth0.3` |
| `ETH__1` | `LAN2` | 1 GbE | `eth0.4` |
| `ETH__2` | `LAN3` | 1 GbE | `eth0.2` |
| `ETH__3` | `LAN4` | 1 GbE | `eth0.1` |
| `ETH__4` | **Blue `WAN/LAN5`** | **10 GbE** (RTL8261N + `eth_usxgmii`) | `eth0.8` |

### Why TR-069 / CWMP must be disabled first

Because `TR069` rides over `pon.2` (**VLAN 2**), DIGI's ACS stays reachable even after you disable `pppoe_gpon_20_1` (VLAN 20). If you do not set `DEV2_MANAGEMENT_SERVER.enableCWMP = "0"`, DIGI's auto-provisioning server can silently overwrite your bridge configuration.

Conversely, because `VOIP` is also isolated on VLAN 2, bridging VLAN 20 leaves DIGI landline VoIP untouched.

---

## 2. Step-by-step: what is required on the XGB430v Pro

### Prerequisites
- Your DIGI PPPoE username and password (extracted automatically by `xgb430v-bridge` from `_backupcfg.bin`, or available via DIGI support chat).
- Full `admin` access to the router (automatically elevated from the sticker `user` password by `xgb430v-bridge`, or unlocked in a browser via `tasarren/digi-router-unlocker`).
- A private backup of `_backupcfg.bin` saved locally before changing anything.

### Step 1 — Disable TR-069 / CWMP
- **Unlocked Web UI (`digi-router-unlocker`):** **Advanced → System Tools → CWMP Settings** → untick **CWMP** → **Save** (or via browser DevTools Console: `$.dm.set({oid:'DEV2_MANAGEMENT_SERVER', data:{enableCWMP:'0'}, callback:{success:()=>console.log('ok')}})`).
- **API / TR-181:** Set `DEV2_MANAGEMENT_SERVER.enableCWMP` to `"0"` and read it back to confirm `"0"`.

### Step 2 — Disable `pppoe_gpon_20_1`
- **Unlocked Web UI:** **Advanced → Network → GPON WAN** → click the light-bulb **Enable** icon on `pppoe_gpon_20_1` to turn it **off** (or set `enable = "0"` on `DEV2_ADT_WAN` `stack = "4,0,0,0,0,0"`).
- DIGI allows **only one active PPPoE session** per fibre line; if `pppoe_gpon_20_1` stays enabled, your downstream router will time out waiting for PADO packets.
- Do **not** delete `pppoe_gpon_20_1` unless required — keeping it disabled lets you revert in seconds.

### Step 3 — Create a port-bound GPON Bridge WAN
- **Unlocked Web UI:** **Advanced → Network → GPON WAN** → click **Add** (loads `/main/div.htm` + `/main/intfBindTS.htm` — **do not** use **Edit** on an existing row, which locks `Internet Connection Type`, and **do not** use **EWAN**):
  - **Enable This Entry:** checked
  - **Service Type:** tick **Others** *(untick Internet — ticking **Others** reveals the **Interface Binding** section!)*
  - **VLAN:** Enable, **VLAN ID:** `20`, **Priority:** `0`, **Multicast VLAN:** `0`
  - **Internet Connection Type:** `Bridge`
  - **Interface Binding:** tick **Disable DHCP service for the bound LAN(s)** and tick **`WAN/LAN5`** (the blue 10G port)
  - Click **OK**
- **API / `$.dm.add` payload** (`DEV2_ADT_WAN`, `operation: "ao"`):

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
  "X_TP_DefaultGw4Conn": "",
  "X_TP_DefaultGw6Conn": "",
  "boundLANIntfList": "",
  "boundTSList": "",
  "boundTSEthList": "ETH__4",
  "disableDHCP": "1"
}
```

Key details that matter:
- **`serviceType: "Others"`** (not `"Internet"`): enables per-port binding (`boundTSEthList`) so only `WAN/LAN5` (`ETH__4`) is detached from `br0` into the L2 bridge. `LAN1`–`LAN4` and DIGI Wi-Fi stay on the router's management subnet (`192.168.200.1/24`).
- **`vlanEnabled: "1"`, `vlanMode: "2"`, `vlanID: "20"`, `vlanPr: "0"`:** tells the XGB430v Pro (`pon.20`) to strip/tag VLAN 20 on the fibre side. Your downstream router therefore dials PPPoE **untagged**.
- **`disableDHCP: "1"`:** prevents the DIGI router's DHCP server from leaking onto the bridged port.
- **Confirmed `cmm` behaviour:** the router accepts this VLAN 20 bridge (`br_gpon_20_2`) alongside the disabled `pppoe_gpon_20_1` with no VLAN conflict error.

### Step 4 — Lock down remote management & rotate `admin`
1. **Remote Web & CLI** (*Advanced → System Tools → Administration*): disable remote HTTP/HTTPS (`DEV2_HTTP_CFG`: `httpRemoteEnabled = "0"`, `httpsRemoteEnabled = "0"`, `httpRefererCheckEnabled = "1"`), local/remote Telnet (`DEV2_TELNET_CFG`), and local/remote SSH (`DEV2_SSH_CFG`).
2. **Rotate `admin` password** (*Advanced → System Tools → Administration → Account Management*, or `/cgi/auth`): replace the hidden DIGI `admin` password — save the new password in a password manager **first**.
3. **Move management IP** (*Advanced → Network → LAN Settings*): change `192.168.1.1` → `192.168.200.1` (`255.255.255.0`) if your own router uses `192.168.1.0/24`.
4. **Optional — disable DIGI Wi-Fi** (*Advanced → Wireless → Wireless Settings*, or `DEV2_ADT_WIFI_COMMON.primaryEnable = "0"`): turn off 2.4 GHz and 5 GHz radios once you have a wired management link on `LAN1`–`LAN4`.

---

## 3. Configuring your downstream router

### WAN connection (OpenWrt / Asus / MikroTik / UniFi / pfSense)
- **Cable:** DIGI **blue 10G port (`WAN/LAN5`)** → your router's WAN port.
- **Protocol:** **PPPoE**, **untagged** (do **not** set VLAN 20 on your router — the XGB430v Pro bridge already handles VLAN 20).
- **MTU:** `1492` (with MSS clamping / `mtu_fix = 1`).
- **IPv6:** `DHCPv6-PD` (`ipv6 = 'auto'` on OpenWrt) — DIGI delegates a native **`/56`** IPv6 prefix over the same PPPoE session.

Example OpenWrt `/etc/config/network`:

```text
config interface 'wan'
	option device 'eth1'
	option proto 'pppoe'
	option username '<your-digi-pppoe-user>'
	option password '<your-digi-pppoe-pass>'
	option ipv6 'auto'
```

*(OpenWrt automatically spawns `wan_6` for the `/56` IPv6 prefix; add `wan_6` to your firewall `wan` zone alongside `wan`.)*

### Intel `I226-V` 2.5G NIC caveat (OpenWrt / Linux)
Community reports on BandaAncha ([*Reseteo de interfaz WAN con Tp-Link XGB430v modo bridge y intel I226 en OpenWrt*](https://bandaancha.eu/foros/reseteo-interfaz-wan-tp-link-xgb430v-1761619)) document periodic ~30 s WAN link drops between bridged XGB430v units and Intel `I226-V` 2.5 GbE NICs when Energy Efficient Ethernet (EEE) is enabled. Verify EEE is disabled:

```sh
ethtool --show-eee eth1
ethtool --set-eee eth1 eee off
```

### Keeping wired access to `http://192.168.200.1/` from your LAN
Because `WAN/LAN5` is detached from the DIGI router's `br0`, `192.168.200.1` will not answer ARP on your WAN port. To reach the DIGI web UI directly from your own LAN/Wi-Fi:
1. Run a short patch cable from DIGI **`LAN1`–`LAN4`** to a spare port on your router (for example `eth2` on OpenWrt, removed from `br-lan`).
2. Assign that port a static IP (`192.168.200.2/24`, **no gateway, no DNS**) in its own firewall zone (`input = REJECT`, `forward = REJECT`, `masq = 1`) with `lan -> ont_mgmt` forwarding enabled.
3. Open `http://192.168.200.1/` (plain HTTP port `80` — port `443` times out on the DIGI router).

### CG-NAT vs public IPv4
Bridge mode removes router double NAT. If DIGI assigns your PPPoE session a `100.64.0.0/10` CG-NAT IPv4 address and you want direct inbound IPv4 port forwards (BitTorrent, reverse proxy, VPN), activate DIGI's **Conexión Plus** option (€1/month) — `pppoe-wan` immediately receives a dedicated public IPv4 on reconnect.

---

## 4. How `xgb430v-bridge-tui` talks to the router (wire protocol)

For developers extending this tool or supporting sibling TP-Link Aginet models:

1. **Pre-auth RSA parameters:** `POST /cgi/getGDPRParm` returns `nn` (128-hex-char 512-bit RSA modulus), `ee` (`010001`), and initial `seq`.
2. **Encrypted transport (`/cgi_gdpr?9`):**
   - Plaintext JSON envelope: `{"data":{...,"stack":"0,0,0,0,0,0","pstack":"0,0,0,0,0,0"},"operation":"<go|gl|so|ao|do|cgi>","oid":"<OID>"}\r\n`.
   - Encrypted with **AES-128-CBC (PKCS#7)** using a random 16-char ASCII key and 16-char ASCII IV (raw UTF-8 bytes, standard Base64 output).
   - Signature plaintext: `key=<key>&iv=<iv>&h=<md5(user+pwd)>&s=<seq+len(b64_data)>` for `/cgi/login`, or `h=<md5(user+pwd)>&s=<seq+len(b64_data)>` for all subsequent requests.
   - Encrypted with **512-bit raw RSA (`nopadding`)**: 64-byte chunks right-padded with `0x00`, `pow(m, e, n)` formatted as 128 lowercase hex chars per chunk.
   - Wire body: `sign=<hex>\r\ndata=<base64>\r\n` with `Content-Type: text/plain`, `Referer: http://<host>/`, and (post-login) `TokenID: <token>` parsed from `var token="..."` in `GET /`.
3. **Backup decryption (`_backupcfg.bin`):**
   - Path: `/cgi/<ModelNoSpaces>V<Major><BuildDate><BuildTime>n_<platform>_<configkey>_backupcfg.bin` (read from `DEV2_DEV_INFO` + `/js/oid_str.js`).
   - **DES-ECB** with key `[0x74,0x8d,0xa5,0x0b,0xf9,0x3e,0x2d,0xcf] XOR b"40981e01"` → verify 16-byte MD5 header (stripping `0..7` trailing zero bytes) → decompress TP-Link variable-length **LZSS** (auto-detecting big/little-endian 4-byte size header) → parse `<Users>`, `<PPP>`, `<SIP>`, and `<X_TP_GponAuth>`.
4. **Flash padding quirk:** Some TR-181 objects (such as `DEV2_SYS_CFG`) contain raw `0xFF` uninitialized flash bytes inside unused string fields; decode decrypted responses with UTF-8 `errors="replace"` and `json.loads(..., strict=False)`.

---

## 5. Recovery

- **Software revert:** Run `xgb430v-bridge revert` (or delete `br_gpon_20_2` and re-enable `pppoe_gpon_20_1`).
- **Full factory reset:** Hold the recessed **Reset** pinhole for ~10 seconds. The router resets to `192.168.1.1`, re-enables factory Wi-Fi/credentials from the physical label, and auto-reprovisions via DIGI TR-069 in 2–3 minutes.
