from __future__ import annotations

import os
import subprocess  # Local launchers use argument arrays.  # nosec B404
import sys
from pathlib import Path
from unittest.mock import Mock, patch

import cv2
import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "Src"))

import bot_core
import gui
from adb_backend import AdbError


@pytest.fixture
def fake_android(tmp_path, monkeypatch):
    if not sys.platform.startswith("linux"):
        pytest.skip("This fixture provides a Linux adb executable.")

    serial = "127.0.0.1:5555"
    adb = tmp_path / "Android SDK" / "adb"
    adb.parent.mkdir()
    adb.write_text(
        "#!/bin/sh\n"
        'printf "%s\\n" "$*" >> calls.log\n'
        'case "$*" in\n'
        '  devices) printf "List of devices attached\\n"; '
        '[ ! -f online ] || printf "127.0.0.1:5555\\tdevice\\n";;\n'
        '  "connect 127.0.0.1:5555") touch online; echo "connected to 127.0.0.1:5555";;\n'
        '  "-s 127.0.0.1:5555 shell monkey -p com.my.defense 1") echo "Events injected: 1";;\n'
        '  "-s 127.0.0.1:5555 exec-out screencap -p") cat fixture.png;;\n'
        '  *) exit 2;;\n'
        "esac\n",
        encoding="utf-8",
    )
    adb.chmod(0o755)
    monkeypatch.setenv("ADB_PATH", str(adb))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(bot_core.time, "sleep", lambda _: None)
    return serial


def test_explicit_tcp_device_connects_and_refreshes_cached_frame(fake_android, tmp_path):
    pixels = np.full((12, 8, 3), 100, np.uint8)
    assert cv2.imwrite("fixture.png", pixels)
    (tmp_path / "bot_feed_5555.png").write_bytes(b"old broken file")

    bot = bot_core.Bot(device=fake_android)

    np.testing.assert_array_equal(bot.screenRGB, pixels)
    assert Path("bot_feed_5555.png").read_bytes() == Path("fixture.png").read_bytes()
    assert "connect 127.0.0.1:5555" in Path("calls.log").read_text()


@pytest.mark.parametrize("capture", [b"", b"not a PNG", b"\x89PNG\r\n\x1a\n"])
def test_failed_capture_does_not_replace_previous_frame(fake_android, tmp_path, capture):
    Path("fixture.png").write_bytes(capture)
    cached = tmp_path / "bot_feed_5555.png"
    cached.write_bytes(b"previous frame")

    with pytest.raises(AdbError, match="screencap"):
        bot_core.Bot(device=fake_android)

    assert cached.read_bytes() == b"previous frame"


def test_failed_gui_start_resets_running_state():
    app = gui.RR_bot.__new__(gui.RR_bot)
    app.running = True
    app.bot_instance = None
    app.logger = Mock()

    with patch.object(app, "start_bot", side_effect=AdbError("No online Android device")):
        app.run_bot()

    assert app.running is False
    assert app.bot_instance is None
    assert "No online Android device" in str(app.logger.error.call_args)


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Linux shell launcher")
def test_launcher_reports_missing_display(tmp_path):
    env = {key: value for key, value in os.environ.items() if key != "DISPLAY"}
    result = subprocess.run(  # Fixed local verification command.  # nosec B603,B607
        [sys.executable, str(ROOT / "Src" / "gui.py"), "--smoke-test"],
        cwd=tmp_path, env=env, capture_output=True, text=True, timeout=20,
    )
    assert result.returncode == 1
    assert "X11 or XWayland" in result.stderr
    assert "Traceback" not in result.stderr
