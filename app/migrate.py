import re
import sys
from pathlib import Path

import psycopg

from app.config import get_settings

MIGRATION_PATTERN = re.compile(r"^\d{3}_[a-z0-9_]+\.sql$")
MIGRATION_LOCK_KEY = 730231001


def discover_migrations(migrations_dir: Path) -> list[Path]:
    migrations = []
    versions = set()
    for path in sorted(Path(migrations_dir).iterdir()):
        if not path.is_file() or path.suffix != ".sql":
            continue
        if not MIGRATION_PATTERN.fullmatch(path.name):
            raise ValueError(f"Invalid migration filename: {path.name}")
        version = path.name[:3]
        if version in versions:
            raise ValueError(f"Duplicate migration number: {version}")
        versions.add(version)
        migrations.append(path)
    return migrations


def migrate(conninfo: str, migrations_dir: Path) -> list[str]:
    migrations = discover_migrations(migrations_dir)
    applied = []
    with psycopg.connect(conninfo, autocommit=True) as connection:
        connection.execute("SELECT pg_advisory_lock(%s)", (MIGRATION_LOCK_KEY,))
        connection.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations ("
            "version text PRIMARY KEY, "
            "applied_at timestamptz NOT NULL DEFAULT now())"
        )
        applied_versions = {
            row[0] for row in connection.execute("SELECT version FROM schema_migrations")
        }
        for path in migrations:
            if path.name in applied_versions:
                continue
            with connection.transaction():
                connection.execute(path.read_text(encoding="utf-8"))
                connection.execute(
                    "INSERT INTO schema_migrations (version) VALUES (%s)", (path.name,)
                )
            applied.append(path.name)
    return applied


def main() -> None:
    try:
        settings = get_settings()
        applied = migrate(
            settings.database_url, Path(__file__).resolve().parent.parent / "migrations"
        )
    except Exception as error:
        print(f"Migration failed: {error}", file=sys.stderr)
        raise SystemExit(1) from error
    for name in applied:
        print(name)
    if not applied:
        print("No pending migrations")


if __name__ == "__main__":
    main()
