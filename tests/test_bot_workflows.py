from configparser import ConfigParser
from queue import Queue
from threading import Event
from unittest.mock import Mock, call

import cv2
import numpy as np
import pandas as pd
import pytest

import bot_core as core
import bot_handler as handler
import bot_logger
import bot_perception as vision
import gui


@pytest.fixture
def bot(monkeypatch):
    monkeypatch.setattr(core.time, "sleep", lambda _: None)
    value = core.Bot.__new__(core.Bot)
    value.logger = Mock()
    value.bot_stop = False
    value.adb_device = Mock()
    value.get_current_icons = Mock()
    value.click_button = Mock()
    value.key_input = Mock()
    value.play_dungeon = Mock()
    return value


def buttons(*icons):
    return pd.DataFrame({
        "icon": list(icons),
        "pos [X,Y]": [(20 + i, 40 + i) for i in range(len(icons))],
    })


@pytest.mark.parametrize(("icons", "start", "pve", "state", "target"), [
    (("fighting.png",), True, False, "fighting", None),
    (("friend_menu.png",), False, True, "friend_menu", (100, 600)),
    (("home_screen.png", "battle_icon.png"), False, True, "home", None),
    (("home_screen.png", "battle_icon.png"), True, True, "home", (640, 1259)),
    (("home_screen.png", "battle_icon.png"), True, False, "home", (140, 1259)),
    (("fighting.png", "0cont_button.png"), True, True, "menu", (21, 41)),
    ((), True, True, "lost", None),
])
def test_screen_transitions(bot, icons, start, pve, state, target):
    snapshot = buttons(*icons)
    bot.get_current_icons.return_value = snapshot
    result, actual_state = bot.battle_screen(start=start, pve=pve, floor=8)
    assert result is snapshot
    assert actual_state == state
    if target is None:
        bot.click_button.assert_not_called()
    else:
        assert tuple(bot.click_button.call_args.args[0]) == target
    if state == "lost":
        bot.key_input.assert_called_once_with(4)
    if state == "home" and pve and start:
        bot.play_dungeon.assert_called_once_with(floor=8)
    else:
        bot.play_dungeon.assert_not_called()


@pytest.mark.parametrize(("floor", "chapter", "offset"), [
    (3, "chapter_2.png", (30, -460)),
    (4, "chapter_2.png", (30, 485)),
    (5, "chapter_2.png", (30, 885)),
])
def test_dungeon_navigation_offline(bot, floor, chapter, offset):
    bot.get_current_icons.side_effect = [
        buttons("dungeon_page.png"), buttons(chapter), buttons("fighting.png"),
    ]
    bot.swipe = Mock()
    bot.click = Mock()
    core.Bot.play_dungeon(bot, floor)
    positions = [tuple(c.args[0]) for c in bot.click_button.call_args_list]
    assert (20 + offset[0], 40 + offset[1]) in positions
    assert positions[-1] == (500, 600)
    assert bot.swipe.call_count == 14


def test_dungeon_cannot_start_from_another_screen(bot):
    bot.get_current_icons.return_value = buttons("home_screen.png")
    core.Bot.play_dungeon(bot, 5)
    bot.click_button.assert_not_called()


def test_input_path_preserves_grid_geometry(bot):
    boxes, size = core.get_grid()
    assert boxes.shape == (3, 5, 2)
    assert size == (120, 120)
    bot.swipe((0, 0), (2, 4))
    bot.adb_device.input_swipe.assert_called_once_with(213, 1005, 693, 1245, 300)


def test_combat_loop_publishes_last_state_and_stops(monkeypatch):
    monkeypatch.setattr(handler.time, "sleep", lambda _: None)
    config = ConfigParser()
    config.read_dict({"bot": {"mana_level": "1,3", "dps_unit": "demon_hunter"}})
    fighter = Mock()
    fighter.config = config
    fighter.bot_stop = False
    grid = pd.DataFrame({"Age": [0]})
    fighter.battle_screen.return_value = (buttons("fighting.png"), "fighting")

    def complete_step(*args, **kwargs):
        fighter.bot_stop = True
        return grid, "units", "merges", "groups", "info"

    fighter.try_merge.side_effect = complete_step
    cleared = Event()
    handler.bot_loop(fighter, cleared)
    assert cleared.is_set()
    assert fighter.output == "fighting"
    assert fighter.grid_df.equals(grid)
    fighter.mana_level.assert_called_once()
    np.testing.assert_array_equal(fighter.mana_level.call_args.args[0], [1, 3])
    fighter.click.assert_called_once_with(450, 1360)


@pytest.mark.parametrize("names", [[], ["unit.png"]])
def test_grid_status_without_reference_images(monkeypatch, tmp_path, names):
    monkeypatch.setattr(vision, "UNITS_DIR", tmp_path)
    monkeypatch.setattr(vision, "match_rank", lambda _: (1, 0.9))
    grid = vision.grid_status(names)
    assert grid["unit"].tolist() == ["empty.png"] * len(names)
    assert grid["grid_pos"].tolist() == [[0, 0]][:len(names)]


def test_grid_age_tracks_changes(monkeypatch, tmp_path):
    monkeypatch.setattr(vision, "UNITS_DIR", tmp_path)
    monkeypatch.setattr(vision, "match_rank", lambda name: (int(name), 0.95))
    before = vision.grid_status(["0"] * 15)
    after = vision.grid_status(["1", *(["0"] * 14)], prev_grid=before)
    assert after["Age"].tolist() == [0] + [1] * 14
    assert after.iloc[0]["rank"] == 1


def test_filters_keep_expected_rank_and_group_counts():
    grid = pd.DataFrame({
        "unit": ["chemist.png", "chemist.png", "tank.png", "tank.png"],
        "rank": [1, 3, 1, 2], "Age": [0, 1, 2, 3],
    })
    _, units, counts, _ = core.grid_meta_info(grid, min_age=1)
    assert counts.to_dict() == {"chemist.png": 2, "tank.png": 2, "empty.png": 0}
    assert units.to_dict() == {("chemist.png", 3): 1, ("tank.png", 1): 1, ("tank.png", 2): 1}
    assert core.preserve_unit(units).to_dict() == {("tank.png", 1): 1, ("tank.png", 2): 1}
    assert core.adv_filter_keys(units, units="tank.png", ranks=2).to_dict() == {("tank.png", 2): 1}
    assert core.adv_filter_keys(units, units=["missing.png"], ranks=2).empty


def test_ui_worker_cleanup_and_retry():
    app = gui.RR_bot.__new__(gui.RR_bot)
    app.running = True
    worker = Mock()
    app.bot_instance = worker
    app.start_bot = Mock(side_effect=RuntimeError("USB disconnected"))
    app.logger = Mock()
    app.run_bot()
    assert app.bot_instance is None and not app.running
    assert worker.bot_stop
    worker.stop_scrcpy.assert_called_once()
    assert "USB disconnected" in str(app.logger.error.call_args)


def test_ui_start_stop_close_and_consume(monkeypatch):
    app = gui.RR_bot.__new__(gui.RR_bot)
    app.root, app.logger = Mock(), Mock()
    app.running = False
    app.bot_instance = Mock()
    app.updates = Queue()
    app.update_config, app.update_text = Mock(), Mock()
    thread = Mock()
    monkeypatch.setattr(gui.threading, "Thread", thread)
    app.start_command()
    app.start_command()
    thread.assert_called_once_with(target=app.run_bot, daemon=True)
    thread.return_value.start.assert_called_once()
    app.updates.put(("state",))
    app.refresh()
    app.update_text.assert_called_once_with("state")
    app.root.after.assert_called_once()
    app.stop_bot()
    assert app.stop_flag and app.bot_instance.bot_stop
    app.close()
    app.root.destroy.assert_called_once()


def test_logger_only_touches_widget_when_ui_drains():
    widget = Mock()
    widget.__getitem__ = Mock(side_effect={"fg": "white", "bg": "black"}.__getitem__)
    widget.index.return_value = "2.0"
    handler = bot_logger.TextHandler(widget)
    widget.reset_mock()
    record = bot_logger.logging.LogRecord("rushbot", 25, __file__, 1, "transport waiting", (), None)
    handler.setFormatter(bot_logger.CustomFormatter())
    handler.emit(record)
    assert not widget.mock_calls
    handler._drain()
    assert widget.insert.call_args.args[1].endswith("transport waiting\n")
    widget.see.assert_called_once_with("end")


def test_synthetic_screenshot_detects_icon_and_real_board_crop(bot, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    icons = tmp_path / "icons"
    icons.mkdir()
    random = np.random.default_rng(42)
    source = random.integers(10, 245, (22, 24), np.uint8)
    base = np.full((1600, 900), 128, np.uint8)
    base[90:112, 100:124] = source
    assert cv2.imwrite(str(icons / "home_screen.png"), source)
    assert cv2.imwrite(str(icons / "chapter_1.png"), source)
    (icons / "unreadable.txt").write_text("not an image")
    bot.screenRGB = cv2.cvtColor(base, cv2.COLOR_GRAY2BGR)
    bot.getScreen = Mock()
    found = core.Bot.get_current_icons(bot, new=True, available=True)
    assert set(found["icon"]) == {"home_screen.png", "chapter_1.png"}
    for point in found["pos [X,Y]"]:
        assert point == (100, 90)
    paths = bot.scan_grid(new=True)
    assert len(paths) == 15
    assert cv2.imread(paths[-1]).shape == (120, 120, 3)
    assert bot.getScreen.call_count == 2


def test_repeated_units_merge_but_max_rank_units_do_not(bot, monkeypatch):
    fixture = pd.DataFrame({
        "unit": ["bombardier.png", "bombardier.png", "tank.png", "tank.png"] + ["empty.png"] * 11,
        "rank": [1, 1, 7, 7] + [0] * 11,
        "Age": 2,
        "grid_pos": [(i // 5, i % 5) for i in range(15)],
    })
    bot.scan_grid = Mock(return_value=[f'{i}.png' for i in range(15)])
    bot.swipe = Mock()
    monkeypatch.setattr(vision, "grid_status", Mock(return_value=fixture))
    result, units, candidates, merged, _ = bot.try_merge()
    assert result is fixture
    assert units.loc[("tank.png", 7)] == 2
    assert list(candidates.index) == [("bombardier.png", 1)]
    assert set(merged["grid_pos"]) == {(0, 0), (0, 1)}
    assert set(bot.swipe.call_args.args) == {(0, 0), (0, 1)}


@pytest.mark.parametrize(("special", "target", "method"), [
    ("dryad.png", "zealot.png", "special_merge"),
    ("harlequin.png", "knight_statue.png", "harley_merge"),
])
def test_specialized_merge_only_uses_equal_ranks(bot, special, target, method):
    grid = pd.DataFrame({
        "unit": [special, target, target], "rank": [1, 1, 2],
        "Age": [2, 2, 2], "grid_pos": [(0, 0), (0, 1), (0, 2)],
    })
    grouped, series, *_ = core.grid_meta_info(grid)
    bot.swipe = Mock()
    actual = getattr(bot, method)(grouped, series, target=target)
    assert set(actual["grid_pos"]) == {(0, 0), (0, 1)}
    bot.swipe.assert_called_once_with((0, 0), (0, 1))


def test_select_units_validates_assets_and_cleans_stale_files(monkeypatch, tmp_path):
    source, target = (tmp_path / "all_units", tmp_path / "units")
    source.mkdir()
    target.mkdir()
    (target / "stale.png").write_bytes(b"old")
    monkeypatch.setattr(handler, "ALL_UNITS_DIR", source)
    monkeypatch.setattr(handler, "UNITS_DIR", target)
    names = [f"unit-{i}.png" for i in range(5)]
    for name in names:
        assert cv2.imwrite(str(source / name), np.zeros((120, 120, 3), np.uint8))
    assert handler.select_units(names + ["not-found.png"])
    assert sorted(p.name for p in target.iterdir()) == names
    assert not handler.select_units(names[:1])
    assert [p.name for p in target.iterdir()] == names[:1]


@pytest.mark.parametrize(("result", "diagnostic"), [
    (["usb"], "Found"),
    ([], "No ADB devices"),
    (FileNotFoundError("missing adb"), "missing adb"),
    (handler.AdbError("offline"), "ADB connection failed"),
])
def test_adb_readiness_reports_success_and_errors(monkeypatch, result, diagnostic):
    monkeypatch.setattr(handler, "find_adb", lambda: "adb")
    value = Mock(side_effect=result) if isinstance(result, Exception) else Mock(return_value=result)
    monkeypatch.setattr(handler, "list_devices", value)
    logger = Mock()
    assert handler.check_adb_connection(logger) == (result == ["usb"])
    assert diagnostic in str(logger.mock_calls)


def test_options_saved_to_ini_and_bad_floor_is_recoverable(monkeypatch, tmp_path):
    cfg = tmp_path / "config.ini"
    cfg.write_text("[bot]\nfloor = 5\npve = False\nmana_level = 1\n", encoding="utf-8")
    monkeypatch.setattr(gui, "CONFIG_PATH", cfg)
    app = gui.RR_bot.__new__(gui.RR_bot)
    app.logger, app.floor = Mock(), Mock()
    app.floor.get.return_value = "7"
    app.config = ConfigParser()
    app.pve_var = Mock(**{"get.return_value": 1})
    app.mana_vars = [Mock(**{"get.return_value": val}) for val in (0, 1, 0, 1, 0)]
    app.update_config()
    saved = ConfigParser()
    saved.read(cfg)
    assert saved["bot"]["floor"] == "7"
    assert saved["bot"]["mana_level"] == "2,4"
    assert saved["bot"].getboolean("pve")
    app.running = False
    app.floor.get.return_value = "invalid"
    app.start_command()
    assert not app.running
    assert "Could not save configuration" in str(app.logger.mock_calls)


def test_mirror_process_success_and_failed_launch(bot, monkeypatch):
    process = Mock()
    process.wait.return_value = 0
    bot.scrcpy_executable = "/sdk/scrcpy"
    bot.device = "test-serial"
    monkeypatch.setattr(core.subprocess, "Popen", Mock(return_value=process))
    assert bot.start_scrcpy()
    assert core.subprocess.Popen.call_args.args[0][:3] == ["/sdk/scrcpy", "--serial", "test-serial"]
    bot.stop_scrcpy()
    assert bot.scrcpy_process is None
    process.terminate.assert_called_once()
    process.wait.assert_called_once_with(timeout=5)

    monkeypatch.setattr(core.subprocess, "Popen", Mock(side_effect=OSError("cannot open")))
    assert not bot.start_scrcpy()
    assert bot.scrcpy_process is None


def test_mirror_termination_timeout_kills_process(bot):
    bot.scrcpy_process = process = Mock()
    process.wait.side_effect = core.subprocess.TimeoutExpired("scrcpy", 5)
    bot.stop_scrcpy()
    process.kill.assert_called_once()
    assert bot.scrcpy_process is None


def test_input_capture_and_key_commands_passthrough(bot):
    bot.click(100, 200)
    bot.adb_device.input_tap.assert_called_once_with(100, 200)
    core.Bot.key_input(bot, 4)
    bot.adb_device.input_keyevent.assert_called_once_with(4)
    bot.restart_RR()
    assert bot.adb_device.shell.call_args_list == [
        call("am force-stop com.my.defense"), call("monkey -p com.my.defense 1"),
    ]


def test_online_existing_device_starts_without_connect(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(core.time, "sleep", lambda _: None)
    monkeypatch.setattr(core, "list_devices", Mock(return_value=["USB"]))
    connection = Mock()
    monkeypatch.setattr(core, "connect", connection)
    adb = Mock()
    monkeypatch.setattr(core, "AdbDevice", Mock(return_value=adb))
    monkeypatch.setattr(core, "find_scrcpy", lambda: None)
    adb.shell.return_value = "Events injected: 1"
    ok, encoded = cv2.imencode(".png", np.zeros((12, 12, 3), np.uint8))
    assert ok
    adb.screencap.return_value = encoded.tobytes()
    device = core.Bot(device="USB")
    assert device.screenRGB.shape == (12, 12, 3)
    connection.assert_not_called()

    adb.shell.return_value = "No activities found to run, monkey aborted."
    with pytest.raises(core.AdbError, match="could not be opened"):
        core.Bot(device="USB")


def test_offline_device_and_no_device_have_clear_failures(monkeypatch):
    monkeypatch.setattr(core, "list_devices", Mock(return_value=[]))
    monkeypatch.setattr(core, "connect", Mock())
    with pytest.raises(core.AdbError, match="not online"):
        core.Bot(device="missing")
    monkeypatch.setattr(core.port_scan, "get_device", Mock(return_value=None))
    with pytest.raises(core.AdbError, match="No online Android device"):
        core.Bot()


def test_gui_label_and_update_without_display(monkeypatch):
    root, grid, units, merges = Mock(), Mock(), Mock(), Mock()
    app = gui.RR_bot.__new__(gui.RR_bot)
    app.root, app.grid_dump, app.unit_dump, app.merge_dump = root, grid, units, merges
    snapshot = pd.DataFrame({"unit": ["demon_hunter.png", "empty.png"], "rank": [2, 0], "Age": [2, 1]})
    summary = pd.Series({"demon_hunter": 1})
    app.update_text(1, 25, "fighting", snapshot, summary, summary, "steady")
    assert "fighting" in grid.insert.call_args.args[1]
    units.insert.assert_called_once()
    merges.insert.assert_called_once()
    assert snapshot.unit[0] == "demon_hunter.png"


def test_logger_ansi_replaces_existing_color_tags():
    widget = Mock()
    widget.__getitem__ = Mock(side_effect={"fg": "white", "bg": "black"}.__getitem__)
    widget.index.return_value = "2.0"
    handler = bot_logger.TextHandler(widget)
    handler.insert_ansi("\x1b[31;40mfirst\x1b[32;41msecond\x1b[0m\nlast", "end")
    assert widget.insert.call_args.args[1] == "firstsecond\nlast\n"
    assert widget.tag_add.call_count == 4


def test_training_cli_creates_model(tmp_path, monkeypatch, capsys):
    import train_rank_model

    models = tmp_path / "nested" / "model.npz"
    for label, value in ((0, 0), (0, 10), (1, 240), (1, 255)):
        assert cv2.imwrite(str(tmp_path / f"{label}_input_{value}.png"), np.full((3, 3), value, np.uint8))
    monkeypatch.setattr(train_rank_model, "DATASET_DIR", tmp_path)
    monkeypatch.setattr(train_rank_model, "MODEL_PATH", models)
    train_rank_model.main()
    assert models.is_file()
    assert "classes=[0, 1]" in capsys.readouterr().out


def test_combat_loop_dispatches_home_and_menu_workflows(monkeypatch, tmp_path):
    monkeypatch.setattr(handler.time, "sleep", lambda _: None)
    monkeypatch.setattr(handler, "REPO_ROOT", tmp_path)
    fighter = Mock(device="usb")
    fighter.config = config = ConfigParser()
    config.read_dict({"bot": {"mana_level": "1", "dps_unit": "demon_hunter", "floor": 6}})
    fighter.bot_stop = False
    grid = pd.DataFrame({"Age": [0]})
    fighter.try_merge.return_value = (grid, None, None, None, "")
    states = iter(["fighting", "home", "lost", "menu", "home"])

    def next_state(**kwargs):
        if kwargs.get("start"):
            fighter.bot_stop = True
        state = next(states)
        return (buttons() if state == "lost" else buttons("home_screen.png")), state

    fighter.battle_screen.side_effect = next_state
    (tmp_path / "bot_feed_usb.png").write_bytes(b"fixture")
    handler.bot_loop(fighter, Event())
    assert fighter.watch_ads.call_count == 3
    fighter.getScreen.assert_called_once()
    fighter.battle_screen.assert_called_with(start=True, pve=True, floor=6)


def test_start_bot_passes_through_executable_and_device_status(monkeypatch):
    monkeypatch.setattr(handler, "find_adb", lambda: "/platform-tools/adb")
    readiness = Mock(side_effect=[False, True])
    monkeypatch.setattr(handler, "check_adb_connection", readiness)
    main = Mock()
    monkeypatch.setattr(core, "Bot", main)
    logger = Mock()
    assert handler.start_bot_class(logger) is main.return_value
    assert "local emulator port discovery" in str(logger.warning.call_args)
    assert handler.start_bot_class(logger) is main.return_value
    logger.warning.assert_called_once()
    assert readiness.call_count == 2


def test_core_does_not_attempt_merge_when_no_pair_available(bot, monkeypatch):
    fixture = pd.DataFrame({
        "unit": ["demon_hunter.png"] * 12 + ["knight_statue.png", "tank.png", "empty.png"],
        "rank": [1] * 14 + [0], "Age": 5,
        "grid_pos": [(i // 5, i % 5) for i in range(15)],
    })
    bot.config = ConfigParser()
    bot.config.read_dict({"bot": {"require_shaman": True}})
    bot.scan_grid = Mock(return_value=[f'{i}.png' for i in range(15)])
    bot.swipe = Mock()
    monkeypatch.setattr(vision, "grid_status", Mock(return_value=fixture))
    _, _, candidates, merged, info = bot.try_merge(merge_target="demon_hunter.png")
    assert candidates.empty and merged is None and info == "Merging high level!"
    bot.swipe.assert_not_called()


@pytest.mark.parametrize("start", [False, True])
def test_coop_screen_never_backs_out_of_detected_dungeon(bot, start):
    snapshot = buttons("dungeon_page.png", "back_button.png")
    bot.get_current_icons.return_value = snapshot
    result, state = bot.battle_screen(start=start, pve=True, floor=8)
    assert result is snapshot and state == "dungeon"
    bot.click_button.assert_not_called()
    bot.key_input.assert_not_called()
    if start:
        bot.play_dungeon.assert_called_once_with(floor=8)
    else:
        bot.play_dungeon.assert_not_called()


def test_coop_waits_for_dungeon_after_animation(bot):
    bot.get_current_icons.side_effect = [
        buttons(), buttons("home_screen.png"), buttons("dungeon_page.png"),
        buttons("chapter_2.png"), buttons("fighting.png"),
    ]
    bot.swipe = Mock()
    bot.click = Mock()
    core.Bot.play_dungeon(bot, floor=5)
    assert bot.get_current_icons.call_count == 5
    assert (50, 925) in [tuple(c.args[0]) for c in bot.click_button.call_args_list]


def test_coop_wait_is_bounded_and_can_cancel(bot):
    bot.get_current_icons.return_value = buttons()
    core.Bot.play_dungeon(bot, floor=5)
    assert bot.get_current_icons.call_count == 5
    bot.logger.warning.assert_called_once()
    bot.bot_stop = True
    core.Bot.play_dungeon(bot, floor=5)
    assert bot.get_current_icons.call_count == 5
    bot.click_button.assert_not_called()
