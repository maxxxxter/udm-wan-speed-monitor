"""unifi_core: gemeinsamer UniFi-Kern fuer UDM WAN Speed Monitor und NightmareCatcher.

Ohne Oberflaeche und ohne Fremdpakete (nur Standardbibliothek), damit beide Projekte ihn einbinden koennen.
"""
from .model import Snapshot, WanReading
from .parser import parse
from .client import UdmClient, UdmError, UdmAuthError, CertificateMismatch

__all__ = ['Snapshot', 'WanReading', 'parse', 'UdmClient', 'UdmError', 'UdmAuthError', 'CertificateMismatch']  # noqa: RUF022 - bewusste Reihenfolge
__version__ = '1.0.0'
