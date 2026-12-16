# xgb430v-bridge-tui

[English](README.md) | **Català** | [Español](README.es.md)

**Converteix el teu TP-Link XGB430v / XGB430v Pro de DIGI Espanya en un mode Bridge GPON net i tanca l'accés remot de l'operador — directament des del teu ordinador, sense extensions de navegador i sense obrir el router.**

![Vista principal i menú de xgb430v-bridge](docs/images/tui-overview.png)

---

## Per què he fet això

La fibra de 10 Gbps de DIGI Espanya és una gran oferta, però el router TP-Link XGB430v Pro que lliuren té truc: venen 10 Gbps sabent que gairebé ningú no els podrà aprofitar, perquè quatre dels cinc ports Ethernet estan limitats a 1 GbE i DIGI amaga les opcions necessàries per lliurar l'únic port de 10G al teu propi router.

- **Funcions ocultes:** El mode Bridge GPON natiu, l'enllaç per port de 10G i els ajustos avançats ja són al firmware de TP-Link — DIGI simplement els amaga mitjançant JavaScript al navegador (`INCLUDE_USER_RESTRICTION=1`).
- **Porta del darrere de l'operador:** Inclou un compte `admin` ocult i gestió remota TR-069/CWMP activa per defecte sobre la VLAN 2, cosa que permet a DIGI accedir al teu router i sobreescriure la teva configuració en remot.

Només volia fer servir el meu propi router sense doble NAT, sense instal·lar extensions de navegador i sense obrir la carcassa — així que vaig crear aquesta eina. *(Verificat en directe en un DIGI XGB430v Pro v1.0 `Build 250808`: 2.338 / 2.330 Mbps en OpenWrt 2,5G, 1,01 ms de latència, IPv6 `/56` natiu i IPv4 pública dedicada amb Conexión Plus.)*

---

## Inici ràpid

> **Prefereixes fer-ho manualment amb codi de navegador mínim i fàcil d'auditar?** Fes servir **[`tasarren/digi-router-unlocker`](https://github.com/tasarren/digi-router-unlocker)** (extensió de navegador / Tampermonkey) directament a la interfície web de TP-Link i segueix la **[Guia tècnica del mode Bridge](docs/bridge-mode-howto.md)**. Fes servir la TUI autònoma de sota si vols automatitzar tot el procés sense cap extensió de navegador.

### Opció 1 — Descàrrega directa (sense instal·lar Python)

Descarrega'l des de la pàgina de **[Releases](https://github.com/jon-robbins/xgb430v-bridge-tui/releases)**:

- **macOS (Apple Silicon):** Obre `XGB430v-Bridge-macos-arm64.dmg` (signat amb Developer ID i notaritzat per Apple) i fes doble clic a **`XGB430v Bridge.app`** (o arrossega'l a Aplicacions).
- **Windows:** Fes doble clic a `xgb430v-bridge-windows-x86_64.exe` (o executa'l des de PowerShell / Terminal).
- **Linux:** `chmod +x xgb430v-bridge-linux-x86_64 && ./xgb430v-bridge-linux-x86_64`

### Opció 2 — Executar des del codi font amb [`uv`](https://docs.astral.sh/uv/) (Python 3.11+)

```bash
git clone https://github.com/jon-robbins/xgb430v-bridge-tui.git
cd xgb430v-bridge-tui
uv sync
uv run xgb430v-bridge
```

### Què passa quan l'executes

1. **Detecta el router automàticament** a `192.168.1.1` o `192.168.200.1` (o passa-li `--host <ip>`).
2. **Demana una sola contrasenya** — introdueix la contrasenya habitual de `user` de l'etiqueta del router (o la teva contrasenya d'`admin`). Si introdueixes `user`, desxifra automàticament la còpia de seguretat en memòria per extreure la contrasenya oculta d'`admin` i elevar permisos.
3. Tria **`Set up Bridge Mode (Guided)`** — detecta automàticament la teva VLAN de fibra i el mapa de ports, desa una còpia de seguretat privada, mostra les teves dades PPPoE de DIGI *abans* de tallar la WAN, comprova en directe els enllaços físics dels cables i manté intacta la telefonia fixa VoIP de DIGI.

![Assistent guiat del mode bridge i comprovacions posteriors](docs/images/tui-wizard.png)

---

## CLI per a automatització

Cada acció també està disponible com a subordre amb `--dry-run` i `--yes` (credencials via `XGB430V_HOST`, `XGB430V_USER`, `XGB430V_PASSWORD` o introducció interactiva):

```bash
uv run xgb430v-bridge status                                           # inspeccionar estat (elevació automàtica)
uv run xgb430v-bridge backup --out ./xgb430v-backup.bin --show-creds   # desar backup + veure PPPoE/SIP/GPON SN
uv run xgb430v-bridge decrypt-backup ./xgb430v-backup.bin --show-creds # desxifrar un backup local fora de línia
uv run xgb430v-bridge bridge --dry-run                                 # previsualitzar canvis del mode Bridge GPON
uv run xgb430v-bridge bridge                                           # aplicar mode Bridge GPON al port blau de 10G
uv run xgb430v-bridge harden --disable-wifi                            # desactivar accés remot, CLI i Wi-Fi
uv run xgb430v-bridge revert                                           # revertir a PPPoE encaminat
```

![Estat tècnic de les interfícies WAN i credencials extretes](docs/images/tui-technical.png)

---

## Avisos i matriu de compatibilitat

- **Provat únicament a la meva unitat:** Aquesta eina s'ha desenvolupat i verificat al meu propi router de DIGI Espanya. Els operadors distribueixen diverses revisions de maquinari i envien actualitzacions de firmware que poden canviar el xifratge del backup (per exemple, passar de DES-ECB a AES), els camps del model de dades o el mapatge de ports sense avís previ.
- **Fes-lo servir sota la teva responsabilitat:** Desa sempre una còpia de seguretat `_backupcfg.bin` abans de fer canvis. Com que aquesta eina només utilitza ajustos natius del router (no flaixeja firmware), mantenir premut el botó ocult de **Reset** durant ~10 segons restaura els valors de fàbrica de DIGI si alguna cosa surt malament.
- **L'has verificat en un altre model o versió de firmware?** Obre una PR actualitzant la taula següent (i `recon/other-models.md`) amb el teu model exacte, versió de maquinari i cadena de versió del firmware.

| Model | Rev. Maquinari | Operador / Regió | Versió de firmware | Estat | Notes |
| --- | --- | --- | --- | --- | --- |
| **TP-Link XGB430v Pro** | `v1.0` | DIGI Espanya | `0.2.0 3.2.1 v60c3.0 Build 250808 Rel.72518n` | **Verificat** | Flux complet: elevació automàtica, Bridge GPON a `WAN/LAN5` (10G), CWMP desactivat, enduriment i desxifratge de backup |
| **TP-Link XGB430v** *(no Pro, 2,5G)* | `v1.0` | DIGI Espanya | *(sense provar)* | **Calen proves de la comunitat** | El mapa dinàmic de ports (`INCLUDE_WPB_ETH_PORT_MAP`) hauria de detectar el port de 2,5G automàticament — PRs benvingudes |
| **Altres compilacions XGB430v / Aginet** | — | Qualsevol | *(sense provar)* | **Sense provar** | Si `INCLUDE_AES_ENCRYPT_CONFIGFILE=1`, l'elevació automàtica avisa netament; l'accés directe amb `admin` pot continuar funcionant |

---

## Documentació tècnica i enginyeria inversa

*(La documentació tècnica detallada i les notes de reconeixement són en anglès.)*

- **[Guia tècnica pas a pas del mode Bridge (`docs/bridge-mode-howto.md`)](docs/bridge-mode-howto.md)** — Mecànica exacta necessària per activar el mode Bridge GPON (`DEV2_ADT_WAN`, `VLAN 2` vs `VLAN 20`, enllaç al port `ETH__4`, configuració d'OpenWrt/PPPoE aigües avall, solució EEE a Intel `I226`, port cablejat de gestió i protocol GDPR/LZSS).
- **[Notes d'enginyeria inversa i altres models (`recon/`)](recon/README.md)** — Dossiers tècnics amb èxits verificats, camins descartats confirmats (UART / Secure Boot / SFU / PPPoE relay), auditoria del firmware EU1 i GPL, mapa d'OIDs TR-181, models germans de TP-Link Aginet i alternatives amb ONT XGS-PON pròpia (`Huawei HN8010Ts-20`, `WAS-110` 8311):
  - [recon/xgb430v-pro.md](recon/xgb430v-pro.md) — Resum executiu, èxits i descartats
  - [recon/firmware-and-gpl.md](recon/firmware-and-gpl.md) — Capçalera EU1 `mkimage4_rsa2048`, IDs SMC de Secure Boot a U-Boot/ATF, particions MTD, mòduls PON i diferències entre firmware DIGI i GPL
  - [recon/web-ui-and-datamodel.md](recon/web-ui-and-datamodel.md) — Particularitats criptogràfiques GDPR, esquemes `DEV2_*` i mapa de pàgines ocultes `/main/*.htm`
  - [recon/other-models.md](recon/other-models.md) — Models TP-Link Aginet relacionats, altres routers DIGI 10G, ONT pròpia i fils verificats de BandaAncha

---

## Divulgació sobre IA

L'aplicació CLI, les funcions i aquesta traducció al català han estat desenvolupades amb IA (Qwen4 35B + DeepSeek Flash 4.1 1214 + Gemini 4 Neon), però n'he auditat tot el codi. A més, li vaig dir al model «no facis cap error», així que hauria d'anar bé.

---

## Crèdits i fils útils

Un enorme agraïment als investigadors de la comunitat la feina dels quals ha fet possible aquesta eina:

- **[`tasarren/digi-router-unlocker`](https://github.com/tasarren/digi-router-unlocker)** — Autor de l'extensió de navegador / userscript de Tampermonkey per al TP-Link XGB430v Pro de DIGI que va descobrir el bloqueig al client `INCLUDE_USER_RESTRICTION`, la derivació de clau DES-ECB (`40981e01`), el descompressor LZSS de còpies de seguretat TP-Link i els OIDs de gestió `DEV2_*`. Aquesta TUI es basa directament en aquestes troballes per executar tot el procés de manera neta sense extensió de navegador.
- **[`vvalencian/XGB430vProDigiDecrypt`](https://github.com/vvalencian/XGB430vProDigiDecrypt)** — Extractor en Python de credencials per a còpies de seguretat del DIGI XGB430v Pro.
- **Fils de la comunitat [BandaAncha.eu](https://bandaancha.eu/) (en castellà, enllaços verificats):**
  - [Ver datos PPPoE, GPON SN y activar modo Bridge en el router Tp-Link XGB430v de Digi](https://bandaancha.eu/foros/obtener-datos-pppoe-activar-modo-bridge-1759153) — Fil principal sobre mode Bridge i extracció de PPPoE/GPON SN (*AsTuRkInG* / *Barquillo*)
  - [Script para extraer credenciales admin del router Tp-Link XGB430v Pro de Digi](https://bandaancha.eu/foros/script-python-extraer-credenciales-admin-1761260) — Debat sobre l'extracció en Python de credencials `admin`
  - [Reseteo de interfaz WAN con Tp-Link XGB430v modo bridge y intel I226 en OpenWrt](https://bandaancha.eu/foros/reseteo-interfaz-wan-tp-link-xgb430v-1761619) — Solució als reinicis d'enllaç 2,5G amb Intel `I226-V` en mode bridge sota OpenWrt
  - [Tp-Link XGB430v Pro modo Bridge con Asus rt-be88u Fibra 10Gbit](https://bandaancha.eu/foros/tp-link-xgb430v-pro-modo-bridge-asus-rt-1759615) — Configuració bridge a 10 Gbps amb router Asus propi
  - [Cómo sustituir el router de la fibra Digi 10Gb por un ONT XGS-PON y router propio](https://bandaancha.eu/foros/sustituir-router-zte-f8648p-ont-xgspon-1749897) — Substituir del tot el router de DIGI per una ONT XGS-PON externa i router 10G propi
  - [FAQ configuraciones y soluciones para Digi: router propio, telefonía, etc.](https://bandaancha.eu/foros/hilos-sobre-configuraciones-soluciones-1742255) — Índex principal de guies sobre router propi i VoIP a DIGI
  - [Cómo es el router TP-Link XGB430v de fibra Pro-Digi 10 Gb](https://bandaancha.eu/articulos/digi-estrena-nuevo-router-wifi-7-fibra-11577) — Article d'anàlisi del maquinari

## Llicència

MIT — vegeu [LICENSE](LICENSE).
