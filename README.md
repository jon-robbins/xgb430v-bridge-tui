# xgb430v-bridge-tui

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

## Documentation & Reverse-Engineering Notes

- **[Technical Bridge Mode How-To](docs/bridge-mode-howto.md)** — Exact step-by-step mechanics required to enable GPON Bridge Mode (`DEV2_ADT_WAN`, `VLAN 2` vs `VLAN 20`, `ETH__4` port binding, downstream OpenWrt/PPPoE setup, Intel `I226` EEE fix, wired management port, and GDPR/LZSS wire protocol).
- **[Reverse-Engineering & Cross-Model Recon (`recon/`)](recon/README.md)** — Agent- and developer-ready dossiers documenting verified wins, confirmed dead ends (UART/Secure Boot/SFU/PPPoE relay), sibling TP-Link Aginet models, and standalone XGS-PON ONT bypass options (`Huawei HN8010Ts-20`, `WAS-110` 8311):
  - [recon/xgb430v-pro.md](recon/xgb430v-pro.md)
  - [recon/other-models.md](recon/other-models.md)

---

## Credits & Acknowledgements

Huge credit to the community researchers whose work made this tool possible:

- **[`tasarren/digi-router-unlocker`](https://github.com/tasarren/digi-router-unlocker)** — Created the browser extension / Tampermonkey userscript for the DIGI TP-Link XGB430v Pro that uncovered the client-side `INCLUDE_USER_RESTRICTION` lock, the DES-ECB backup key derivation (`40981e01`), the TP-Link LZSS backup decompressor, and the `DEV2_*` management OIDs. This TUI directly builds on those findings so users can run the entire setup cleanly from a terminal without needing a browser extension.
- **[`vvalencian/XGB430vProDigiDecrypt`](https://github.com/vvalencian/XGB430vProDigiDecrypt)** — Python credential extractor for DIGI XGB430v Pro backups.
- **[BandaAncha.eu](https://bandaancha.eu/)** community — Particularly *AsTuRkInG*, *Barquillo*, and the DIGI 10Gb fibre threads documenting GPON bridge mode, VLAN 20 behaviour, Intel `I226` EEE caveats, and XGS-PON OLT authentication.

## Licence

MIT — see [LICENSE](LICENSE).
