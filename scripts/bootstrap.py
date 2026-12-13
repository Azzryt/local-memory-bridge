"""Create a project-only environment; never change global Python packages."""

from pathlib import Path
import subprocess
import sys

root = Path(__file__).resolve().parents[1]
if sys.version_info < (3, 12):
    raise SystemExit("Python 3.12 or newer is required. Run this script with that Python interpreter.")
runtime = Path(sys.executable)
venv_python = root / ".venv" / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
if not venv_python.exists():
    subprocess.run([str(runtime), "-m", "venv", str(root / ".venv")], check=True)
pip = [
    str(venv_python),
    "-m",
    "pip",
    "--disable-pip-version-check",
    "install",
    "--no-cache-dir",
    "--timeout",
    "30",
    "--retries",
    "1",
]
subprocess.run([*pip, "setuptools==80.9.0", "wheel==0.45.1"], cwd=root, check=True)
subprocess.run([*pip, "--no-build-isolation", "-e", ".[dev]"], cwd=root, check=True)
