from configparser import ConfigParser
from pathlib import Path
from queue import Queue
from unittest.mock import Mock, call

import pytest

import gui


@pytest.fixture
def desktop_double(monkeypatch, tmp_path):
    """Provide widget doubles; the separate Tk test opens a real window."""
    root = Mock()
    frames = [Mock() for _ in range(4)]
    root.winfo_children.return_value = frames
    widgets = {}
    for typ in ("Label", "Button", "Checkbutton", "Entry", "Text", "IntVar", "Frame"):
        def make(*args, _typ=typ, **kwargs):
            widget = Mock(**{"get.return_value": kwargs.get("value", "")})
            widgets.setdefault(_typ, []).append((widget, kwargs))
            return widget

        monkeypatch.setattr(gui, typ, make)
    cfg = tmp_path / "config.ini"
    cfg.write_text("[bot]\nfloor = 5\npve = True\nmana_level = 1,3\n", encoding="utf-8")
    monkeypatch.setattr(gui, "CONFIG_PATH", cfg)
    monkeypatch.setattr(gui, "Tk", Mock(return_value=root))
    monkeypatch.setattr(gui.bot_logger, "create_log_feed", Mock())
    return root, widgets


def test_desktop_wires_start_stop_close_and_saved_options(desktop_double):
    root, widgets = desktop_double
    app = gui.RR_bot(smoke_test=True)
    root.title.assert_called_once_with("RR bot")
    root.mainloop.assert_called_once()
    assert root.protocol.call_args == call("WM_DELETE_WINDOW", app.close)
    assert call(150, app.close) in root.after.call_args_list
    assert [button["text"] for _, button in widgets["Button"]] == ["Start Bot", "Stop Bot", "Quit Floor"]
    assert [var.get() for var in app.mana_vars] == [1, 0, 1, 0, 0]
    assert app.pve_var.get() == 1
    app.floor.insert.assert_called_once_with(0, "5")
    assert app.bot_instance is None


def test_desktop_keeps_working_if_platform_rejects_icon(desktop_double):
    root, _ = desktop_double
    root.iconbitmap.side_effect = gui.TclError("icon unavailable")
    gui.RR_bot(smoke_test=True)
    root.mainloop.assert_called_once()


def test_main_handles_tk_failure_and_preserves_return_code(monkeypatch, capsys):
    monkeypatch.chdir(Path(gui.__file__).resolve().parents[1])
    monkeypatch.setattr(gui.sys, "argv", ["gui.py", "--smoke-test"])
    app = Mock()
    monkeypatch.setattr(gui, "RR_bot", app)
    assert gui.main() == 0
    app.assert_called_once_with(smoke_test=True)
    app.side_effect = gui.TclError("display not ready")
    assert gui.main() == 1
    assert "Cannot open the RushBot GUI: display not ready" in capsys.readouterr().err


def test_app_relays_abort_and_final_worker_state(monkeypatch, tmp_path):
    app = gui.RR_bot.__new__(gui.RR_bot)
    app.logger, app.config = Mock(), ConfigParser()
    app.config.read_dict({"bot": {"units": "known, unknown"}})
    app.updates = Queue(maxsize=1)
    app.updates.put(("stale",))
    app.stop_flag = False
    app.running = True
    message = tmp_path / "greeting"
    message.write_text("ready", encoding="utf-8")
    monkeypatch.setattr(gui, "STARTUP_MESSAGE_PATH", message)
    monkeypatch.setattr(gui.bot_handler, "select_units", Mock(return_value=False))
    bot = Mock(combat_step=1, combat=2, output="fighting", grid_df=None,
               unit_series="units", merge_series="merges", info="ok")
    monkeypatch.setattr(gui.bot_handler, "start_bot_class", Mock(return_value=bot))
    monkeypatch.setattr(gui.bot_handler, "bot_loop", Mock(side_effect=RuntimeError("USB disconnected")))

    class Worker:
        def __init__(self, target, daemon):
            self.target = target
            self.states = iter((True, False))

        def start(self):
            self.target()

        def is_alive(self):
            return next(self.states)

    monkeypatch.setattr(gui.threading, "Thread", Worker)
    app.run_bot()
    assert app.updates.get_nowait() == (1, 2, "fighting", None, "units", "merges", "ok")
    assert app.bot_instance is None and not app.running
    assert "USB disconnected" in str(app.logger.mock_calls)
    assert "Invalid units" in str(app.logger.mock_calls)
    gui.bot_handler.select_units.assert_called_once_with(["known.png", "unknown.png"])

    app.leave_game()
    assert "Bot has not been started" in str(app.logger.mock_calls)
