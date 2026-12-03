from unittest.mock import MagicMock, Mock, call

import pytest

import port_scan as scan

_original_is_open = scan._is_open


@pytest.fixture(autouse=True)
def offline_discovery(monkeypatch):
    for key in ("RUSHBOT_DEVICE", "ANDROID_SERIAL", "RUSHBOT_SCAN_PORT_RANGE", "RUSHBOT_ADB_HOST"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(scan, "find_adb", Mock(return_value="/sdk/adb"))
    monkeypatch.setattr(scan, "run_adb", Mock())
    monkeypatch.setattr(scan, "list_devices", Mock(return_value=[]))
    monkeypatch.setattr(scan, "connect", Mock(return_value=False))
    monkeypatch.setattr(scan, "_is_open", Mock(return_value=False))


def test_explicit_target_wins_without_probing_other_devices(monkeypatch):
    monkeypatch.setenv("RUSHBOT_DEVICE", "selected")
    monkeypatch.setenv("ANDROID_SERIAL", "other")
    scan.list_devices.return_value = ["other", "selected"]
    assert scan.get_device() == "selected"
    scan.run_adb.assert_called_once_with(["start-server"], timeout=15)
    scan._is_open.assert_not_called()


def test_explicit_offline_target_does_not_fall_back(monkeypatch):
    monkeypatch.setenv("ANDROID_SERIAL", "explicit")
    scan.list_devices.return_value = ["other"]
    with pytest.raises(RuntimeError, match="'explicit' is not online"):
        scan.get_device()
    scan._is_open.assert_not_called()


def test_requested_tcp_target_becomes_available_after_connect():
    scan.list_devices.side_effect = [[], ["127.0.0.1:5555"]]
    scan.connect.return_value = True
    assert scan._connect_requested_device("127.0.0.1:5555") == "127.0.0.1:5555"


def test_prefers_first_sorted_online_device(capsys):
    scan.list_devices.return_value = ["usb-Z", "usb-A"]
    assert scan.get_device() == "usb-A"
    assert "Multiple devices are online" in capsys.readouterr().out


def test_common_local_emulator_ports(monkeypatch):
    scan._is_open.side_effect = lambda ip, port: ip == "127.0.0.1" and port == 5555
    scan.list_devices.side_effect = [[], ["emulator-5554"]]
    assert scan.get_device() == "emulator-5554"
    scan.connect.assert_called_once_with("127.0.0.1:5555")


@pytest.mark.parametrize("value", ["not-a-range", "70000-70001", "0-2", "5555-5555", "5556-5555"])
def test_invalid_ranges_fail_before_extended_discovery(monkeypatch, value):
    monkeypatch.setenv("RUSHBOT_SCAN_PORT_RANGE", value)
    sweep = Mock()
    monkeypatch.setattr(scan, "scan_ports", sweep)
    with pytest.raises(ValueError, match="RUSHBOT_SCAN_PORT_RANGE"):
        scan.get_device()
    sweep.assert_not_called()


def test_extended_discovery_uses_range_and_reports_error(monkeypatch):
    monkeypatch.setenv("RUSHBOT_SCAN_PORT_RANGE", "5555-5557")
    monkeypatch.setattr(scan, "COMMON_EMULATOR_PORTS", ())
    scan._is_open.side_effect = [True, False]
    scan.list_devices.side_effect = [[], [], ["emulator"]]
    assert scan.get_device() == "emulator"
    scan.connect.assert_called_once_with("127.0.0.1:5555")

    scan.list_devices.side_effect = None
    scan._is_open.side_effect = None
    monkeypatch.setattr(scan, "scan_ports", Mock(side_effect=scan.AdbError("device asleep")))
    with pytest.raises(RuntimeError, match="ADB device discovery failed: device asleep"):
        scan.get_device()


def test_legacy_batch_and_socket_errors(monkeypatch):
    scan._is_open.side_effect = [False, True, True]
    scan.connect.side_effect = [False, True]
    found = {}
    assert scan.connect_port("127.0.0.1", 5555, 3, found)
    assert found == {5556: "open", 5557: "open"}
    assert scan.connect.call_args_list == [call("127.0.0.1:5556"), call("127.0.0.1:5557")]


def test_network_probe_handles_open_and_refused_without_real_socket(monkeypatch):
    # Reload just the original function, temporarily bypassing the autouse double.
    real_open = _original_is_open
    socket = MagicMock()
    monkeypatch.setattr(scan.socket, "create_connection", socket)
    assert real_open("127.0.0.1", 5555)
    socket.assert_called_once_with(("127.0.0.1", 5555), timeout=0.05)
    socket.side_effect = ConnectionRefusedError
    assert not real_open("127.0.0.1", 5555)
