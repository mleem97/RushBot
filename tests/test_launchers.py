"""Launcher behavior without package index or real Android dependencies."""
from pathlib import Path
import os
import shutil
import subprocess  # Local launchers use argument arrays.  # nosec B404
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Linux shell launchers")


@pytest.fixture
def checkout(tmp_path):
    path = tmp_path / "Project With Spaces"
    path.mkdir()
    for name in ("install.sh", "launch_gui.sh", "requirements.txt"):
        shutil.copy2(ROOT / name, path / name)
    shutil.copytree(ROOT / "Src", path / "Src")
    return path


def test_installer_reports_missing_configured_python(checkout, tmp_path):
    env = dict(os.environ, PYTHON_BIN=str(tmp_path / "missing-python"))
    result = subprocess.run(["bash", str(checkout / "install.sh")], cwd=tmp_path,  # Fixed local verification command.  # nosec B603,B607
                            env=env, text=True, capture_output=True, timeout=10)
    assert result.returncode == 1
    assert "Python 3 was not found" in result.stderr
    assert not (checkout / ".bot_env").exists()


def test_installer_and_launcher_honor_path_and_return_code(checkout, tmp_path):
    adb = tmp_path / "my SDK" / "adb"
    adb.parent.mkdir()
    adb.write_text("#!/bin/sh\nexit 0\n")
    adb.chmod(0o755)
    shim = tmp_path / "chosen python"
    shim.write_text('''#!/bin/bash
if [[ "$1 $2" == '-m venv' ]]; then
    mkdir -p "$3/bin"
    cat > "$3/bin/python" <<'STUB'
#!/bin/bash
printf '%s\n' "$PWD" "$@" >> "$TRACE_FILE"
if [[ "$1" == 'Src/gui.py' ]]; then exit 7; fi
STUB
    chmod +x "$3/bin/python"
else
    exec "$REAL_PYTHON" "$@"
fi
''')
    shim.chmod(0o755)
    trace = tmp_path / "trace"
    env = dict(os.environ, ADB_PATH=str(adb), PYTHON_BIN=str(shim),
               TRACE_FILE=str(trace), REAL_PYTHON=sys.executable)
    result = subprocess.run(["bash", str(checkout / "install.sh")], cwd=tmp_path,  # Fixed local verification command.  # nosec B603,B607
                            env=env, text=True, capture_output=True, timeout=20)
    assert result.returncode == 0, result.stderr
    assert f"ADB: {adb}" in result.stdout
    assert trace.read_text().splitlines() == [str(checkout), "-m", "pip", "install", "-r", "requirements.txt"]

    result = subprocess.run(["bash", str(checkout / "launch_gui.sh"), "--smoke-test"],  # Fixed local verification command.  # nosec B603,B607
                            cwd=tmp_path, env=env, text=True, capture_output=True, timeout=10)
    assert result.returncode == 7
    assert trace.read_text().splitlines()[-3:] == [str(checkout), "Src/gui.py", "--smoke-test"]


def test_launcher_explains_missing_environment(checkout):
    result = subprocess.run(["bash", str(checkout / "launch_gui.sh")], text=True,  # Fixed local verification command.  # nosec B603,B607
                            capture_output=True, timeout=10)
    assert result.returncode == 1
    assert "bash install.sh" in result.stderr
