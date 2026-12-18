# Third-party notices / Drittanbieter-Hinweise

UDM WAN Speed Monitor is free software under the GNU General Public License v3.0 (see `LICENSE`).
Source code for every release: https://github.com/maxxxxter/udm-wan-speed-monitor (tag `v<version>`).

UDM WAN Speed Monitor ist freie Software unter der GPL-3.0 (siehe `LICENSE`). Den Quelltext jeder Version gibt es unter
https://github.com/maxxxxter/udm-wan-speed-monitor (Tag `v<Version>`).

The Windows builds (portable EXE, MSI, MSIX) are made with PyInstaller and contain the following third-party components.
Each remains under its own license. The full license texts ship with the app in the folder `licenses` (in this
repository: `packaging/licenses/`); the links are for reference.

| Component | Used for | License | License text |
|---|---|---|---|
| Python 3.12 (CPython runtime and standard library) | runtime | PSF License 2.0 | `Python-incorporated-software.txt`, `Python-LICENSE-windows-build.txt` |
| Tcl/Tk 8.6 (via tkinter) | user interface | Tcl/Tk License (BSD-style) | `Tcl-Tk-license.terms.txt` |
| OpenSSL 3 (libssl, libcrypto) | HTTPS to the router and GitHub | Apache License 2.0 | `Python-incorporated-software.txt` (OpenSSL) |
| SQLite | local history | Public domain | https://sqlite.org/copyright.html |
| libffi | ctypes | MIT | `Python-incorporated-software.txt` (libffi) |
| zlib | compression | zlib License | `Python-incorporated-software.txt` (zlib) |
| bzip2 | Python standard library | bzip2 License (BSD-style) | `Python-LICENSE-windows-build.txt` (bzip2) |
| XZ Utils / liblzma | Python standard library | 0BSD / public domain | https://tukaani.org/xz/ |
| Expat | Python standard library (XML) | MIT | `Python-incorporated-software.txt` (expat) |
| mpdecimal | Python standard library (decimal) | BSD-2-Clause | `Python-incorporated-software.txt` (libmpdec) |
| Pillow | icons, tray image | MIT-CMU (HPND) | `Pillow-LICENSE.txt` |
| Libraries bundled in Pillow wheels (libjpeg-turbo, libpng, libtiff, libwebp, OpenJPEG, FreeType, Little CMS, HarfBuzz, Brotli, libavif and its codecs, zstd, xz) | image formats in Pillow | various permissive licenses; FreeType under the FreeType License (FTL) | `Pillow-LICENSE.txt` (all bundled libraries) |
| pystray | tray icon | LGPL-3.0 | `pystray-COPYING.LGPL.txt`, `pystray-COPYING.txt` (GPL-3.0 text referenced by the LGPL) |
| six (pystray dependency) | compatibility | MIT | `six-LICENSE.txt` |
| Martian Mono font (Evil Martians) | font of the "Radler Labs" theme | SIL Open Font License 1.1 | `MartianMono-OFL.txt` |
| PyInstaller bootloader | starts the program | GPL-2.0-or-later with the PyInstaller bootloader exception | `PyInstaller-COPYING.txt` |
| Microsoft Visual C++ runtime (vcruntime140*.dll), Universal CRT | runtime | Microsoft redistributable license | `Python-LICENSE-windows-build.txt` (Microsoft redistributables) |

pystray (LGPL-3.0) is used unmodified as a separate module inside the PyInstaller archive. Its source is at
https://github.com/moses-palmer/pystray. To use a modified pystray, rebuild the app from this repository's source with
`build_release.ps1`; the complete source of every release is published under the GPL-3.0 at the address above.

UniFi is a trademark of Ubiquiti Inc. This app is not a product of Ubiquiti and is not affiliated with it.
UniFi ist eine Marke von Ubiquiti Inc. Diese App ist kein Produkt von Ubiquiti.
