from __future__ import annotations

import json
from pathlib import Path

import pytest

from connect_claude import NAME, add_server

COMMAND = Path("server.exe")


def test_keeps_existing_settings_and_saves_a_backup(tmp_path: Path) -> None:
    file = tmp_path / NAME
    old = {"theme": "dark", "mcpServers": {"other": {"command": "x"}}}
    file.write_text(json.dumps(old), encoding="utf-8-sig")  # Notepad can add this invisible mark
    add_server(file, COMMAND)
    new = json.loads(file.read_text(encoding="utf-8"))
    assert new["theme"] == "dark"
    assert new["mcpServers"] == {"other": {"command": "x"}, "realitytrade": {"command": "server.exe"}}
    assert len(list(tmp_path.glob("*.backup-*"))) == 1


@pytest.mark.parametrize("text", [None, "", "{}"])
def test_works_when_the_file_is_missing_or_empty(tmp_path: Path, text: str | None) -> None:
    file = tmp_path / NAME
    if text is not None:
        file.write_text(text, encoding="utf-8")
    add_server(file, COMMAND)
    assert "realitytrade" in json.loads(file.read_text(encoding="utf-8"))["mcpServers"]


@pytest.mark.parametrize("text", ["{broken", "[]", '{"mcpServers": []}'])
def test_never_touches_a_file_it_cannot_understand(tmp_path: Path, text: str) -> None:
    file = tmp_path / NAME
    file.write_text(text, encoding="utf-8")
    with pytest.raises((ValueError, TypeError)):
        add_server(file, COMMAND)
    assert file.read_text(encoding="utf-8") == text
