from __future__ import annotations

import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "Src"))

from adb_backend import find_adb, parse_devices


def test_parse_devices_filters_daemon_output():
    output = """List of devices attached
* daemon started successfully
emulator-5554\tdevice
192.168.1.10:5555\toffline
ABC123\tunauthorized
"""
    assert parse_devices(output) == [
        ("emulator-5554", "device"),
        ("192.168.1.10:5555", "offline"),
        ("ABC123", "unauthorized"),
    ]


def test_find_adb_prefers_explicit_path(tmp_path, monkeypatch):
    adb_name = "adb.exe" if os.name == "nt" else "adb"
    adb = tmp_path / adb_name
    adb.write_text("", encoding="utf-8")
    adb.chmod(0o755)
    monkeypatch.setenv("ADB_PATH", str(adb))
    assert Path(find_adb()) == adb.resolve()


def test_discovers_sdk_adb_after_missing_override(tmp_path, monkeypatch):
    import adb_backend as adb
    sdk = tmp_path / "Android SDK"
    executable = sdk / "platform-tools" / ("adb.exe" if os.name == "nt" else "adb")
    executable.parent.mkdir(parents=True)
    executable.touch(mode=0o755)
    monkeypatch.setattr(adb, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(adb.shutil, "which", lambda _: None)
    monkeypatch.setenv("ANDROID_SDK_ROOT", str(sdk))
    monkeypatch.setenv("ADB_PATH", str(tmp_path / "does not exist"))
    monkeypatch.delenv("ADB", raising=False)
    assert adb.find_adb() == str(executable.resolve())


def test_reports_missing_executable_and_optional_mirror(monkeypatch):
    import pytest
    import adb_backend as adb
    monkeypatch.setattr(adb, "_resolve_candidate", lambda _: None)
    with pytest.raises(FileNotFoundError, match="Android SDK Platform Tools"):
        adb.find_adb()
    assert adb.find_scrcpy() is None


def test_exec_out_preserves_bytes_and_argument_boundaries(monkeypatch):
    import subprocess
    from unittest.mock import Mock
    import adb_backend as adb
    monkeypatch.setattr(adb, "find_adb", lambda: "/Android SDK/adb")
    fake = Mock(return_value=subprocess.CompletedProcess([], 0, b"\x00\xff", b""))
    monkeypatch.setattr(adb.subprocess, "run", fake)
    assert adb.AdbDevice("test serial").screencap() == b"\x00\xff"
    fake.assert_called_once_with(
        ["/Android SDK/adb", "-s", "test serial", "exec-out", "screencap", "-p"],
        capture_output=True, timeout=15, text=False, check=False,
    )


def test_handles_transport_errors(monkeypatch):
    import subprocess
    import pytest
    from unittest.mock import Mock
    import adb_backend as adb
    monkeypatch.setattr(adb, "find_adb", lambda: "adb")
    for exc in (OSError("cannot start adb"), subprocess.TimeoutExpired("adb", 1)):
        monkeypatch.setattr(adb.subprocess, "run", Mock(side_effect=exc))
        with pytest.raises(adb.AdbError, match="Failed to execute adb"):
            adb.run_adb(["devices"], timeout=1)
    for stdout, stderr, text in (("", "offline", True), ("offline", "", True), (b"\xff", b"", False), ("", "", True)):
        monkeypatch.setattr(adb.subprocess, "run", Mock(return_value=subprocess.CompletedProcess([], 7, stdout, stderr)))
        assert adb.run_adb(["devices"], text=text, check=False).returncode == 7
        with pytest.raises(adb.AdbError, match=r"adb command failed \(7\)"):
            adb.run_adb(["devices"], text=text)


def test_device_filter_transport_and_input(monkeypatch):
    import subprocess
    from unittest.mock import Mock, call
    import adb_backend as adb
    fake = Mock(return_value=subprocess.CompletedProcess([], 0, "List of devices attached\nUSB device\none offline\n", ""))
    monkeypatch.setattr(adb, "run_adb", fake)
    assert adb.list_devices() == ["USB"]
    assert adb.list_devices(online_only=False) == ["USB", "one"]
    assert adb.connect("USB")
    assert not adb.connect("offline")
    assert [device.serial for device in adb.AdbClient().devices()] == ["USB"]
    assert call(["start-server"], timeout=15) in fake.call_args_list
    fake.reset_mock()
    device = adb.AdbDevice("USB")
    device.input_tap(4.5, 6)
    device.input_swipe(1, 2, 9.5, 10, 250)
    device.input_keyevent(4)
    assert [c.args[0][1] for c in fake.call_args_list] == [
        "input tap 4 6", "input swipe 1 2 9 10 250", "input keyevent 4"
    ]
    assert all(c.kwargs["serial"] == "USB" for c in fake.call_args_list)


def test_tcp_connect_checks_result(monkeypatch):
    import subprocess
    from unittest.mock import Mock
    import adb_backend as adb
    for status, response, online in (
        (0, "connected to 127.0.0.1:5555", True),
        (0, "already connected to 127.0.0.1:5555", True),
        (0, "cannot connect", False),
        (1, "failed to connect", False),
    ):
        monkeypatch.setattr(adb, "run_adb", Mock(return_value=subprocess.CompletedProcess([], status, response, "")))
        assert adb.connect("127.0.0.1:5555") is online
