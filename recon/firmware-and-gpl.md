# Firmware, Bootloader, Kernel & GPL Audit — TP-Link XGB430v Pro (Airoha EN7581)

*Deep static audit of the official EU1 0.3.0 firmware binary, the 3.3 GB GPL compliance tarball (`XGB430-PRO_US2_1.6_GPL.tar.gz`), device trees (`ecnt.dts`, `an7581.dtsi`), and live DIGI Spain feature flags (`oid_str.js`). Intended for future reverse-engineering agents so the 3.3 GB tarball does not need to be re-extracted.*

---

## 1. Official EU1 Firmware Container (`LINUX_FILE_TAG` / `mkimage4_rsa2048`)

Analysed image: `XGB430v Pro (EU1) 1.0-0.3.0 3.1.10 v60c3.0 Build 250817 Rel.55427n.bin` (46,461,566 bytes = `0x2c4f27e`).
Header matches `platform/host_tools/src4/mkimage.h` compiled with `#define TAG_RSA2048` (`INCLUDE_IMAGE_NEW_TAG=y`).

| Offset | Field | Value / Notes |
| --- | --- | --- |
| `0x000` | `tagVersion` | `0x04000004` (`TAG_RSA2048`) |
| `0x004` | `hardwareId[16]` | `596e3104aebeb8320dd2cc5f03406627` |
| `0x014` | `firmwareId[16]` | `22011719891011778899aabbccddeeff` |
| `0x024` | `oemId[16]` | `70a8f6c81f52d467a8a10cb052ddfcb7` |
| `0x034` | `productId` | `0x24b82c01` *(EU1; DIGI ESDIGI is `0x40981e01`)* |
| `0x038` | `productVer` | `0x000600c3` (`v60c3`) |
| `0x03c` | `addHver` | `0x0` |
| `0x040` | `imageValidToken[20]` | all zero (MD5 token unused in signed release wrapper) |
| `0x054` | `magicNum[20]` | `55aa55aaf1e2d3c4e5a66a5e4c3d2e1faa55aa55` |
| `0x068` | `kernelTextAddr` / `EntryPoint` | `0x00000001` / `0x10088000` |
| `0x070` | `totalImageLen` | `0x02c4ef4e` (`46,460,750` = file size − `0x330`) |
| `0x074` | `kernelAddress` / `Len` | `0x00080000` / `0x00373328` (3,617,576 B) |
| `0x07c` | `rootfsAddress` / `Len` | `0x003f3328` / `0x0285bb8d` (42,318,733 B) |
| `0x084` | `bootAddress` / `Len` | `0x00000000` / `0x00080000` (524,288 B) |
| `0x08c` | `swRevision` / `platformVer` / `specialVer` | `0x55aa0003` / `0xa503010a` / `0x00000001` |
| `0x098` | `binCrc32` | `0x95d47120` (pre-encryption CRC32; raw payload CRC32 is `0xad10ce4c`) |
| `0x0d0`–`0x1cf` | `sig[128]`, `resSig[128]` | all zero |
| `0x1d0` | `dmVersion` | `0x5a000002` |
| `0x1d4` | `prehookFsAddress` / `Len` | `0x02c4eeb5` / `0x99` (153 B) |
| `0x200` | `st_cls.head` | `type = 1` (`IMAGE_SUBTAG_TYPE_SG_CLS`), `len = 0x128` |
| `0x208` | `st_cls.rsa256[256]` | 256-byte **RSA-2048 signature** |
| `0x308` | `st_cls.iv[32]` | all zero (symmetric IV handled outside subtag) |
| `0x328` | `st_end.head` | `type = 0` (`IMAGE_SUBTAG_TYPE_END`), `len = 8` |
| `0x330`–EOF | Encrypted payload | Shannon entropy **8.0**; no plaintext `hsqs`/`sqsh`, FDT (`0xd00dfeed`), or LZMA (`5d0000`) |

---

## 2. U-Boot, ARM Secure Boot, Console Gating & Recovery Hooks

Source: `sdk/an7551/tclinux_phoenix/bootloader/Uboot/u-boot-2014.04-rc1/` (prebuilt `boot.bin` = 524,288 B).

### 2.1 Boot & Security Locks
- **Boot command (`boot.bin`):** `bootcmd=flash tpimg;bootm 81800200` (`common/ecnt/cmd_flash.c:223-273`, `lib/tp_bootlib.c`).
- **ARM Secure Boot (`TCSUPPORT_ARM_SECURE_BOOT=y`):**
  - `drivers/misc/ecnt/image/ecnt_verify.c`: parses ARM FIP ToC headers (`TOC_HEADER_NAME = 0xAA640001`, `FIP_MAX_HEADER_SIZE = 0x2000`, `FDT_OFFSET = 0x2100` in `424_mtdsplit_modify.patch`) and calls ARM TrustZone ATF SMCs:
    - `0x82000003`: `get_sha_alg()` (`HASH_MODE_MASK=0x1` selects SHA-256 vs SHA-512)
    - `0x82000205`: `SIP_VERIFY_BL33` (mirrored in Linux module `arm_secure_upgrade/secure_upgrade.c`)
    - `smc_id |= 0x10`: `decrypt_and_verify_img()` using `CONFIG_RAMFS_BASE = 0x8B000000` for `ENCRYPTED_FW` / `ENCRYPTED_OUTER_HEADER`
- **U-Boot console login lock (`common/cmd_login.c`):** Verifies U-Boot prompt login using **PBKDF2-SHA512 (30,000 iterations)** via ATF SMC **`0x82000004`** against flash offset `0x7be70`.
- **Runtime UART TX/RX gating (`INCLUDE_CONSOLE_CONTROL=1` on live router):** `platform/build/makes/common/init_console.sh` reads `fw_printenv console_tx_control` and `console_rx_control` and writes to `/proc/tplink/console_control`.

### 2.2 U-Boot Recovery & Environment
- `common/main.c:236-311`: `CONFIG_BOOTDELAY=4` polls `AginetConfigProcess(10000, 3)` (`AginetConfigV3/src/` omitted from GPL tarball) and Ctrl+C (`ch == 3`).
- `net/tftp.c:522-545`: `CONFIG_CMD_TFTPSRV` + `CONFIG_ECNT_TFTP_AUTO_UPGRADE` (`ipaddr=192.168.1.1`, `serverip=192.168.1.100`, `bootfile=tclinux.bin`).
- `drivers/misc/ecnt/net/multiupgrade.c`: EcoNet multicast upgrade listener (`MULTI_BUF_BASE=0x81800000`, `MULTI_UPGRADE_PKT_TAG` frames >= 1048 B).
- `uip/apps/webserver/httpd.c`: U-Boot web failsafe (`"Uip activated"`), though all flashed images remain subject to ATF/RSA verification.
- Memory map (`an7581_evb.h`): `SDRAM_BASE=0x80000000` (1 GiB), `TEXT_BASE=0x81E00000`, `LOAD_ADDR=0x81800000`, `DECOMP_ADDR=0x80080000`, `ENV_OFFSET=0x7C000` (16 KiB), `ATF_OFFSET=0x20000`, `UBOOT_OFFSET=0x40000`, prompt `"ECNT> "`.

### 2.3 Flash / MTD Partition Layouts
- **TP-Link `INCLUDE_MTD_TYPE_RAW2` (`tp_bootlib.h`, 256 MiB SPI-NAND, erase block `0x20000`):**
  - `BOOT`: `0x0` (size `0x420000`)
  - `MISC`: `0x420000` (size `0x200000`; sub-block indices: `0=CONFIG`, `2=OTHER`, `3=DATA`, `4=WIFI`, `5=WIFI_5G`, `6=WIFI_6G`, `7=PON`, `8=IMCONF`, `9=CONFIG_BAK`)
  - `KERNEL` / `ROOTFS` (slot 1): `0x620000` (10 MiB) / `0x1020000` (`/dev/mtdblock5 ro`)
  - `KERNEL2` / `ROOTFS2` (slot 2): `0x4e00000` / `0x5800000` (`/dev/mtdblock8 ro`)
  - `BFLAG` (dual-image boot flag): `0x9be0000`
- **Device Tree (`ecnt.dts`):** `bootloader@0` (`0x80000`), `tclinux@80000` (`0x3200000`), `tclinux_slave@2880000` (`0x3280000`, `0x3200000`), `rootfs_data@5080000` (`0x6480000`, `0x800000`), `chosen.bootargs = "root=/dev/mtdblock3 ro console=ttyS0,115200n8 earlycon init=/sbin/init"` (no `hybrid` arg).

---

## 3. Kernel Modules, Userland Binaries & Live DIGI vs US2 GPL Flag Diffs

### 3.1 Proprietary EcoNet Kernel Modules (`rcS.openwrt-21.02.econet:188-250`)
Loaded in order: `econet_bob.ko dualbob=7572`, `en7572.ko`, `phy_10g.ko`, `xpon_10g.ko`, `xpon_int.ko`, `xponmap.ko`, `vlantag.ko`, `multiwan.ko`, `ponvlan.ko`, `xpon_igmp.ko`, `gpon_flow.ko`, `ponmacfilter.ko`, `client_recognition.ko`.
Kernel 5.4.55 (`aarch64`) enables: `CONFIG_BRIDGE`, `CONFIG_BRIDGE_NETFILTER`, `CONFIG_VLAN_8021Q`, `CONFIG_NF_TABLES`, `CONFIG_IP_NF_IPTABLES`, `CONFIG_BRIDGE_NF_EBTABLES` (with `BROUTE`, `VLAN`, `MARK`, plus `301_ebtables_support_ecnt_multiwan_module.patch`), `CONFIG_PPP`, `CONFIG_PPPOE`, `CONFIG_MTD_SPLIT_FIT_FW`.

### 3.2 Userland Binaries & TP-Link Patches
- **`busybox-1.23.2`:** `networking/telnetd.c:111` hardcodes `G.loginpath = "cli"`. Applets include `ash`, `ifconfig`, `vconfig`, `route`, `tftp`, `telnet`, `telnetd`, `awk`, `sed`, `dmesg`; omits `brctl`, `ip` (separate `iproute2`), `nc`, `wget`, `httpd`, `vi`, `passwd`, `su`, `crond`.
- **`dropbear-2020.80`:** In US2 GPL (`INCLUDE_SSH_ACCESS` unset), `svr-chansession.c:447-456, 893-915` compiles out `shell`/`pty-req` and hardcodes `pw_shell = "/bin/true"` (app/cloud tunnel only). On live DIGI (`INCLUDE_SSH_ACCESS=1`), `INCLUDE_CLI_CMD_SH=0` still confines CLI sessions to `TP-Link(conf)#`.
- **`rp-pppoe-4.0` (`pppoe-relay`):** Gated on `INCLUDE_PPPOE_PASSTHROUGH=y` (`Makefile.apps.public:64-66`) — **not compiled**.
- **`dnsmasq-2.89`:** Compiled with `-DNO_DHCP -DNO_TFTP -DNO_DBUS -DNO_LOG -DNO_SCRIPT -DNO_IPSET -DNO_INOTIFY` (DNS proxy only).
- **Other compiled packages:** `ppp-2.4.5` (`-DINCLUDE_PADT_PRECEDE`), `iptables-1.4.17`, `ebtables` (OpenWrt SDK), `openssl-1.1.1f`, `curl-8.4.0`, `nginx-1.22.0` (USB HTTP), `samba-3.6.25`, `vsftpd-2.3.2`, `snmpdv3` (`5.9.4`), `strongswan-5.9.14`, `openvpn-2.6.6`, `tcpdump-4.3.0`, `strace-6.5`, `ethtool-4.13`. `usr/bin/lua` is explicitly deleted at `Makefile.rootfs:706`.
- **Omitted from GPL tarball:** `platform/apps/private/` (`cmm`, `libcmm.so`, `httpd`, `cli`, `cwmp`, `omci`, backup crypto), `dataModel/`, `image/`, `AginetConfigV3/src/`.

### 3.3 Key Flag Diffs: Live DIGI (`oid_str.js`) vs US2 GPL (`config.bba`)

| Flag | Live DIGI (`Build 250808`) | US2 GPL (`1.6`) | Practical Impact |
| --- | --- | --- | --- |
| `INCLUDE_AES_ENCRYPT_CONFIGFILE` | **`0`** | `y` | DIGI uses **DES-ECB** (`_backupcfg.bin`), enabling `xgb430v-bridge` auto-elevation |
| `INCLUDE_DIGITAL_SIGNATURE` | **`0`** | unset | Unsigned backup filename suffix `n` |
| `INCLUDE_BOOT_AGINETCONFIG_CONFIGKEY` | `"0616049665"` | `"01194230529"` | Backup filename suffix (`_agc3000_0616049665_backupcfg.bin`) |
| `INCLUDE_SSH_ACCESS` | **`1`** | unset | `DEV2_SSH_CFG` active on live DIGI (still restricted CLI, `INCLUDE_CLI_CMD_SH=0`) |
| `INCLUDE_WEB_TELNET` / `INCLUDE_REMOTE_TELNET` | **`1` / `1`** | unset | `DEV2_TELNET_CFG` active on live DIGI |
| `INCLUDE_SNMP` / `INCLUDE_SNMPV3` | `1` / undef | unset / `y` | SNMPv1/2 on live DIGI (`snmp.htm` returns 406 to `User`) |
| `INCLUDE_CWMP_SSL_VERIFY_PEER` | `1` | unset | Strict ACS TLS verification on DIGI |
| `INCLUDE_REMOTE_HTTP_SUPER_CTRL` | `0` | `y` | `DEV2_SUPER_HTTP_CFG` gated off in UI on live DIGI |
| `INCLUDE_PPPOE_PASSTHROUGH` | unset | unset | Not compiled in either |
| `INCLUDE_GPON_SFU` / `TCSUPPORT_PON_SFU_HGU_HYBRID` | `0` / unset | unset / unset | Pure SFU mode not built in either |
| `INCLUDE_CONSOLE_CONTROL` | **`1`** | `y` | Runtime UART gating active on live DIGI |
| `INCLUDE_USER_RESTRICTION` / `INCLUDE_DIGI` | **`1`** (frozen) / **`1`** | `y` / unset | Client-side UI lockdown |
