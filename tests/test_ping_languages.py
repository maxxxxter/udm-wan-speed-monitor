"""Ping-Auswertung in allen Sprachen von Windows und Stromsparmodus (Codex-Funde B4 und B3)."""
from __future__ import annotations

import pytest

from wanmonitor.extras import loss_alert_due, quality_minute_ok
from wanmonitor.quality import Pinger, Quality, UnreadablePing, parse_rtt

REPLIES = {
    'de': ('Antwort von 1.1.1.1: Bytes=32 Zeit=12ms TTL=57', 12.0),
    'en': ('Reply from 1.1.1.1: bytes=32 time=12ms TTL=57', 12.0),
    'en<1': ('Reply from 192.168.1.1: bytes=32 time<1ms TTL=64', 1.0),
    'fr': ('Réponse de 1.1.1.1 : octets=32 temps=12 ms TTL=57', 12.0),
    'es': ('Respuesta desde 1.1.1.1: bytes=32 tiempo=12ms TTL=57', 12.0),
    'it': ('Risposta da 1.1.1.1: byte=32 durata=12ms TTL=57', 12.0),
    'pl': ('Odpowiedź z 1.1.1.1: bajtów=32 czas=12ms TTL=57', 12.0),
    'nl': ('Antwoord van 1.1.1.1: bytes=32 tijd=12ms TTL=57', 12.0),
    'pt': ('Resposta de 1.1.1.1: bytes=32 tempo=12ms TTL=57', 12.0),
    'ja': ('1.1.1.1 からの応答: バイト数 =32 時間 =12ms TTL=57', 12.0),
    'zh': ('来自 1.1.1.1 的回复: 字节=32 时间=12ms TTL=57', 12.0),
    'zh-Hant': ('回覆自 1.1.1.1: 位元組=32 時間=12ms TTL=57', 12.0),
    'ko': ('1.1.1.1의 응답: 바이트=32 시간=12ms TTL=57', 12.0),
    'ru': ('Ответ от 1.1.1.1: число байт=32 время=12мс TTL=57', 12.0),
    'tr': ('1.1.1.1 cevabı: bayt=32 süre=12ms TTL=57', 12.0),
    'linux': ('64 bytes from 1.1.1.1: icmp_seq=1 ttl=57 time=12.3 ms', 12.3),
    'ipv6': ('Antwort von 2606:4700:4700::1111: Zeit=9ms', 9.0),   # IPv6-Antworten haben kein TTL
    'ipv6-fr': ('Réponse de 2606:4700:4700::1111 : temps=9 ms', 9.0),
}


@pytest.mark.parametrize('lang', list(REPLIES))
def test_rtt_read_in_every_language(lang):
    line, expected = REPLIES[lang]
    text = f'\r\nPing wird ausgeführt für 1.1.1.1 mit 32 Bytes Daten:\r\n{line}\r\n\r\nPing-Statistik für 1.1.1.1:\r\n'
    assert parse_rtt(text) == expected


def test_loss_lines_are_loss_in_any_language():
    for text in ('Zeitüberschreitung der Anforderung.', 'Request timed out.', 'Délai d’attente de la demande dépassé.',
                 'Antwort von 192.168.1.1: Zielhost nicht erreichbar.', 'Reply from 192.168.1.1: Destination host unreachable.'):
        assert parse_rtt(text) is None


def test_unknown_format_switches_to_tcp_instead_of_counting_loss(monkeypatch):
    with pytest.raises(UnreadablePing):
        parse_rtt('Svar från 1.1.1.1: byte=32 tid=12 millisek TTL=57')
    import wanmonitor.quality as quality
    pinger = Pinger('1.1.1.1', interval=0.01)

    def unreadable(target, timeout=1.0):
        raise UnreadablePing('x')

    def tcp(target, timeout=1.0, port=443):
        pinger._stop.set()   # nach der ersten Ersatzmessung aufhoeren
        return 15.0

    monkeypatch.setattr(quality, 'tcp_ping', tcp)
    pinger._probe = unreadable
    pinger._run()
    assert pinger.recent()[-1][1] == 15.0 and pinger._probe is tcp


def test_minute_values_in_power_saver():
    assert quality_minute_ok(55, 1.0) and not quality_minute_ok(20, 1.0)
    assert quality_minute_ok(12, 5.0) and quality_minute_ok(6, 5.0) and not quality_minute_ok(5, 5.0)


def test_loss_alert_needs_two_lost_pings():
    one_of_12 = Quality(12, 100 / 12, 20.0, 1.0, 30.0)
    two_of_12 = Quality(12, 200 / 12, 20.0, 1.0, 30.0)
    assert not loss_alert_due(one_of_12, 5.0, 2.0)
    assert loss_alert_due(two_of_12, 5.0, 2.0)
    assert not loss_alert_due(Quality(60, 1.0, 20.0, 1.0, 30.0), 1.0, 2.0)   # unter der Schwelle
    assert loss_alert_due(Quality(60, 5.0, 20.0, 1.0, 30.0), 1.0, 2.0)


@pytest.mark.skipif(__import__('sys').platform != 'win32', reason='nur unter Windows: echtes ping.exe')
def test_real_windows_ping_to_localhost():
    from wanmonitor.quality import icmp_ping
    assert icmp_ping('127.0.0.1') is not None
