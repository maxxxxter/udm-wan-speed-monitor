# UDM WAN Speed Monitor

[![Download](https://img.shields.io/badge/Download-Última%20versión-00c853?style=for-the-badge&logo=windows&logoColor=white)](https://github.com/maxxxxter/udm-wan-speed-monitor/releases/latest)
[![Build](https://github.com/maxxxxter/udm-wan-speed-monitor/actions/workflows/build.yml/badge.svg)](https://github.com/maxxxxter/udm-wan-speed-monitor/actions/workflows/build.yml)
[![GPL-3.0](https://img.shields.io/badge/License-GPL--3.0-blue)](LICENSE)

[Deutsch](README.md) · [English](README.en.md) · **Español** · [Français](README.fr.md) · [Italiano](README.it.md) · [Nederlands](README.nl.md) · [Polski](README.pl.md) · [Português](README.pt.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [繁體中文](README.zh.md) · [Página del proyecto](https://maxxxxter.github.io/udm-wan-speed-monitor/)

App de escritorio para Windows que muestra en directo lo que pasa por las líneas de internet de tu UniFi Dream Machine: bajada, subida y ping por WAN, qué línea está activa, cuánto usas de tu tarifa, quién consume más y cuándo se cayó una línea. Funciona con UDM, UDM Pro, UDM SE, UDM Pro Max, UCG y UXG. Gratis, código abierto, sin cuenta, sin nube.

![UDM WAN Speed Monitor 2.0](assets/screenshot-2.0-unifi.png)

## Funciones

- **En directo**: bajada, subida y ping para cualquier número de WAN mediante el flujo de eventos de la UDM, con consulta periódica como respaldo. Estado activa, reserva y sin conexión por línea.
- **Grandes consumidores**: cada fila se llena con su parte del tráfico, se vuelve roja con un rayo por encima del 50 %, llamas para el top 3. La pequeña esquina abajo a la derecha despliega tres dispositivos más.
- **Speedtest honesto**: se resta el tráfico de otros dispositivos durante la prueba. Las pruebas programadas esperan a una línea tranquila. Opcional y experimental: una regla de UniFi frena brevemente a los demás dispositivos.
- **Bufferbloat, jitter, pérdida**: nota de A+ a F en cada prueba, asesor de Smart Queues con comparación antes/después y aviso de congestión en directo con la causa.
- **Cortes y alertas**: notificaciones de Windows por corte, conmutación, nueva IP pública o línea lenta. Opcional por webhook (ntfy, Discord, Home Assistant) con prueba de un clic.
- **Informes**: informe de tarifa según los criterios del regulador alemán, informe semanal, disponibilidad en %, mapa de calor por hora, volumen mensual con límite.
- **Temas**: UniFi (predeterminado), Silberpfeil metálico, Neon, Grafito, Claro, Alto contraste, Terminal, Hacker. Crea, importa y comparte los tuyos en el editor.
- **Más**: hasta 4 routers, acceso con clave API o cuenta de solo lectura, MQTT con descubrimiento de Home Assistant, endpoint Prometheus, chincheta, indicador en la barra de tareas, mini ventana, prueba DNS, tarjeta para compartir, ahorro de energía, actualizaciones automáticas, 11 idiomas, modo portátil, modo demo (`--demo`).

![Grandes consumidores desplegados](assets/screenshot-2.0-grossverbraucher.png)

![Tema Silberpfeil](assets/screenshot-2.0-silberpfeil.png)

![Asesor de bufferbloat](assets/screenshot-2.0-ratgeber.png)

## Configuración

1. En UniFi Network, en *Ajustes › Control Plane › Integraciones*, crea una **clave API**, o en *Administradores y usuarios* una cuenta **local** con el rol **Solo lectura** y sin 2FA.
2. Abre la app e introduce la IP del router (p. ej. `192.168.1.1`) y la clave o el usuario y la contraseña en *Ajustes › Conexión*.
3. Pulsa **Probar conexión** y luego **Guardar**.

La contraseña y la clave API se cifran con Windows DPAPI y solo se pueden leer en tu PC. La app no cambia nada en tu router.

## Privacidad

- Todas las mediciones se quedan en un archivo SQLite en tu PC. Sin cuenta, sin nube, sin telemetría.
- Solo salen a internet el ping al destino elegido y la comprobación de actualizaciones en GitHub (desactivable).
- Webhook, MQTT, Prometheus y prueba DNS solo funcionan si los activas.
- Las exportaciones de diagnóstico y de ajustes nunca contienen tu contraseña ni tu clave API.
- Las actualizaciones solo se descargan tras tu confirmación y se verifican con las sumas de comprobación.

## Traducciones

Cada idioma es un archivo JSON en [`wanmonitor/locales/`](wanmonitor/locales/). La clave es el texto original en alemán y el valor la traducción; mantén los marcadores como `{name}`. Si colocas tu propio archivo en la carpeta de datos de la app, en `locales/`, aparecerá en la lista de idiomas. Los idiomas nuevos son bienvenidos como pull request; `python -m pytest tests/test_i18n.py` comprueba que estén completos.

## Ejecutar desde el código

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m wanmonitor           # o: python app.py
python -m wanmonitor --demo    # datos de ejemplo, sin router
python -m pytest               # ejecutar las pruebas
```

EXE de la versión: `build_release.ps1`, MSI: `build_msi.ps1`. Una etiqueta git `v2.0.0` compila el EXE en GitHub Actions y lo publica con sumas de comprobación.

## Verificar la descarga

Compara la suma SHA256 de tu archivo con `SHA256SUMS.txt` de la versión:

```powershell
Get-FileHash .\udm-wan-speed-monitor-2.0.0.exe -Algorithm SHA256
```

## Proyecto hermano

[NightmareCatcher](https://github.com/maxxxxter/NightmareCatcher) investiga el lag en toda la red de casa, con agentes en varios PCs y un panel en el navegador. El Speed Monitor es la ventana siempre abierta; NightmareCatcher es la herramienta para encontrar la causa.

## Licencia

**GPL-3.0-or-later**, © [Radler Labs](https://radler-labs.de) (Maxxter). De la comunidad, para la comunidad: puedes usar, modificar, bifurcar y compartir la app libremente. Si distribuyes tu propia versión, debes publicar también su código bajo la GPL y citar al autor. Las versiones hasta la 1.x se publicaron bajo CC BY 4.0 y así siguen. No es un producto oficial de Ubiquiti.
