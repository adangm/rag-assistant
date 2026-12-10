from pathlib import Path

import psycopg
import pytest

from app.migrate import migrate


@pytest.mark.integration
def test_migration_initializes_schema_and_preserves_document_constraints(database_url: str) -> None:
    migrations_dir = Path(__file__).resolve().parent.parent / "migrations"
    assert migrate(database_url, migrations_dir) == ["001_init.sql"]
    assert migrate(database_url, migrations_dir) == []

    with psycopg.connect(database_url, autocommit=True) as connection:
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT tablename FROM pg_tables WHERE schemaname = 'public'"
            )
        }
        assert {"documents", "queries", "schema_migrations"} <= tables
        assert "chunks" not in tables
        assert connection.execute(
            "SELECT 1 FROM pg_extension WHERE extname = 'vector'"
        ).fetchone() == (1,)
        assert connection.execute("SELECT version FROM schema_migrations").fetchall() == [
            ("001_init.sql",)
        ]
        assert connection.execute(
            "SELECT 1 FROM pg_indexes WHERE schemaname = 'public' "
            "AND indexname = 'documents_sha256_idx'"
        ).fetchone() == (1,)

        insert_document = (
            "INSERT INTO documents (source_path, title, doc_type, sha256) VALUES (%s, %s, %s, %s)"
        )
        connection.execute(
            insert_document, ("policies/first.txt", "First policy", "policy", "a" * 64)
        )
        with pytest.raises(psycopg.errors.UniqueViolation):
            connection.execute(
                insert_document, ("policies/first.txt", "Duplicate path", "policy", "b" * 64)
            )
        connection.execute(
            insert_document, ("policies/second.txt", "Second policy", "policy", "a" * 64)
        )
        assert connection.execute("SELECT count(*) FROM documents").fetchone() == (2,)
