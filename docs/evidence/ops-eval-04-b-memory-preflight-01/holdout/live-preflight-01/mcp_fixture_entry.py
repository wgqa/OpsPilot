"""Child binding of one isolated protocol catalog before invoking the formal MCP server."""
import argparse
import asyncio
from pathlib import Path

from opspilot.assistant_mcp import run
from opspilot.domain import assistant_knowledge, protocol_comparison


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", required=True, type=Path)
    parser.add_argument("--run-id", required=True)
    args = parser.parse_args()
    catalog = args.db.resolve(strict=True).parent / "catalog"
    if not (catalog / "registry.json").is_file() or not (catalog / "manifest.json").is_file():
        raise RuntimeError("ISOLATED_FIXTURE_CATALOG_REQUIRED")
    if catalog.is_symlink() or (catalog / "registry.json").is_symlink() or (catalog / "manifest.json").is_symlink():
        raise RuntimeError("ISOLATED_FIXTURE_CATALOG_SYMLINK")
    assistant_knowledge.REGISTRY = catalog / "registry.json"
    protocol_comparison.DEFAULT_CATALOG_DIRS = (catalog,)
    asyncio.run(run(str(args.db), args.run_id))


if __name__ == "__main__":
    main()
