"""Run the same dependency, syntax, and branch-coverage checks as GitHub Actions."""
import json
import os
from pathlib import Path
import subprocess
import sys


def main():
    os.chdir(Path(__file__).resolve().parents[1])
    steps = [
        ["pip", "install", "-r", "requirements-test.txt"],
        ["pip", "check"],
        ["compileall", "-q", "Src", "tests"],
        ["pytest", "-q", "--cov=Src", "--cov-branch", "--cov-report=term-missing",
         "--cov-fail-under=75", "--cov-report=xml", "--cov-report=json", "--junitxml=junit.xml"],
    ]
    for step in steps:
        result = subprocess.run([sys.executable, "-m", *step], check=False)
        if result.returncode:
            return result.returncode
    reports = json.loads(Path("coverage.json").read_text(encoding="utf-8"))["files"]
    by_filename = {Path(path).name: data["summary"]["percent_covered"]
                   for path, data in reports.items()}
    for module, minimum in {"adb_backend.py": 80, "port_scan.py": 90, "gui.py": 85}.items():
        actual = by_filename.get(module, 0)
        if actual < minimum:
            print(f"{module} coverage: {actual:.2f}%, required: {minimum}%", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
