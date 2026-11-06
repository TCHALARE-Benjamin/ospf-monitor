from pathlib import Path

import pytest

from ospf_monitor.__main__ import run_check
from ospf_monitor.checker import check_device
from ospf_monitor.collector import CollectionError, parse_ospf_neighbors

FIX = Path(__file__).parent / "fixtures"
EXPECTED_R1 = ["2.2.2.2", "3.3.3.3"]


def load(name: str) -> list[dict]:
    return parse_ospf_neighbors((FIX / name).read_text())


# ---------- parsing ----------
def test_parse_healthy_output_gives_structured_data():
    nbrs = load("ospf_healthy.txt")
    assert [n["neighbor_id"] for n in nbrs] == ["2.2.2.2", "3.3.3.3"]
    assert nbrs[0]["interface"] == "GigabitEthernet0/1"


def test_empty_output_means_no_neighbors():
    assert parse_ospf_neighbors("") == []


def test_cli_error_is_not_mistaken_for_zero_neighbors():
    with pytest.raises(CollectionError) as exc:
        parse_ospf_neighbors("% Invalid input detected at '^' marker.")
    assert exc.value.kind == "bad_output"


# ---------- checking ----------
def test_healthy_network_raises_no_alerts():
    assert check_device("R1", load("ospf_healthy.txt"), EXPECTED_R1) == []


def test_missing_neighbor_is_critical():
    alerts = check_device("R1", load("ospf_one_missing.txt"), EXPECTED_R1)
    assert [(a.severity, a.kind, a.subject) for a in alerts] == [
        ("CRITICAL", "neighbor_missing", "2.2.2.2")]


def test_stuck_adjacency_is_warning():
    alerts = check_device("R1", load("ospf_exstart.txt"), EXPECTED_R1)
    assert [(a.severity, a.kind) for a in alerts] == [("WARNING", "neighbor_not_full")]


def test_unexpected_neighbor_is_flagged():
    alerts = check_device("R1", load("ospf_healthy.txt"), ["2.2.2.2"])
    assert [(a.kind, a.subject) for a in alerts] == [("unexpected_neighbor", "3.3.3.3")]


# ---------- orchestration with a fake network ----------
def test_unreachable_device_gets_its_own_alert_and_others_still_checked():
    devices = [{"name": "R1", "host": "x"}, {"name": "R2", "host": "y"}]
    expected = {"R1": EXPECTED_R1, "R2": ["1.1.1.1", "3.3.3.3"]}

    def fake_collect(dev):
        if dev["name"] == "R1":
            raise CollectionError("unreachable", "timed out")
        return parse_ospf_neighbors((FIX / "ospf_healthy.txt").read_text())

    snapshot, alerts = run_check(devices, expected, fake_collect)
    assert snapshot["devices"]["R1"]["status"] == "unreachable"
    kinds = {(a.device, a.kind) for a in alerts}
    assert ("R1", "unreachable") in kinds
    assert ("R2", "neighbor_missing") in kinds      # R2 was still checked


# ---------- connection failure classification (no real network) ----------
def test_open_port_but_failed_handshake_is_ssh_failed_not_unreachable(monkeypatch):
    from netmiko.exceptions import NetmikoTimeoutException
    from ospf_monitor import collector

    def boom(**kwargs):
        raise NetmikoTimeoutException("\n\nTCP connection to device failed.\n")

    monkeypatch.setattr(collector, "ConnectHandler", boom)
    monkeypatch.setattr(collector, "tcp_port_open", lambda host, port, timeout=3.0: True)
    with pytest.raises(CollectionError) as exc:
        collector.collect_ospf_neighbors({"host": "10.0.0.1"}, "u", "p")
    assert exc.value.kind == "ssh_failed"


def test_closed_port_is_unreachable_with_non_empty_message(monkeypatch):
    from netmiko.exceptions import NetmikoTimeoutException
    from ospf_monitor import collector

    def boom(**kwargs):
        raise NetmikoTimeoutException("\n\nTCP connection to device failed.\n")

    monkeypatch.setattr(collector, "ConnectHandler", boom)
    monkeypatch.setattr(collector, "tcp_port_open", lambda host, port, timeout=3.0: False)
    with pytest.raises(CollectionError) as exc:
        collector.collect_ospf_neighbors({"host": "10.0.0.1"}, "u", "p")
    assert exc.value.kind == "unreachable"
    assert exc.value.detail.strip() != ""
