# Third-party notices / Drittanbieter-Hinweise

UDM WAN Speed Monitor is free software under the GNU General Public License v3.0 (see `LICENSE`).
Source code for every release: https://github.com/maxxxxter/udm-wan-speed-monitor (tag `v<version>`).

UDM WAN Speed Monitor ist freie Software unter der GPL-3.0 (siehe `LICENSE`). Den Quelltext jeder Version gibt es unter
https://github.com/maxxxxter/udm-wan-speed-monitor (Tag `v<Version>`).

The Windows builds (portable EXE, MSI, MSIX) are made with PyInstaller and contain the following third-party components.
Each remains under its own license; the full license texts are at the linked addresses.

| Component | Used for | License | License text |
|---|---|---|---|
| Python 3.12 (CPython runtime and standard library) | runtime | PSF License 2.0 | https://docs.python.org/3/license.html |
| Tcl/Tk 8.6 (via tkinter) | user interface | Tcl/Tk License (BSD-style) | https://www.tcl.tk/software/tcltk/license.html |
| OpenSSL 3 (libssl, libcrypto) | HTTPS to the router and GitHub | Apache License 2.0 | https://www.openssl.org/source/license.html |
| SQLite | local history | Public domain | https://sqlite.org/copyright.html |
| libffi | ctypes | MIT | https://github.com/libffi/libffi/blob/master/LICENSE |
| zlib | compression | zlib License | https://zlib.net/zlib_license.html |
| bzip2 | Python standard library | bzip2 License (BSD-style) | https://sourceware.org/bzip2/ |
| XZ Utils / liblzma | Python standard library | 0BSD / public domain | https://tukaani.org/xz/ |
| Expat | Python standard library (XML) | MIT | https://github.com/libexpat/libexpat/blob/master/COPYING |
| mpdecimal | Python standard library (decimal) | BSD-2-Clause | https://www.bytereef.org/mpdecimal/ |
| Pillow | icons, tray image | MIT-CMU (HPND) | https://github.com/python-pillow/Pillow/blob/main/LICENSE |
| Libraries bundled in Pillow wheels (libjpeg-turbo, libpng, libtiff, libwebp, OpenJPEG, FreeType, Little CMS, HarfBuzz, Brotli, libavif and its codecs, zstd, xz) | image formats in Pillow | various permissive licenses; FreeType under the FreeType License (FTL) | listed in Pillow's `LICENSE` file (link above) |
| pystray | tray icon | LGPL-3.0 | https://github.com/moses-palmer/pystray/blob/master/COPYING.LGPL |
| six (pystray dependency) | compatibility | MIT | https://github.com/benjaminp/six/blob/main/LICENSE |
| Martian Mono font (Evil Martians) | font of the "Radler Labs" theme | SIL Open Font License 1.1 | `wanmonitor/fonts/OFL.txt` |
| PyInstaller bootloader | starts the program | GPL-2.0-or-later with the PyInstaller bootloader exception | https://github.com/pyinstaller/pyinstaller/blob/develop/COPYING.txt |
| Microsoft Visual C++ runtime (vcruntime140*.dll), Universal CRT | runtime | Microsoft redistributable license | https://learn.microsoft.com/cpp/windows/redistributing-visual-cpp-files |

pystray is used unmodified as a separate module inside the PyInstaller archive; its source is available at the address
above, and replacing it requires rebuilding from this repository's source (see `build_release.ps1`).

UniFi is a trademark of Ubiquiti Inc. This app is not a product of Ubiquiti and is not affiliated with it.
UniFi ist eine Marke von Ubiquiti Inc. Diese App ist kein Produkt von Ubiquiti.
