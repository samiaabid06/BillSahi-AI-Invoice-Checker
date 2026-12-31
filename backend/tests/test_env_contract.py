"""env-contract.md, .env.example and the code must always list the same variables."""
import re
from pathlib import Path

import pytest

from app.config import Settings

ROOT = Path(__file__).resolve().parents[2]


def contract() -> dict[str, list[str]]:
    rows = re.findall(r"^\| `([A-Z][A-Z0-9_]+)` \|(.+)\|$", (ROOT / "env-contract.md").read_text(encoding="utf-8"), re.M)
    return {name: [c.strip() for c in rest.split("|")] for name, rest in rows}


def example() -> set[str]:
    return set(re.findall(r"^#?\s?([A-Z][A-Z0-9_]+)=", (ROOT / ".env.example").read_text(encoding="utf-8"), re.M))


def in_code() -> set[str]:
    frontend = "".join(p.read_text(encoding="utf-8") for p in [ROOT / "frontend" / "vite.config.js", *(ROOT / "frontend" / "src").rglob("*.js*")])
    return {name.upper() for name in Settings.model_fields} | set(re.findall(r"env\.(VITE_[A-Z0-9_]+)", frontend))


def test_all_three_lists_match():
    assert set(contract()) == example() == in_code()


def test_required_column_matches_the_code():
    for name, field in Settings.model_fields.items():
        assert contract()[name.upper()][2] == ("Required" if field.is_required() else "Optional"), name


def test_missing_and_example_values_stop_the_app(monkeypatch):
    from app import config

    monkeypatch.setitem(Settings.model_config, "env_file", None)
    config.get_settings.cache_clear()
    try:
        monkeypatch.delenv("JWT_SECRET")
        monkeypatch.setenv("SEED_PASSWORD", "change-me-please")
        with pytest.raises(SystemExit) as error:
            config.get_settings()
        assert "JWT_SECRET" in str(error.value) and "SEED_PASSWORD" in str(error.value) and "env-contract.md" in str(error.value)
    finally:
        monkeypatch.undo()
        config.get_settings.cache_clear()
