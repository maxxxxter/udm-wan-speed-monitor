from conftest import load

from unifi_core.parser import parse, parse_heuristic, to_bps


def test_structured_three_wans():
    snap = parse(load('udm_pro_max_device.json'), load('udm_health.json'), now=100.0)
    assert snap is not None and snap.gateway == 'UDM Pro Max'
    assert [r.index for r in snap.readings] == [1, 2, 3]          # wan4 ist deaktiviert
    wan1, wan2, wan3 = snap.readings
    assert wan1.down_bps == 850_000_000 and wan1.up_bps == 150_000_000
    assert wan1.active is True and wan2.active is False
    assert wan1.online is True and wan3.online is False
    assert wan1.latency_ms == 9 and wan2.latency_ms == 21
    assert wan1.isp == 'Glasfaser AG' and wan2.isp == 'Kabel GmbH'
    assert snap.active_index == 1


def test_failover_detected_by_comment():
    device = load('udm_pro_max_device.json')
    device['data'][1]['uplink'] = {'name': 'eth9', 'comment': 'WAN2'}
    snap = parse(device, {})
    assert snap.active_index == 2


def test_active_wan_without_rates_uses_uplink():
    device = load('udm_pro_max_device.json')
    gateway = device['data'][1]
    del gateway['wan1']['rx_bytes-r'], gateway['wan1']['tx_bytes-r']
    snap = parse(device, {})
    assert snap.get(1).down_bps == 850_000_000


def test_heuristic_fallback_for_unknown_structure():
    snap = parse(load('legacy_nested.json'), {})
    assert [r.index for r in snap.readings] == [1, 2]
    assert snap.get(1).down_bps == 50_000_000 and snap.get(1).latency_ms == 12.5
    assert snap.get(2).down_bps == 2_000_000


def test_health_only():
    snap = parse({'data': []}, load('udm_health.json'))
    assert snap.get(1).down_bps == 850_000_000


def test_nothing_found():
    assert parse({'data': []}, {'data': []}) is None
    assert parse_heuristic({}, None) is None


def test_units():
    assert to_bps(1000, 'rx_bytes-r') == 8000
    assert to_bps(5, 'speed_mbps') == 5_000_000
    assert to_bps('x', 'rx_rate') is None
    assert to_bps(True, 'rx_rate') is None
    assert to_bps(10, 'rx_bytes') is None


def test_uplink_zero_is_a_value_not_missing():
    """Audit 34: eine gemeldete 0 im Uplink darf nicht durch den Health-Wert ersetzt werden."""
    device = load('udm_pro_max_device.json')
    gateway = device['data'][1]
    for key in ('rx_bytes-r', 'tx_bytes-r', 'latency'):
        del gateway['wan1'][key]
    gateway['uplink'].update({'rx_bytes-r': 0, 'tx_bytes-r': 0, 'latency': 0})
    del gateway['uptime_stats']   # Latenz sonst schon aus der Uptime-Statistik
    health = load('udm_health.json')
    del health['data'][1]['uptime_stats']
    wan1 = parse(device, health).get(1)
    assert wan1.down_bps == 0 and wan1.up_bps == 0
    assert wan1.latency_ms == 0


def test_uplink_missing_falls_back_to_health():
    device = load('udm_pro_max_device.json')
    gateway = device['data'][1]
    for key in ('rx_bytes-r', 'tx_bytes-r', 'latency'):
        del gateway['wan1'][key]
        del gateway['uplink'][key]
    wan1 = parse(device, load('udm_health.json')).get(1)
    assert wan1.down_bps == 850_000_000 and wan1.latency_ms == 9
