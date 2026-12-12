import importlib.metadata
import inspect
import json
import sqlite3
import sys
from mcp.server.fastmcp import FastMCP
from mcp.client.stdio import StdioServerParameters

print(
    json.dumps(
        {
            "python": sys.version.split()[0],
            "sqlite": sqlite3.sqlite_version,
            "packages": {
                n: importlib.metadata.version(n)
                for n in ("mcp", "cryptography", "zstandard", "ruff", "build")
            },
            "fastmcp_init": str(inspect.signature(FastMCP)),
            "tool": str(inspect.signature(FastMCP.tool)),
            "stdio_parameters": list(StdioServerParameters.model_fields),
        }
    )
)
