"""Look at, back up, restore or delete memories from a terminal."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

from .config import clean_database_url
from .store import MemoryStore, NotFound


async def run(args: argparse.Namespace, database_url: str) -> None:
    store = await MemoryStore.connect(clean_database_url(database_url))
    try:
        if args.command == "list":
            for m in await store.search(args.query, limit=100_000):
                label = f"{m['category']}/{m['topic']}" if m["topic"] else m["category"]
                print(f"{m['id']}  {m['saved_at'][:10]}  {m['source']:<8}  [{label}]  {m['content']}")
        elif args.command == "export":
            memories = await store.all()
            args.file.write_text(json.dumps(memories, ensure_ascii=False, indent=2))
            args.file.chmod(0o600)
            print(f"Exported {len(memories)} memories to {args.file}")
        elif args.command == "import":
            added = skipped = 0
            for m in reversed(json.loads(args.file.read_text())):
                saved, _ = await store.save(
                    m["content"], m["category"], m.get("topic", ""),
                    m.get("source", "import"), allow_similar=True,
                )
                added, skipped = added + bool(saved), skipped + (not saved)
            print(f"Imported {added} memories, skipped {skipped} already there")
        elif args.command == "delete":
            try:
                print(f"Erased {await store.delete(args.id)} version(s) of {args.id}")
            except NotFound:
                sys.exit(f"No memory has the id {args.id}")
    finally:
        await store.close()


def main() -> None:
    parser = argparse.ArgumentParser(prog="shared-memory-admin", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="show memories").add_argument("query", nargs="?", default="")
    for name, text in (("export", "back up to JSON"), ("import", "restore from JSON")):
        commands.add_parser(name, help=text).add_argument("file", type=Path)
    commands.add_parser("delete", help="erase one memory").add_argument("id")
    args = parser.parse_args()
    if not (url := os.environ.get("DATABASE_URL")):
        sys.exit("DATABASE_URL is not set.")
    asyncio.run(run(args, url))


if __name__ == "__main__":
    main()
