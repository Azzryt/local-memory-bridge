"""Install wheel independently; reuse local dependency directory without network."""

import asyncio
import json
import os
from pathlib import Path
import subprocess
import sys
import sysconfig
import tempfile

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

root = Path(__file__).resolve().parents[1]
wheel = next((root / "dist").glob("local_memory_bridge-*.whl"))
with tempfile.TemporaryDirectory() as directory:
    temporary = Path(directory)
    venv = temporary / "venv"
    clean_env = dict(os.environ)
    clean_env.pop("PYTHONPATH", None)
    subprocess.run([sys.executable, "-m", "venv", str(venv)], check=True, capture_output=True, env=clean_env)
    python = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    subprocess.run(
        [str(python), "-m", "pip", "install", "--no-index", "--no-deps", "--ignore-installed", str(wheel)],
        check=True,
        capture_output=True,
        env=clean_env,
    )
    env = dict(os.environ)
    dependencies = Path(sysconfig.get_path("purelib"))
    env["PYTHONPATH"] = os.pathsep.join(
        str(p)
        for p in (
            dependencies,
            dependencies / "win32",
            dependencies / "win32/lib",
            dependencies / "Pythonwin",
            dependencies / "pywin32_system32",
        )
        if p.exists()
    )
    probe = temporary / "probe.py"
    probe.write_text(
        "import local_memory_bridge; from pathlib import Path; import sys; assert Path(local_memory_bridge.__file__).is_relative_to(Path(sys.argv[1]))\n"
    )
    subprocess.run(
        [str(python), str(probe), str(venv)], cwd=temporary, env=env, check=True, capture_output=True
    )
    entry = venv / ("Scripts/lmb.exe" if os.name == "nt" else "bin/lmb")
    result = subprocess.run(
        [str(entry), "--version"], cwd=temporary, env=env, check=True, capture_output=True, text=True
    )
    report = {
        "wheel": wheel.name,
        "wheel_import_isolated_from_checkout": True,
        "runtime_dependencies_reused": True,
        "entrypoint_version": result.stdout.strip(),
        "production_stdio_smoke": False,
    }
    if os.name == "nt":

        async def smoke():
            params = StdioServerParameters(
                command=str(python),
                args=[
                    "-m",
                    "local_memory_bridge.cli",
                    "--vault",
                    str(temporary / "vault"),
                    "--project",
                    "package-smoke",
                    "serve",
                    "--client",
                    "codex",
                ],
                env=env,
                cwd=str(temporary),
            )
            async with stdio_client(params) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    saved = await session.call_tool("memory_save", {"content": "Synthetic packaged memory"})
                    assert not saved.isError
                    found = await session.call_tool("memory_search", {"query": "packaged"})
                    assert found.structuredContent["records"]
                    return len((await session.list_tools()).tools)

        report["tool_count"] = asyncio.run(smoke())
        report["production_stdio_smoke"] = True
    (root / "docs/package-smoke.json").write_text(json.dumps(report, indent=2), encoding="utf8")
    print(json.dumps(report, indent=2))
