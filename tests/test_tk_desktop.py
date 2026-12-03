"""A display is required for these assertions. Linux CI supplies Xvfb."""
import os
import sys
import tkinter

import pytest

import gui


@pytest.mark.skipif(sys.platform.startswith("linux") and not os.getenv("DISPLAY"),
                    reason="Desktop test requires DISPLAY; use xvfb-run on Linux.")
def test_real_tk_window_and_defaults(tmp_path, monkeypatch):
    cfg = tmp_path / "config.ini"
    cfg.write_text("[bot]\nfloor = 5\npve = True\nmana_level = 1,3\n", encoding="utf-8")
    monkeypatch.setattr(gui, "CONFIG_PATH", cfg)
    created = []
    create_base = gui.create_base

    def checked_base():
        root = create_base()
        created.append(root.title())
        assert len(root.winfo_children()) == 4
        return root

    monkeypatch.setattr(gui, "create_base", checked_base)
    app = gui.RR_bot(smoke_test=True)
    assert created == ["RR bot"]
    assert app.bot_instance is None
    with pytest.raises(tkinter.TclError):
        app.root.winfo_exists()
