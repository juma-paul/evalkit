from evalkit import store


def test_open_db_creates_tables(tmp_path):
    db_path = tmp_path / "evalkit.db"

    with store.open_db(db_path) as db:
        rows = db.execute("SELECT name FROM sqlite_schema WHERE type = 'table'")
        tables = {row["name"] for row in rows}

        assert {"runs", "results"} <= tables
        assert db.execute("PRAGMA foreign_keys").fetchone()[0] == 1

    assert db_path.is_file()
