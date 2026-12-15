# Recon: Other TP-Link Aginet Models, DIGI Spain Routers & Own-ONT Options

*Compiled 15–16 December 2026 from community reports (`bandaancha.eu`, GitHub, OpenWrt, SEC Consult / TP-Link advisories) for future agents extending this repo.*

---

## 1. Sibling TP-Link Aginet / CMM Models

Shared traits across TP-Link Aginet ISP routers (`cmm`, `libcmm.so`, `/cgi_gdpr?9`, `DEV2_*` TR-181 model, `TP-Link(conf)#` CLI):
- Backup encryption keys in `libcmm.so` are derived by XORing a base key with a model ProductID key (DES-ECB on older/some DIGI builds; AES-128-CBC when `INCLUDE_AES_ENCRYPT_CONFIGFILE=1`).
- Always check `/js/oid_str.js` first: `INCLUDE_WPB_ETH_PORT_MAP`, `INCLUDE_AES_ENCRYPT_CONFIGFILE`, `INCLUDE_LOGIN_GDPR_ENCRYPT`, `INCLUDE_USER_RESTRICTION`.

| Model | SoC / Class | Notes, Wins & Dead Ends |
| --- | --- | --- |
| **XGB430v** (non-Pro) | Airoha EN7581 (Wi-Fi 7 XGS-PON, **2.5G** WAN/LAN port instead of 10G) | Same DIGI Spain firmware family as XGB430v Pro (`wan.htm` → `div.htm` GPON Bridge works identically; `xgb430v-bridge-tui` reads `INCLUDE_WPB_ETH_PORT_MAP` dynamically). Watch Intel `I226-V` EEE link resets under OpenWrt (`ethtool --set-eee eth1 eee off`). |
| **EB810v** | Airoha EN7581 (BE19000 / 10G) | Same Aginet/EN7581 family; **no mainline OpenWrt support**; no public `v60c3`/`mkimage4` firmware decryptor or `conf.bin` keyset. |
| **EX820v v1** | MediaTek Filogic `MT7986A` (AX6000) | **Win:** Mainline OpenWrt snapshot support (`mediatek/filogic`) via UART/U-Boot/TFTP. Also supports GenieACS TR-069 superadmin unlock on ISP builds. |
| **EX230v / EX530v / VX230v** | Aginet ISP DSL/Ethernet series | **Win:** Local **GenieACS** TR-069 server method documented on GitHub to set custom `/superadmin` password and disable CWMP. `sta-c0000/tpconf_bin_xml` supports `EX230v` and `EX530v v1.0` (little-endian), while newer `VX230v` builds frequently fail (`CMM CFG FILE FORMAT ERR`) due to changed headers/AES. |
| **XX230v v1 / XX530v v1** | Airoha `EN7523` (GPON) | Early/WIP OpenWrt development (`airoha/en7523`) requiring UART/U-Boot chainloading. |
| **EX220** | Aginet ISP | Stock `dropbear` only launches restricted CLI until replaced; internal config partition uses AES-128-CBC in `libcmm.so` (`dm_dumpCfg()`). |
| **XC220-G3v / HX510 / HX220** | EcoNet `EN7528` / Aginet Mesh | No mainline OpenWrt support; same Aginet `/cgi_gdpr` + `libcmm.so` architecture. |
| **TD-W9970 / VC220-G3u** (legacy) | Older TP-Link DSL CMM | Supported by `sta-c0000/tpconf_bin_xml.py` (legacy DES-ECB static key `478DA50BF9E3D2CF`). Historical config-restore shell tricks do **not** apply to current 2025/2026 Aginet `v60c3` builds. |

### Extension checklist for adding another Aginet model to `xgb430v-bridge-tui`
1. Fetch `/js/oid_str.js`, `/js/tpEncrypt.js`, `/js/encrypt.js`, and `/cgi/getGDPRParm` read-only.
2. Check `INCLUDE_AES_ENCRYPT_CONFIGFILE`: if `0`, verify ProductID hex for DES-ECB key derivation; if `1`, backup auto-escalation requires AES-128-CBC key/IV support (user can still log in directly as `admin`).
3. Check `INCLUDE_WPB_ETH_PORT_MAP`: already parsed dynamically by `parse_eth_port_map()`.
4. Verify `/main/div.htm` and `/main/vlanCfg.htm` field names (`vlanMode`, `vlanMcast`, `boundTSEthList` vs `boundLANIntfList`).

---

## 2. Other DIGI Spain 10G XGS-PON ISP Routers (`bandaancha.eu`)

- **ZTE F8648P:** Earlier DIGI 10G XGS-PON box (GPON SN prefix `ZTEG`). Can be used as a pseudo-ONT (forces VLAN 20 untagging on its 10G port) or replaced by cloning its `ZTEG...` SN.
- **Zyxel AX7501-B0 / B1:** Earlier DIGI 10G box (GPON SN prefix `ZYWN`). B1 firmware locked down admin access for bridge mode, pushing users toward external ONT replacement.
- **DIGI Portal Cosmetic Quirk:** DIGI Spain's online client portal frequently displays a legacy/generic model name such as `FTTH - Huawei HG8147X6` even when the provisioned serial number (`54504C47...` = ASCII `TPLG...`) is a TP-Link XGB430v Pro. Always check the 4-byte vendor prefix in hex (`54504C47` = `TPLG` TP-Link, `48575443` = `HWTC` Huawei, `5A544547` = `ZTEG` ZTE).

---

## 3. Replacing the ISP Router Completely (External XGS-PON ONT / SFP+ Stick)

If a user wants to eliminate the XGB430v Pro entirely (or exceed 2.5 Gbps with 10G gear):

### DIGI Spain XGS-PON OLT authentication (verified on `bandaancha.eu`)
- **PON Serial Number (`O5` registration):** Primary auth — clone the XGB430v Pro's `TPLG...` GPON SN (`54504C47` + 8 hex chars).
- **PLOAM Password:** **Empty** on DIGI Spain's own XGS-PON network (unlike Movistar/O2 IdONT).
- **Transport:** Single shared **PPPoE** session on **VLAN 20** (priority 0) carrying both IPv4 and `/56` IPv6 PD. VLAN 20 must be tagged/untagged on **either** the ONT **or** the downstream router — never both.
- **CG-NAT:** Standard lines receive `100.64.0.0/10`; activating DIGI **Conexión Plus** (€1/month) immediately provides a dedicated public IPv4 on PPPoE reconnect.

### Hardware options
| Option | Form Factor | Pros / Cons |
| --- | --- | --- |
| **Huawei `HN8010Ts` / `HN8010Ts-20`** | Standalone 10G **RJ45** XGS-PON ONT | Widely favoured on `bandaancha.eu`: avoids SFP+ thermal throttling and plugs straight into any existing RJ45 router (2.5G or 10G) without needing an SFP+ cage. |
| **Nokia `XS-010X-Q` / TP-Link `XGZ030`** | Standalone 10G RJ45 ONT | Also reported working on DIGI 10G lines. |
| **Azores `WAS-110`** (with **`8311`** community firmware) | XGS-PON **SFP+** stick (MaxLinear PRX126) | Clean single-box setup inside an SFP+ router; also compatible models: Potron `X-ONU-SFPP`, Wintop `WT-ONU-STICK`, E.C.I. `EN-XGSPP-OMAC V2` (SC/APC, TX 1270 nm / RX 1577 nm). Runs hot — ensure airflow. |
| **FS.com `XGSPON with MAC` / H-COM** | XGS-PON SFP+ stick | Reported working on `bandaancha.eu` (~€150–€250). |

### Downstream router 10 Gbps PPPoE compatibility (`bandaancha.eu`)
- **Worked at full 10 Gbps PPPoE:** TP-Link Omada `ER8411` (hardware PPPoE offload), MikroTik `CCR2116`, UniFi `UXG-Fiber` (≥8 Gbps).
- **Struggled at 10 Gbps PPPoE:** UniFi `UDM/Pro/SE`, `UXG-Pro`, QNAP `QHora-322`, MikroTik `CCR2004` (unstable upload), pfSense/OPNsense (FreeBSD PPPoE bottleneck).
- **For 2.5 Gbps targets:** Linux / OpenWrt x86-64 on Intel `N100` easily saturates 2.5 Gbps PPPoE (verified at 2.34 Gbps symmetric, 1.01 ms idle latency).
