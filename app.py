"""Startskript (kompatibel zu Version 1.x): startet das Paket ``wanmonitor``.

python app.py               normal
pythonw app.py              ohne Konsolenfenster
python app.py --demo        Beispieldaten ohne Router
python app.py --minimized   im Infobereich starten
"""
import sys

from wanmonitor.__main__ import main

if __name__ == '__main__':
    main(sys.argv[1:])
