from pathlib import Path

import pytest

from app.migrate import discover_migrations


def test_discovery_sorts_by_filename(tmp_path: Path) -> None:
    for name in ["010_final.sql", "002_next.sql", "001_init.sql"]:
        (tmp_path / name).write_text("SELECT 1;", encoding="utf-8")
    assert [path.name for path in discover_migrations(tmp_path)] == [
        "001_init.sql",
        "002_next.sql",
        "010_final.sql",
    ]


@pytest.mark.parametrize("name", ["init.sql", "01_init.sql", "0001_init.sql", "001_Init.sql"])
def test_discovery_rejects_invalid_sql_filename(tmp_path: Path, name: str) -> None:
    (tmp_path / name).write_text("SELECT 1;", encoding="utf-8")
    with pytest.raises(ValueError, match="Invalid migration filename"):
        discover_migrations(tmp_path)


def test_discovery_rejects_duplicate_numbers(tmp_path: Path) -> None:
    for name in ["001_init.sql", "001_other.sql"]:
        (tmp_path / name).write_text("SELECT 1;", encoding="utf-8")
    with pytest.raises(ValueError, match="Duplicate migration number: 001"):
        discover_migrations(tmp_path)


def test_discovery_ignores_non_sql_files(tmp_path: Path) -> None:
    (tmp_path / "001_init.sql").write_text("SELECT 1;", encoding="utf-8")
    (tmp_path / "notes.txt").write_text("Migration notes", encoding="utf-8")
    (tmp_path / "001_init.sql.bak").write_text("SELECT 2;", encoding="utf-8")
    assert discover_migrations(tmp_path) == [tmp_path / "001_init.sql"]
