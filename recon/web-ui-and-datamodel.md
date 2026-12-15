# Web UI, JavaScript Transport & TR-181 Data-Model Reference — XGB430v Pro

*Extracted from live router JS/HTML (`oid_str.js`, `menu.htm`, `lib.js`, `proxy.js`, `gdprProxy.js`, `tpEncrypt.js`, `encrypt.js`, `digi.html`, `root.html`, `main_wan.htm`, `div.htm`, `vlanCfg.htm`, `intfBindTS.htm`, `main_manageCtrl.htm`, `main_gponcfg.htm`). Use this reference when adding features or porting `xgb430v-bridge-tui` to sibling models.*

---

## 1. HTTP Transport & Authentication Details

| Endpoint | Method | Purpose / Notes |
| --- | --- | --- |
| `/cgi/getGDPRParm` | `POST` (empty) | Public (requires `Referer: http://<host>/`). Returns JS setting `nn` (128-hex 512-bit RSA modulus), `ee` (`"010001"`), `seq` (decimal int), `adminSetting`, `userSetting`. |
| `/cgi/getBusy` | `POST` (empty) | Returns `isLogined` and `isBusy` (`0`/`1`). |
| `/cgi_gdpr?9` | `POST` (`text/plain`) | Encrypted `$.dm` JSON RPC (`sign=<rsa_hex>\r\ndata=<aes_b64>\r\n`). Login sets `operation: "cgi", oid: "/cgi/login"` with `isLogin=1` (256-hex RSA sig) and returns `Set-Cookie: JSESSIONID=...` + encrypted `$.ret=0;`. Error `71233` = bad creds; `71234` = temporary lockout. |
| `/` | `GET` | Authenticated root (`root.html`) embeds `<script>var token="<30-hex>";</script>` sent in `TokenID` header on all subsequent `/cgi_gdpr?9` calls (`isLogin=0`, 128-hex RSA sig). |
| `/cgi_gdpr?9` (`oid: "/cgi/auth"`) | `POST` (`operation: "cgi"`) | Changes account password (`{ oldName, newName, oldPwd, name, pwd }`); logs out session on success. Rules (`main_manageCtrl.htm:3084-3132`): 6–32 chars, no spaces, >= 2 char classes, must differ from `oldPwd`. |
| `/cgi_gdpr?9` (`oid: "/cgi/logout"`) | `POST` (`operation: "cgi"`) | Cleanly releases active session so web UI isn't blocked (`isBusy`). |
| `/js/oid_str.js` | `GET` (`Referer`) | Public (no auth). Contains ~1,132–1,271 `INCLUDE_*` flags and ~869 `DEV2_*` / `XTP_*` OID symbols. |
| `/main/<page>.htm` | `GET` (`JSESSIONID` + `Referer`) | `/main/` prefix mandatory (bare `/<page>.htm` returns HTTP `406`). `cwmp.htm`, `snmp.htm`, `portMirror.htm`, `log.htm`, `logConf.htm` return HTTP `406` to `User` role (server-side ACL). |
| `/cgi/<Model>V<Maj><Date><Time><n\|s>_<plat>_<key>_backupcfg.bin` | `GET` (`JSESSIONID` + `Referer`) | Downloads encrypted config backup (DES-ECB when `INCLUDE_AES_ENCRYPT_CONFIGFILE=0`). |

### Critical Wire & Parsing Quirks
1. **RSA is `nopadding` (NOT PKCS#1 v1.5):** `$.rsa.encrypt(s, nn, ee, 512, 0)` splits `s` into 64-byte chunks, right-pads each chunk with `0x00` bytes (`chunk.ljust(64, b"\x00")`), computes `pow(m, e, n)`, and formats each chunk as 128 lowercase hex chars.
2. **`seq` arithmetic:** Uses `int(seq) + len(b64_ciphertext_str)` (character length of Base64 string, NOT raw byte length). `seq` itself is NOT mutated client-side between requests.
3. **AES key/IV encoding:** 16-char ASCII strings used as raw UTF-8 bytes (128-bit key & IV), AES-128-CBC + PKCS#7, standard Base64 (no OpenSSL `"Salted__"` prefix).
4. **Named-field `go` returns `errorcode 9003`:** Always pass `data: {}` (plus `stack` for multi-instance OIDs) when reading.
5. **Raw `0xFF` flash bytes:** `DEV2_SYS_CFG` (and potentially other flash-backed OIDs) contains raw `0xFF` bytes inside unused string fields → decode AES output with `errors="replace"` and parse with `json.loads(..., strict=False)`.
6. **Port 443 drops packets:** Router management UI listens only on HTTP port `80`.

---

## 2. Key `DEV2_*` OIDs & Verified Field Schemas

### WAN, Bridge & Port Binding
- **`DEV2_ADT_WAN`** (`gl`, `so`, `ao`, `do`):
  - Fields: `stack`, `name`, `customConnName`, `accessMode` (`"PON"` / `"EWAN"` / `"USB"`), `connType` (`"PPPoE"` / `"StaticIP"` / `"DHCP"` / `"Bridge"`), `serviceType` (`"Internet"`, `"VOIP,TR069"`, `"Others"`, `"IPTV"`), `enable` (`"0"`/`"1"`), `connStatusV4`, `vlanEnabled`, `vlanMode` (`"0"` off / `"2"` manual tag), `vlanID`, `vlanPr`, `vlanMcast`, `ifName`, `NATEnabled`, `fullconeNATEnabled`, `IGMPProxyEnabled`, `maxMTUSize`, `X_TP_DefaultGw4Conn`, `X_TP_DefaultGw6Conn`, `boundLANIntfList`, `boundTSList`, `boundTSEthList` (`"ETH__0"`..`"ETH__4"`), `disableDHCP`.
- **`DEV2_ETH_INTF`** (`gl`): `alias` (`"LAN1"`..`"LAN5"`, `"EWAN"`, `"LAN"`), `name` (`eth0.3`, `eth0.4`, `eth0.2`, `eth0.1`, `eth0.8`), `status` (`"Up"`/`"Down"`), `maxBitRate`, `duplexMode`.
- **`DEV2_ADT_LAN`** (`gl`, `so`): `stack`, `groupName` (`"Default"`), `IPAddress`, `IPSubnetMask`, `DHCPv4Enable`, `MACAddress`, `ULAEnable`, `ULAPrefix`.
- **`DEV2_DHCPV4_SERVER_POOL`** (`gl`, `so`): `stack`, `minAddress`, `maxAddress`, `IPRouters`, `DNSServers`.
- **Other L2/routing OIDs present in `oid_str.js`:** `DEV2_BRIDGE`, `DEV2_BRIDGE_PORT`, `DEV2_ADT_GROUP`, `DEV2_TRAFFIC_SEPARATION`, `DEV2_TS_ETH_POLICY` (empty `[]` when EasyMesh controller uses `INCLUDE_WPB_ETH_PORT_MAP`), `DEV2_PORT_MIRROR`, `DEV2_ROUTER_V4FWD`, `DEV2_ROUTER_V6FWD`, `DEV2_X_TP_DEFAULTGATEWAY`.

### GPON / OMCI
- **`DEV2_GPON_AUTH`** (`go` / `so` at **`stack: "1,0,0,0,0,0"`**): `gponSn`, `snType` (`0`=ASCII+HEX, `1`=HEX), `gponPwd`, `pwdType`, `oltMode`. (Save triggers `ACT_OP_OMCI_RESTART`.)
- **`DEV2_GPON_AUTH_CTC`**: CTC LOID/password.
- **`DEV2_GPON_SFU_VLAN`**: `vlan_mode` (`0`..`4`), greyed/OLT-controlled when `INCLUDE_GPON_SFU=0`.
- **Also present:** `DEV2_OPTC_INTF`, `DEV2_OPTC_GPON_CFG`, `DEV2_GPON_INTF_STATS`, `DEV2_GPON_INTF_OMCI_STATS`, `DEV2_OMCI_CAP`, `DEV2_OMCI_IOT`.

### Management, Security, CWMP & Wi-Fi
- **`DEV2_MANAGEMENT_SERVER`** (`go`, `so`): `enableCWMP` (`"0"`/`"1"`), `URL`.
- **`DEV2_HTTP_CFG`** (`go`, `so`): `httpLocalEnabled`, `httpsLocalEnabled`, `httpRemoteEnabled`, `httpsRemoteEnabled`, `httpRemotePort`, `httpsRemotePort`, `remoteAll`, `remoteHost`, `httpRefererCheckEnabled`, `localHost`.
- **`DEV2_TELNET_CFG`** (`go`, `so`): `telnetLocalEnabled`, `telnetRemoteEnabled`, `telnetLocalPort`, `telnetRemotePort`, `telnetRemoteAll`, `telnetRemoteHost`.
- **`DEV2_SSH_CFG`** (`go`, `so`): `localEnabled`, `remoteEnabled`, `localPort`, `remotePort`, `remoteAll`, `remoteHost`, `sessionLifeTime`.
- **`DEV2_USER_CFG`** (`go`, `so`): `adminDefaultPwdSign`, `userDefaultPwdSign`, `adminAgileDisable` *(do NOT enable — disables superadmin!)*, `disableTelnetFullReset`, `passwordRegularExpression`.
- **`DEV2_USERS_USER`**: stacks `"1,0,0,0,0,0"` (`Admin`), `"2,0,0,0,0,0"` (`User`), `"3,0,0,0,0,0"` (`Root`); gated behind `INCLUDE_ACCESS_CTRL_EXT=0` on live router.
- **`DEV2_ACL_CFG`** (`gl`, `so`): `service == "Ping"`, `enable`, `location` (`"Local"`/`"Remote"`/`"Both"`).
- **`DEV2_ADT_WIFI_COMMON`** (`gl`, `so`): `stack`, `band` (`"2.4GHz"`, `"5GHz"`), `primaryEnable` (`"0"`/`"1"`), `guestEnable`, `channel`, `primarySSID`, `WPSEnable`.
- **`DEV2_DEV_INFO`** (`go`): `modelName`, `hardwareVersion`, `softwareVersion`, `X_TP_DevModelVersion`, `X_TP_BuildDate`, `X_TP_BuildTime`.
- **`DEV2_PAGE_ACCESS_PERMISSION`**: server-side per-page `visibilityLevel`/`editable`/`remoteAccess` for `User`.

---

## 3. Hidden UI Page Map (Key Pages in `/main/`)

- **GPON WAN Add/Edit chain (the critical discovery):**
  `wan.htm` → loads **`div.htm`** (`#divPage`) → loads **`vlanCfg.htm`** (`#divVlanCfg`) + **`intfBindTS.htm`** (`#divIntfBind`, when `INCLUDE_EASYMESH && INCLUDE_EASYMESH_TS`) or **`intfBind.htm`**.
- **EWAN (separate from GPON):** `ethWan.htm` → `ethWanEdit.htm` (hardcodes `accessMode = 'EWAN'`).
- **GPON / ONT pages:** `gponcfg.htm`, `gponctc.htm`, `sfuVlanCfg.htm`, `wanBasic.htm`, `wanDefaultGateway.htm`.
- **Management / Security:** `manageCtrl.htm` (accounts, remote web, Telnet/SSH, ISP permissions), `backNRestore.htm`, `cwmp.htm` (`406` for User), `snmp.htm` (`406` for User), `portMirror.htm` (`406` for User), `diagnostic.htm`, `firewall.htm`, `ddos.htm`, `dmz.htm`, `virtualServer.htm`, `route.htm`, `lan6.htm`, `dhcp.htm`, `wirelessSettings.htm`.
- **Hidden-page URL trick noted in `menu.htm:1011`:** `http://<host>/#__<webpagename>.htm` (still subject to server-side role ACLs).
