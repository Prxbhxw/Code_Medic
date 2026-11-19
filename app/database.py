"""Shared SQLite storage, placed on Render's persistent disk in production."""
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / '.env', override=False)
DATABASE_PATH = Path(os.environ.get('DATABASE_PATH') or ROOT / 'codemedic.db').expanduser().resolve()


@contextmanager
def connect(path=None):
    target = Path(path) if path is not None else DATABASE_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(target, timeout=20)
    con.row_factory = sqlite3.Row
    try:
        con.execute('PRAGMA journal_mode=WAL')
        con.execute('PRAGMA busy_timeout=20000')
        with con:
            yield con
    finally:
        con.close()
