"""Read-only compatibility commands; vault/admin commands are not released yet."""
import argparse
from collections import Counter
import json
from pathlib import Path

from . import __version__
from .adapters import ADAPTER_VERSION, AdapterError, read_messages


def scan(source, adapter):
    root=Path(source).resolve()
    if not root.exists():
        return {"error":"source_unavailable"},2
    suffixes=(".db",) if adapter=="antigravity" else (".jsonl",".jsonl.zst")
    candidates=[root] if root.is_file() else root.rglob("*")
    result={"adapter":adapter,"adapter_version":ADAPTER_VERSION,"scanned_files":0,
            "readable_files":0,"failed_files":0,"messages":0,"roles":{"user":0,"assistant":0},
            "errors":{},"persistent_import_performed":False}
    failures=Counter()
    for path in candidates:
        if not path.is_file() or not path.name.endswith(suffixes):
            continue
        if path.is_symlink() or (root.is_dir() and not path.resolve().is_relative_to(root)):
            failures["source_outside_selected_root"]+=1
            result["failed_files"]+=1
            continue
        result["scanned_files"]+=1
        if result["scanned_files"]>5000:
            failures["source_file_limit"]+=1
            result["failed_files"]+=1
            break
        try:
            # A file contributes counts only after complete validation.
            counts=Counter(message["role"] for message in read_messages(path,adapter))
            for role,count in counts.items():
                result["roles"][role]+=count
                result["messages"]+=count
            result["readable_files"]+=1
        except AdapterError as exc:
            failures[str(exc)]+=1
            result["failed_files"]+=1
        except OSError:
            failures["source_unreadable"]+=1
            result["failed_files"]+=1
    result["errors"]=dict(failures)
    if not result["scanned_files"]:
        result["error"]="no_matching_sources"
    return result,2 if result["failed_files"] or not result["scanned_files"] else 0


def main(argv=None):
    parser=argparse.ArgumentParser(description="Local Memory Bridge: read-only transcript compatibility scan")
    parser.add_argument("--version",action="version",version=__version__)
    commands=parser.add_subparsers(dest="command",required=True)
    command=commands.add_parser("scan",help="Validate selected sources and report counts without storing or printing messages")
    command.add_argument("--adapter",required=True,choices=("antigravity","codex","claude","common"))
    command.add_argument("--source",required=True,type=Path)
    args=parser.parse_args(argv)
    result,code=scan(args.source,args.adapter)
    print(json.dumps(result,ensure_ascii=True,sort_keys=True))
    return code


if __name__=="__main__":
    raise SystemExit(main())
