# Recon Dossier: TP-Link XGB430v Pro v1.0 (DIGI Spain)

*Compiled 15–16 December 2026 from live read-only inspection, GPL source (`XGB430-PRO_US2_1.6_GPL.tar.gz`), official EU1 `.bin` header analysis, and verified live cutover.*

## Hardware & Firmware Fingerprint

| Property | Verified Value |
| --- | --- |
| Model / HW | TP-Link XGB430v Pro v1.0 (`XGB430v Pro (ESDIGI)`, ProductID `1083710977` / `0x40981e01`) |
| SoC | Airoha EN7581 (`compatible = "econet,en7581", "airoha,en7581"`, ARM64, Linux 5.4.55) |
| Live DIGI firmware | `0.2.0 3.2.1 v60c3.0 Build 250808 Rel.72518n` |
| Public retail firmware analysed | `XGB430v Pro (EU1) 1.0-0.3.0 3.1.10 v60c3.0 Build 250817 Rel.55427n` (46.46 MB) |
| GPL archive analysed | `XGB430-PRO_US2_1.6_GPL.tar.gz` (OpenWrt 21.02-derived Airoha AN7551/EN7581 SDK; proprietary TP-Link apps/web/OMCI/CLI omitted) |
| Ethernet PHYs | 4× 1 GbE (`LAN1`–`LAN4`: `eth0.3`, `eth0.4`, `eth0.2`, `eth0.1`) + 1× 10G WAN/LAN reuse (`LAN5`/`EWAN`: `eth0.8`, Realtek RTL8261N/RTL8264B PHY `INCLUDE_REALTEK_10G_PHY_FOR_ECNT=1` + SoC `eth_usxgmii`) |
| Optical / PON | Integrated XGS-PON (ITU-T G.9807.1, SC/APC, `INCLUDE_GPON_BOB7572=1`, `econet_bob.ko dualbob=7572`, `en7572.ko`, `xpon_10g.ko`, `INCLUDE_PON_10G_ETH=1`) |

---

## Verified Wins (What Actually Works)

### 1. Native GPON Bridge Mode via `/main/div.htm` + `DEV2_ADT_WAN`
- **Root cause of earlier false negative:** `/main/wan.htm` loads **`/main/div.htm`** (not `ethWanEdit.htm`, which hardcodes `accessMode='EWAN'`). Clicking **Edit** on `pppoe_gpon_20_1` locks `connType`; clicking **Add** (`editingIndex == 0`) exposes `<option value='Bridge'>Bridge</option>`.
- **Exact working `DEV2_ADT_WAN` `ao` (add) payload:**
  `accessMode="PON"`, `connType="Bridge"`, `serviceType="Others"`, `enable="1"`, `vlanEnabled="1"`, `vlanMode="2"`, `vlanID="20"`, `vlanPr="0"`, `vlanMcast="0"`, `NATEnabled="0"`, `fullconeNATEnabled="0"`, `IGMPProxyEnabled="0"`, `maxMTUSize="1500"`, `boundTSEthList="ETH__4"`, `disableDHCP="1"`.
- **0-indexed port binding (`intfBindTS.htm:516-526`):** `INCLUDE_WPB_ETH_PORT_MAP="LAN1_LAN2_LAN3_LAN4_WAN/LAN5"` maps `ETH__0=LAN1` .. **`ETH__4=WAN/LAN5`** (NOT 1-indexed `ETH__5`!).
- **L2 isolation verified:** Binding `ETH__4` truly detaches `eth0.8` (`LAN5`) from `br0` (`192.168.200.1` returns `ARP INCOMPLETE` on `eth1`), while `LAN1`–`LAN4` remain on `br0` (`192.168.200.1` HTTP 200 in 28 ms via `eth2` wired management).
- **No VLAN conflict when `pppoe_gpon_20_1` is disabled:** `cmm` accepted `br_gpon_20_2` (VLAN 20) alongside disabled `pppoe_gpon_20_1` (VLAN 20).
- **Live performance verified:** OpenWrt Intel N100 (`eth1`, untagged PPPoE, MTU 1492, EEE disabled) + DIGI *Conexión Plus* (dedicated public IPv4) + native `/56` IPv6 PD (`wan_6`): **2,338.49 Mbps down / 2,329.79 Mbps up, 1.01 ms idle latency (down from 1.50 ms in double NAT), 0.0% packet loss**.

### 2. VLAN 2 Separation (`VOIP,TR069`)
- `ipoe_gpon_2_0_s` (`pon.2`, VLAN 2, priority 5, StaticIP) carries `VOIP,TR069` independently of `pppoe_gpon_20_1` (VLAN 20, `Internet`).
- **Implication:** Bridging VLAN 20 does not break DIGI VoIP, **and** disabling `DEV2_MANAGEMENT_SERVER.enableCWMP = "0"` is mandatory because DIGI's ACS stays reachable over `pon.2`.

### 3. Pure-Python GDPR API & Automatic `user` → `admin` Elevation
- **Login & `/cgi_gdpr?9`:** `POST /cgi/getGDPRParm` → 512-bit RSA `nopadding` (`pow(m, e, n)`, 64-byte right-zero-padded chunks, bit-for-bit verified against `/js/encrypt.js`) + AES-128-CBC (PKCS#7, 16 ASCII bytes key/IV) → `GET /` `var token="..."` (`TokenID` header + `Referer` header).
- **Backup decryption (`_backupcfg.bin`):** Live router has `INCLUDE_AES_ENCRYPT_CONFIGFILE = 0` and `INCLUDE_DIGITAL_SIGNATURE = 0` (note: US2 GPL had AES enabled, DIGI live firmware uses DES-ECB!). Key = `[0x74,0x8d,0xa5,0x0b,0xf9,0x3e,0x2d,0xcf] XOR b"40981e01"`, 16-byte MD5 header + 0..7 zero padding + TP-Link variable-length LZSS.
- **Quirks found in live testing:**
  - `DEV2_SYS_CFG` returns raw `0xFF` flash bytes inside an unused string field → decode with `utf-8` `errors="replace"` and `json.loads(..., strict=False)`.
  - `DEV2_GPON_AUTH` lives at instance `stack = "1,0,0,0,0,0"` with field `gponSn` (not `SN` at `0,0,0,0,0,0`).
  - Named-field reads on several `DEV2_*` OIDs return `errorcode 9003` → always send `data: {}` (plus `stack` where needed).
  - HTTP port `443` drops packets on the DIGI router; web UI is plain HTTP port `80` only.

---

## Confirmed Dead Ends (Do Not Repeat)

| Surface | Why It Failed / Evidence |
| --- | --- |
| **Hardware UART / U-Boot flashing** | Three independent locks confirmed in `XGB430-PRO_US2_1.6_GPL`: (1) `INCLUDE_CONSOLE_CONTROL=1` gates UART TX/RX via `init_console.sh` → `/proc/tplink/console_control`; (2) `u-boot-2014.04-rc1/common/cmd_login.c` locks U-Boot shell with PBKDF2-SHA512 (30,000 iters) verified via ATF SMC `0x82000004` against flash `0x7be70`; (3) `TCSUPPORT_ARM_SECURE_BOOT=y` (`ecnt_verify.c` / `secure_upgrade.c`) verifies BL2/BL33 FIP headers via ATF SMCs (`0x82000003`, `0x82000205`, `decrypt_and_verify_img`). |
| **Unpacking / cross-flashing retail EU1 `.bin`** | `mkimage4_rsa2048` `LINUX_FILE_TAG` (`tagVersion 0x04000004`, `productId 0x24b82c01`), 256-byte RSA-2048 signature at `0x208` (`st_cls.rsa256`; legacy `sig`/`resSig` zeroed), payload from `0x330` has Shannon entropy 8.0 (encrypted). `INCLUDE_FWUPGRADE_CHECK_RSA`, `PRODUCT_ID`, `ADDHWVER`, `SPECIAL_VER` all enabled. No verified cross-flash reports; high brick risk. |
| **Mainline OpenWrt on XGB430v Pro** | OpenWrt has an `airoha/an7581` subtarget, but no XGB430v Pro board support, and the XGS-PON BOSA/OMCI drivers (`econet_bob.ko`, `en7572.ko`, `xpon_10g.ko`, `ponvlan.ko`) are proprietary Linux 5.4.55 blobs. |
| **PPPoE Passthrough / Relay** | Not compiled: `# INCLUDE_PPPOE_PASSTHROUGH is not set` in `config.bba`, `rp-pppoe-4.0` (`pppoe-relay`) excluded from `Makefile.apps.public`, zero `PPPOE_RELAY` OIDs in `oid_str.js`. |
| **Pure SFU-ONT mode (`sfuVlanCfg.htm`)** | `INCLUDE_GPON_SFU=0`, `# TCSUPPORT_PON_SFU_HGU_HYBRID is not set`, kernel bootargs omit `hybrid`. Forcing `INCLUDE_GPON_SFU=1` client-side only displays greyed/OLT-controlled fields. |
| **Linux shell via Telnet or SSH** | `busybox` `telnetd.c` hardcodes `G.loginpath = "cli"`; `INCLUDE_CLI_CMD_SH=0` on live router (`sh`/`shell` stripped; only `clear, exit, help, history, logout, wlctl, config, igmp, wan, voip, lan, group, dev`). Live router sets `INCLUDE_SSH_ACCESS=1` (unlike US2 GPL where `dropbear` hardcodes `pw_shell="/bin/true"`), but `INCLUDE_CLI_CMD_SH=0` still restricts SSH to `TP-Link(conf)#`. |
| **DMZ / Full-Cone NAT workaround** | `INCLUDE_DMZ=1` and `INCLUDE_NETFILTER_FULLCONE=1` exist, but `bandaancha.eu` reports port 443/80 hijacked by the router's web UI, missing NAT loopback, DoS protection disabling HWNAT, and CG-NAT breaking inbound unless *Conexión Plus* is active. |
| **Uploading modified `conf.bin`** | `vvalencian/XGB430vProDigiDecrypt` and `tasarren/digi-router-unlocker` are decrypt-only; no publicly validated re-encryption/upload path exists for XGB430v Pro, and native `DEV2_ADT_WAN` via `/cgi_gdpr?9` makes `conf.bin` editing unnecessary. |
