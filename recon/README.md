# Reverse-Engineering & Cross-Model Recon (`recon/`)

Structured technical notes for **future agents and contributors** extending `xgb430v-bridge-tui` to other TP-Link Aginet / DIGI Spain routers or investigating firmware/hardware internals.

**Purpose:** preserve verified wins, protocol details, and confirmed dead ends so nobody wastes time re-proving them.

## Index

| File | Scope |
| --- | --- |
| [xgb430v-pro.md](xgb430v-pro.md) | Executive dossier on the **TP-Link XGB430v Pro v1.0** (Airoha EN7581, DIGI Spain `Build 250808`): hardware fingerprint, verified wins, and confirmed dead ends |
| [firmware-and-gpl.md](firmware-and-gpl.md) | Deep static audit of EU1 `.bin` (`mkimage4_rsa2048` header table), U-Boot/ATF Secure Boot SMC IDs, MTD partition layouts, EcoNet PON kernel modules, BusyBox/Dropbear patches, and live DIGI vs US2 GPL flag diffs |
| [web-ui-and-datamodel.md](web-ui-and-datamodel.md) | Complete HTTP/GDPR crypto quirks, `DEV2_*` TR-181 OID & field schemas, and hidden `/main/*.htm` page map (`wan.htm` → `div.htm` → `vlanCfg.htm` + `intfBindTS.htm`) |
| [other-models.md](other-models.md) | Sibling TP-Link Aginet routers (`XGB430v`, `EX820v`, `EB810v`, `EX530v`, `EX230v`, `VX230v`, `XX530v`, `XX230v`, `XC220-G3v`, `EX220`, `HX510`), other DIGI Spain 10G routers (`ZTE F8648P`, `Zyxel AX7501`), and external XGS-PON ONT bypass options (`HN8010Ts-20`, `WAS-110` 8311) |

## Quick rules for future agents extending this repo

1. **Always inspect `/js/oid_str.js` first** (read-only `GET` with `Referer` header — no login required on most Aginet units). It leaks ~1,100–1,600 compile-time `INCLUDE_*` flags including:
   - `INCLUDE_WPB_ETH_PORT_MAP` (exact 0-indexed `ETH__0..N` port layout)
   - `INCLUDE_AES_ENCRYPT_CONFIGFILE` (`0` = DES-ECB, `1` = AES-128-CBC)
   - `INCLUDE_DIGITAL_SIGNATURE` (`0` = unsigned backup suffix `n`, `1` = signed `s`)
   - `INCLUDE_BOOT_AGINETCONFIG_PLATFORM` / `CONFIGKEY` (backup URL suffix)
   - `INCLUDE_LOGIN_GDPR_ENCRYPT`, `INCLUDE_GPON_SFU`, `INCLUDE_PPPOE_PASSTHROUGH`, `INCLUDE_CLI_CMD_SH`, `INCLUDE_CONSOLE_CONTROL`
2. **Fetch `/js/tpEncrypt.js` and `/js/encrypt.js` read-only** before assuming GDPR crypto matches — verify RSA bit length (`512` vs `1024`), `flag` (`0` nopadding vs PKCS#1), and `seq` arithmetic.
3. **Never assume `ethWanEdit.htm` handles PON/DSL:** on TP-Link BBA/Aginet platforms, GPON/DSL WAN uses `/main/wan.htm` → `/main/div.htm` + `/main/vlanCfg.htm` + `/main/intfBindTS.htm`, whereas `ethWanEdit.htm` is EWAN-only.
4. **Never publish credentials, cookies, GPON serials, or personal IPs** in `recon/` or `docs/`.
