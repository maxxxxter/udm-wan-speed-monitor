"""unifi_core: gemeinsamer UniFi-Kern fuer UDM WAN Speed Monitor und NightmareCatcher.

Ohne Oberflaeche und ohne Fremdpakete (nur Standardbibliothek), damit beide Projekte ihn einbinden koennen.
"""
from .model import Snapshot, WanReading
from .parser import parse
from .client import UdmClient, UdmError, UdmAuthError, CertificateMismatch

__all__ = ['CertificateMismatch', 'Snapshot', 'UdmAuthError', 'UdmClient', 'UdmError', 'WanReading', 'parse']
__version__ = '1.0.0'
