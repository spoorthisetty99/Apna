"""Shared SQLite helper for the kirana MCP servers."""
import os
import sqlite3
import sys
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = os.environ.get("KIRANA_DB") or str(ROOT / "data" / "kirana.db")
if not os.path.isabs(DB_PATH):
    DB_PATH = str(ROOT / DB_PATH)


@contextmanager
def connect():
    """Open the database, commit on success, roll back on error, always close."""
    con = sqlite3.connect(DB_PATH, timeout=10)
    con.row_factory = sqlite3.Row
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


def rows(cur) -> list[dict]:
    return [dict(r) for r in cur.fetchall()]


def log(*args):
    """Servers talk MCP over stdout, so debug output must go to stderr."""
    print(*args, file=sys.stderr, flush=True)
