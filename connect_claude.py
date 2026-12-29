"""Add this server to Claude Desktop's config file, keeping everything already in it.

Run it with the project's own Python: .venv\\Scripts\\python connect_claude.py
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path

NAME = "claude_desktop_config.json"


def config_folders() -> list[Path]:
    """Claude keeps its settings in a different place depending on how it was installed."""
    home = Path.home()
    folders = [home / "Library/Application Support/Claude"]
    if appdata := os.environ.get("APPDATA"):
        folders.append(Path(appdata) / "Claude")
    if local := os.environ.get("LOCALAPPDATA"):
        folders += Path(local).glob("Packages/Claude_*/LocalCache/Roaming/Claude")
    return [folder for folder in folders if folder.is_dir()]


def add_server(file: Path, command: Path) -> None:
    text = file.read_text(encoding="utf-8-sig") if file.exists() else ""
    config = json.loads(text) if text.strip() else {}
    if not isinstance(config, dict) or not isinstance(config.get("mcpServers", {}), dict):
        raise TypeError("the file does not have the expected shape")
    if text:
        shutil.copy2(file, file.with_name(f"{NAME}.backup-{datetime.now():%Y%m%d-%H%M%S}"))
    config.setdefault("mcpServers", {})["realitytrade"] = {"command": str(command)}
    file.write_text(json.dumps(config, indent=2, ensure_ascii=False), encoding="utf-8")


def main() -> int:
    exe = "realitytrade-mcp.exe" if os.name == "nt" else "realitytrade-mcp"
    command = Path(sys.executable).with_name(exe)
    if not command.exists():
        print(f"Could not find {command}. Run this with .venv\\Scripts\\python after installing.")
        return 1
    folders = config_folders()
    if not folders:
        print("Could not find Claude Desktop on this computer. Install it, open it once, then try again.")
        return 1
    failed = False
    for folder in folders:
        try:
            add_server(folder / NAME, command)
            print(f"Connected: {folder / NAME}")
        except (OSError, ValueError, TypeError) as error:
            failed = True
            print(f"Nothing changed in {folder / NAME}: {error}")
    if not failed:
        print("Done. Now quit Claude fully (right-click its icon near the clock, Quit) and open it again.")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
