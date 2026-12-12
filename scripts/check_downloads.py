"""Network diagnostic: print only status and byte counts, never environment values."""

import json
import os
import urllib.request

print(
    json.dumps(
        {
            k: bool(os.environ.get(k))
            for k in ("PIP_NO_INDEX", "PIP_INDEX_URL", "PIP_EXTRA_INDEX_URL", "HTTPS_PROXY")
        }
    )
)
for url in ("https://pypi.org/pypi/setuptools/json", "https://pypi.org/pypi/mcp/json"):
    try:
        with urllib.request.urlopen(url, timeout=15) as response:
            metadata = json.load(response)
        wheel = next(x for x in metadata["urls"] if x["filename"].endswith(".whl"))
        with urllib.request.urlopen(wheel["url"], timeout=15) as response:
            chunk = response.read(4096)
        print(
            json.dumps(
                {"package": metadata["info"]["name"], "metadata": True, "wheel_bytes_read": len(chunk)}
            )
        )
    except Exception as exc:
        print(
            json.dumps(
                {
                    "endpoint": url.split("/")[2],
                    "error": type(exc).__name__,
                    "reason_type": type(getattr(exc, "reason", None)).__name__,
                }
            )
        )
