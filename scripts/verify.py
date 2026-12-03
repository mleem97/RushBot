"""Run the same dependency, syntax, and branch-coverage checks as GitHub Actions."""
import json
import os
from pathlib import Path
import subprocess  # Local launchers use argument arrays.  # nosec B404
import sys


def main():
    os.chdir(Path(__file__).resolve().parents[1])
    steps = [
        ["pip", "install", "-r", "requirements-test.txt"],
        ["pip", "check"],
        ["compileall", "-q", "Src", "tests"],
        ["ruff", "check", "--select", "E9,F63,F7,F82", "Src", "tests", "scripts/verify.py"],
        ["pytest", "-q", "--cov=Src", "--cov-branch", "--cov-report=term-missing",
         "--cov-fail-under=75", "--cov-report=xml", "--cov-report=json", "--junitxml=junit.xml"],
    ]
    for step in steps:
        result = subprocess.run([sys.executable, "-m", *step], check=False)  # Fixed local verification command.  # nosec B603,B607
        if result.returncode:
            return result.returncode
    # Report inherited warnings; only high-severity findings block CI.
    result = subprocess.run(  # Fixed command without shell.  # nosec B603
        [sys.executable, "-m", "bandit", "-q", "-r", "Src", "-f", "json",
         "-o", "bandit.json", "--exit-zero"], check=False
    )
    if result.returncode:
        return result.returncode
    findings = json.loads(Path("bandit.json").read_text(encoding="utf-8"))["results"]
    if any(finding["issue_severity"] == "HIGH" for finding in findings):
        print("High-severity Bandit finding: see bandit.json.", file=sys.stderr)
        return 1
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
