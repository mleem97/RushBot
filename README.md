# RushBot

RushBot automates parts of Rush Royale through computer vision, a logistic-regression rank classifier, and Android Debug Bridge (ADB) input commands.

> This project is intended for education and research. Check the game's terms before using automation.

## Supported platforms

| Platform | Python | Device backend | Validation |
|---|---:|---|---|
| Windows 10/11 | 3.11-3.13 | Official Android Platform Tools (`adb.exe`) | CI matrix |
| Linux | 3.11-3.14 | Official Android Platform Tools (`adb`) | CI matrix |

The bot no longer depends on a third-party Python implementation of the ADB protocol. A small compatibility layer calls Google's official `adb` executable on both operating systems. This supports USB devices, emulators, and TCP/IP serials such as `192.168.1.20:5555`.

## Installation

### Windows

1. Install Python 3.11 or newer.
2. Run:

```bat
install.bat
launch_gui.bat
```

Install [Android SDK Platform Tools](https://developer.android.com/tools/releases/platform-tools)
before running the installer. Both the installer and the GUI recognize
`ADB_PATH`, the Android SDK directory, ADB on `PATH`, or a local `.scrcpy`
folder. The installer does not install system packages or change your PATH.

To check the Windows GUI without connecting Android:

```bat
launch_gui.bat --smoke-test
```

### Linux

Install Python, Tk, and ADB through the distribution package manager. Examples:

```bash
# Debian/Ubuntu
sudo apt install python3 python3-venv python3-tk adb

# Fedora
sudo dnf install python3 python3-tkinter android-tools

# Arch Linux
sudo pacman -S python tk android-tools
```

Then run:

```bash
bash install.sh
bash launch_gui.sh
```

Run the GUI from a desktop session with X11 or XWayland. To check just
the app window without an Android device or game session, run
`bash launch_gui.sh --smoke-test` (or prefix it with `xvfb-run -a` on a
headless machine with Xvfb installed).

For the newest Platform Tools rather than the distribution package, download Google's current Linux archive and set `ADB_PATH` to its `adb` executable. The installer and the GUI both honor this setting.
See [Linux ADB setup](docs/linux-adb.md).

## Connect a device

Enable USB debugging on the Android device, then verify the connection:

```bash
adb start-server
adb devices
```

RushBot uses the first online device by default. Select one explicitly when several devices are attached:

```bash
# Linux
export RUSHBOT_DEVICE=emulator-5554

# Windows PowerShell
$env:RUSHBOT_DEVICE = "emulator-5554"
```

The standard `ANDROID_SERIAL` environment variable is also supported. Local emulator ports are discovered automatically with a bounded scanner. Override its range with `RUSHBOT_SCAN_PORT_RANGE`, for example `5555-5600`.

## scikit-learn model compatibility

scikit-learn does not guarantee that pickled estimators can be loaded across library versions. The bundled `rank_model.pkl` was created with an older scikit-learn release, so RushBot now performs a one-time migration:

1. the trusted bundled pickle is loaded with the version warning contained;
2. only the fitted classes, coefficients, intercepts, and inference mode are copied;
3. those numerical values are stored in `rank_model.npz` using a versioned NumPy format;
4. all subsequent predictions use RushBot's small version-neutral predictor instead of an sklearn pickle.

This migration does not require the original training dataset. The generated `rank_model.npz` is ignored by Git. Do not replace `rank_model.pkl` with an untrusted file: Python pickle files can execute code while loading.

When training PNG files are available in `machine_learning/inputs`, a fresh stable model can be generated explicitly:

```bash
.bot_env/bin/python Src/train_rank_model.py          # Linux
.bot_env\Scripts\python.exe Src\train_rank_model.py  # Windows
```

## Optional scrcpy diagnostics

[scrcpy](https://github.com/Genymobile/scrcpy) is optional. It is useful for checking the device view and ADB connection, but screenshots and touch input are performed through ADB directly:

```bash
scrcpy --serial emulator-5554 --no-audio
```

## Dependency policy

`requirements.txt` pins a tested runtime set for reproducible Windows and Linux installations. NumPy stays on the newest release line that still supports Python 3.11. `requirements-dev.txt` adds Jupyter, Matplotlib, and pytest.

## Development and quality checks

After running the platform installer, use the same verifier as CI:

```bash
.bot_env/bin/python scripts/verify.py                   # Linux
xvfb-run -a .bot_env/bin/python scripts/verify.py        # Linux without a desktop
```

```bat
.bot_env\Scripts\python.exe scripts\verify.py          rem Windows
```

The verifier installs the test extras, checks installed dependencies, compiles
sources/tests, runs Ruff and a Bandit security check, and measures branch-aware
coverage with pytest. It blocks high-severity Bandit findings. It prints missing
lines/branches, produces JUnit and XML/JSON coverage reports, and enforces a
75% repository floor. The ADB adapter, device discovery and GUI have their own
floors (80%, 90% and 85%, respectively). These floors prevent regressions; they
are not claims of complete behavioral coverage.

CI tests installation, desktop launch and the installed environment on Linux and
Windows. Tests use synthetic frames and simulated ADB devices, not a live game.
Without a display, pytest skips the real Tk test (CI uses Xvfb on Linux). A manual
Android acceptance test is separate: verify an authorized target with
`adb devices -l`, open the GUI, check capture, and observe a permitted test session.

## Configuration

The existing `config.ini` controls the floor, deck, mana targets, PvE mode, and optional Shaman requirement. Launchers always change to the repository root first, so relative image paths behave the same on Windows and Linux.

## Project history

RushBot builds on work from:

- [AxelBjork/Rush-Royale-Bot](https://github.com/AxelBjork/Rush-Royale-Bot)
- [mleem97/Rush-Royale-Bot](https://github.com/mleem97/Rush-Royale-Bot)
- [Frikadellental/Rush-Royale-AI](https://github.com/Frikadellental/Rush-Royale-AI)

## License

MIT — see [LICENSE](LICENSE).
