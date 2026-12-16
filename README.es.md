# xgb430v-bridge-tui

[English](README.md) | [Català](README.ca.md) | **Español**

**Convierte tu TP-Link XGB430v / XGB430v Pro de DIGI España en un modo Bridge GPON limpio y cierra el acceso remoto del operador — directamente desde tu equipo, sin extensiones de navegador y sin abrir el router.**

![Vista principal y menú de xgb430v-bridge](docs/images/tui-overview.png)

---

## Por qué creé esto

La fibra de 10 Gbps de DIGI España es una gran oferta, pero el router TP-Link XGB430v Pro que entregan tiene truco: venden 10 Gbps sabiendo que casi nadie podrá aprovecharlos, porque cuatro de sus cinco puertos Ethernet están limitados a 1 GbE y DIGI oculta las opciones necesarias para entregar el único puerto de 10G a tu propio router.

- **Funciones ocultas:** El modo Bridge GPON nativo, el enlace por puerto 10G y los ajustes avanzados ya están en el firmware de TP-Link — DIGI simplemente los esconde mediante JavaScript en el navegador (`INCLUDE_USER_RESTRICTION=1`).
- **Puerta trasera del operador:** Incluye una cuenta `admin` oculta y gestión remota TR-069/CWMP activa de serie sobre la VLAN 2, lo que permite a DIGI acceder a tu router y sobrescribir tu configuración en remoto.

Solo quería usar mi propio router sin doble NAT, sin instalar extensiones de navegador y sin abrir la carcasa — así que creé esta herramienta. *(Probado en directo en DIGI XGB430v Pro v1.0 `Build 250808`: 2.338 / 2.330 Mbps en OpenWrt 2,5G, 1,01 ms de latencia, IPv6 `/56` nativo e IPv4 pública dedicada con Conexión Plus.)*

---

## Inicio rápido

> **¿Prefieres hacerlo manualmente con código de navegador mínimo y fácil de auditar?** Usa **[`tasarren/digi-router-unlocker`](https://github.com/tasarren/digi-router-unlocker)** (extensión de navegador / Tampermonkey) directamente en la interfaz web de TP-Link y sigue la **[Guía técnica del modo Bridge](docs/bridge-mode-howto.md)**. Usa la TUI independiente de abajo si prefieres automatizar todo el proceso sin ninguna extensión de navegador.

### Opción 1 — Descarga directa (sin instalar Python)

Descárgalo desde la página de **[Releases](https://github.com/jon-robbins/xgb430v-bridge-tui/releases)**:

- **macOS (Apple Silicon):** Abre `XGB430v-Bridge-macos-arm64.dmg` (firmado con Developer ID y notarizado por Apple) y haz doble clic en **`XGB430v Bridge.app`** (o arrástralo a Aplicaciones).
- **Windows:** Haz doble clic en `xgb430v-bridge-windows-x86_64.exe` (o ejecútalo desde PowerShell / Terminal).
- **Linux:** `chmod +x xgb430v-bridge-linux-x86_64 && ./xgb430v-bridge-linux-x86_64`

### Opción 2 — Ejecutar desde código fuente con [`uv`](https://docs.astral.sh/uv/) (Python 3.11+)

```bash
git clone https://github.com/jon-robbins/xgb430v-bridge-tui.git
cd xgb430v-bridge-tui
uv sync
uv run xgb430v-bridge
```

### Qué ocurre al ejecutarlo

1. **Detecta el router automáticamente** en `192.168.1.1` o `192.168.200.1` (o pásale `--host <ip>`).
2. **Pide una sola contraseña** — introduce la contraseña habitual de `user` de la pegatina del router (o tu contraseña de `admin`). Si introduces `user`, descifra automáticamente la copia de seguridad en memoria para extraer la contraseña oculta de `admin` y elevar permisos.
3. Elige **`Set up Bridge Mode (Guided)`** — detecta automáticamente tu VLAN de fibra y el mapa de puertos, guarda una copia de seguridad privada, muestra tus credenciales PPPoE de DIGI *antes* de cortar la WAN, comprueba en directo los enlaces de cable físicos y mantiene intacta la telefonía fija VoIP de DIGI.

![Asistente guiado de modo bridge y comprobaciones posteriores](docs/images/tui-wizard.png)

---

## CLI para automatización

Cada acción está disponible también como subcomando con `--dry-run` y `--yes` (credenciales mediante `XGB430V_HOST`, `XGB430V_USER`, `XGB430V_PASSWORD` o solicitud interactiva):

```bash
uv run xgb430v-bridge status                                           # inspeccionar estado (elevación automática)
uv run xgb430v-bridge backup --out ./xgb430v-backup.bin --show-creds   # guardar backup + ver PPPoE/SIP/GPON SN
uv run xgb430v-bridge decrypt-backup ./xgb430v-backup.bin --show-creds # descifrar un backup local sin conexión
uv run xgb430v-bridge bridge --dry-run                                 # previsualizar cambios del modo Bridge GPON
uv run xgb430v-bridge bridge                                           # aplicar modo Bridge GPON en el puerto azul 10G
uv run xgb430v-bridge harden --disable-wifi                            # desactivar acceso remoto, CLI y Wi-Fi
uv run xgb430v-bridge revert                                           # revertir a PPPoE enrutado
```

![Estado técnico de interfaces WAN y credenciales extraídas](docs/images/tui-technical.png)

---

## Avisos y matriz de compatibilidad

- **Probado únicamente en mi unidad:** Esta herramienta se desarrolló y verificó en mi propio router de DIGI España. Los operadores distribuyen varias revisiones de hardware y envían actualizaciones de firmware que pueden cambiar el cifrado del backup (por ejemplo, pasar de DES-ECB a AES), los campos del modelo de datos o el mapeo de puertos sin previo aviso.
- **Úsalo bajo tu propia responsabilidad:** Guarda siempre una copia de seguridad `_backupcfg.bin` antes de hacer cambios. Como esta herramienta solo usa ajustes nativos del router (no flashea firmware), mantener pulsado el botón oculto de **Reset** durante ~10 segundos restaura los valores de fábrica de DIGI si algo sale mal.
- **¿Lo has verificado en otro modelo o versión de firmware?** Abre una PR actualizando la tabla siguiente (y `recon/other-models.md`) con tu modelo exacto, versión de hardware y cadena de versión de firmware.

| Modelo | Rev. Hardware | Operador / Región | Versión de firmware | Estado | Notas |
| --- | --- | --- | --- | --- | --- |
| **TP-Link XGB430v Pro** | `v1.0` | DIGI España | `0.2.0 3.2.1 v60c3.0 Build 250808 Rel.72518n` | **Verificado** | Flujo completo: elevación automática, Bridge GPON en `WAN/LAN5` (10G), CWMP desactivado, bastionado y descifrado de backup |
| **TP-Link XGB430v** *(no Pro, 2,5G)* | `v1.0` | DIGI España | *(sin probar)* | **Se necesitan pruebas de la comunidad** | El mapa dinámico de puertos (`INCLUDE_WPB_ETH_PORT_MAP`) debería detectar el puerto 2,5G automáticamente — PRs bienvenidas |
| **Otras compilaciones XGB430v / Aginet** | — | Cualquiera | *(sin probar)* | **Sin probar** | Si `INCLUDE_AES_ENCRYPT_CONFIGFILE=1`, la elevación automática avisa limpiamente; el login directo con `admin` puede seguir funcionando |

---

## Documentación técnica e ingeniería inversa

*(La documentación técnica detallada y las notas de reconocimiento están en inglés.)*

- **[Guía técnica paso a paso del modo Bridge (`docs/bridge-mode-howto.md`)](docs/bridge-mode-howto.md)** — Mecánica exacta necesaria para activar el modo Bridge GPON (`DEV2_ADT_WAN`, `VLAN 2` frente a `VLAN 20`, enlace al puerto `ETH__4`, configuración de OpenWrt/PPPoE aguas abajo, solución EEE en Intel `I226`, puerto cableado de gestión y protocolo GDPR/LZSS).
- **[Notas de ingeniería inversa y otros modelos (`recon/`)](recon/README.md)** — Dossieres técnicos con logros verificados, callejones sin salida confirmados (UART / Secure Boot / SFU / PPPoE relay), auditoría del firmware EU1 y GPL, mapa de OIDs TR-181, modelos hermanos de TP-Link Aginet y alternativas con ONT XGS-PON propia (`Huawei HN8010Ts-20`, `WAS-110` 8311):
  - [recon/xgb430v-pro.md](recon/xgb430v-pro.md) — Resumen ejecutivo, victorias y descartes
  - [recon/firmware-and-gpl.md](recon/firmware-and-gpl.md) — Cabecera EU1 `mkimage4_rsa2048`, IDs SMC de Secure Boot en U-Boot/ATF, particiones MTD, módulos PON y diferencias entre firmware DIGI y GPL
  - [recon/web-ui-and-datamodel.md](recon/web-ui-and-datamodel.md) — Particularidades criptográficas GDPR, esquemas `DEV2_*` y mapa de páginas ocultas `/main/*.htm`
  - [recon/other-models.md](recon/other-models.md) — Modelos TP-Link Aginet relacionados, otros routers DIGI 10G, ONT propia e hilos verificados de BandaAncha

---

## Transparencia sobre IA

La aplicación CLI, las funciones y esta traducción al español fueron desarrolladas con IA (Qwen4 35B + DeepSeek Flash 4.1 1214 + Gemini 4 Neon), pero he auditado todo el código. Además, le dije al modelo «no cometas errores», así que debería ir bien.

---

## Créditos e hilos útiles

Enorme agradecimiento a los investigadores de la comunidad cuyo trabajo hizo posible esta herramienta:

- **[`tasarren/digi-router-unlocker`](https://github.com/tasarren/digi-router-unlocker)** — Autor de la extensión de navegador / userscript de Tampermonkey para el TP-Link XGB430v Pro de DIGI que descubrió el bloqueo cliente `INCLUDE_USER_RESTRICTION`, la derivación de clave DES-ECB (`40981e01`), el descompresor LZSS de copias de seguridad TP-Link y los OIDs de gestión `DEV2_*`. Esta TUI se apoya directamente en esos hallazgos para ejecutar todo el proceso de forma limpia sin extensión de navegador.
- **[`vvalencian/XGB430vProDigiDecrypt`](https://github.com/vvalencian/XGB430vProDigiDecrypt)** — Extractor en Python de credenciales para copias de seguridad del DIGI XGB430v Pro.
- **Hilos de la comunidad [BandaAncha.eu](https://bandaancha.eu/) (enlaces verificados):**
  - [Ver datos PPPoE, GPON SN y activar modo Bridge en el router Tp-Link XGB430v de Digi](https://bandaancha.eu/foros/obtener-datos-pppoe-activar-modo-bridge-1759153) — Hilo principal sobre modo Bridge y extracción de PPPoE/GPON SN (*AsTuRkInG* / *Barquillo*)
  - [Script para extraer credenciales admin del router Tp-Link XGB430v Pro de Digi](https://bandaancha.eu/foros/script-python-extraer-credenciales-admin-1761260) — Debate sobre la extracción en Python de credenciales `admin`
  - [Reseteo de interfaz WAN con Tp-Link XGB430v modo bridge y intel I226 en OpenWrt](https://bandaancha.eu/foros/reseteo-interfaz-wan-tp-link-xgb430v-1761619) — Solución a reinicios de enlace 2,5G con Intel `I226-V` en modo bridge bajo OpenWrt
  - [Tp-Link XGB430v Pro modo Bridge con Asus rt-be88u Fibra 10Gbit](https://bandaancha.eu/foros/tp-link-xgb430v-pro-modo-bridge-asus-rt-1759615) — Configuración bridge a 10 Gbps con router Asus propio
  - [Cómo sustituir el router de la fibra Digi 10Gb por un ONT XGS-PON y router propio](https://bandaancha.eu/foros/sustituir-router-zte-f8648p-ont-xgspon-1749897) — Sustituir por completo el router de DIGI por una ONT XGS-PON externa y router 10G propio
  - [FAQ configuraciones y soluciones para Digi: router propio, telefonía, etc.](https://bandaancha.eu/foros/hilos-sobre-configuraciones-soluciones-1742255) — Índice principal de guías sobre router propio y VoIP en DIGI
  - [Cómo es el router TP-Link XGB430v de fibra Pro-Digi 10 Gb](https://bandaancha.eu/articulos/digi-estrena-nuevo-router-wifi-7-fibra-11577) — Artículo de análisis del hardware

## Licencia

MIT — ver [LICENSE](LICENSE).
