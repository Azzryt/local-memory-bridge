"""Exercise the production Windows CLI using only a temporary synthetic vault."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from . import __version__

DECISION = "Use cobalt for the synthetic demo interface"
PROJECT = "synthetic-demo"


class DemoError(Exception):
    pass


def run_demo(emit=print):
    if os.name != "nt":
        raise DemoError("This demo requires Windows production DPAPI key handling.")
    steps = []
    emit(f"Local Memory Bridge {__version__} | Windows CLI demo")
    emit("Synthetic data. Temporary vault. No history import or app configuration changes.")

    with tempfile.TemporaryDirectory(prefix="lmb-demo-") as directory:
        vault = Path(directory) / "vault"

        def call(title, *args, project=PROJECT, text=None):
            emit(f"\n{len(steps) + 1}. {title}")
            env = dict(os.environ, PYTHONIOENCODING="utf-8")
            completed = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "local_memory_bridge.cli",
                    "--vault",
                    str(vault),
                    "--project",
                    project,
                    *args,
                ],
                input=text,
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=30,
                env=env,
            )
            if completed.returncode:
                # Do not publish stderr, which can contain machine-specific paths.
                raise DemoError(f"Step {len(steps) + 1} failed (exit {completed.returncode}).")
            try:
                result = json.loads(completed.stdout)
            except ValueError as exc:
                raise DemoError("CLI returned an unreadable response.") from exc
            steps.append({"title": title, "project": project, "arguments": list(args), "result": result})
            return result

        call("Initialize a fresh encrypted vault", "init")
        emit("OK: current-user Windows DPAPI key initialized")
        saved = call("Save a synthetic project decision", "save", "--kind", "decision", text=DECISION)
        if saved.get("quarantined") or not saved.get("id"):
            raise DemoError("The synthetic decision was not available for retrieval.")
        emit(f"OK: saved decision: {DECISION}")
        found = call("Recall it in a new CLI process", "search", "cobalt").get("records", [])
        if len(found) != 1 or found[0]["id"] != saved["id"] or found[0]["content"] != DECISION:
            raise DemoError("Cross-process retrieval did not match the saved decision.")
        emit(f"OK: recalled: {found[0]['content']}")
        other = call("Check a different project scope", "search", "cobalt", project="other-demo")
        if other.get("records") != []:
            raise DemoError("The other project unexpectedly returned a record.")
        emit("OK: other project returned 0 records")

    if Path(directory).exists():
        raise DemoError("Temporary vault cleanup did not complete.")
    emit("\nPASS: temporary vault removed; demo complete")
    return {
        "version": __version__,
        "platform": "Windows",
        "mode": "real CLI subprocesses; not installed-app integration evidence",
        "synthetic_only": True,
        "temporary_vault_removed": True,
        "steps": steps,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", type=Path, help="Write a new synthetic-only evidence JSON file")
    args = parser.parse_args(argv)
    if args.record and args.record.exists():
        parser.error("The evidence destination already exists; choose a new file.")
    try:
        report = run_demo()
        if args.record:
            with args.record.open("x", encoding="utf-8") as output:
                json.dump(report, output, indent=2, ensure_ascii=True)
                output.write("\n")
    except (DemoError, OSError, subprocess.TimeoutExpired) as exc:
        print(f"Demo failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
