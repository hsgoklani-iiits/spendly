import os
import sys
import tempfile

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database.db as db_module  # noqa: E402

# Point the DB at a temp file BEFORE app is imported: importing app runs
# init_db()/seed_db(), which would otherwise touch the real expense_tracker.db.
_TMP_DIR = tempfile.mkdtemp()
db_module.DB_PATH = os.path.join(_TMP_DIR, "test.db")

import app as app_module  # noqa: E402


@pytest.fixture
def app(monkeypatch):
    path = os.path.join(_TMP_DIR, "test.db")
    monkeypatch.setattr(db_module, "DB_PATH", path)
    if os.path.exists(path):
        os.remove(path)
    app_module.app.config["TESTING"] = True
    with app_module.app.app_context():
        db_module.init_db()
        db_module.seed_db()
    return app_module.app


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def user_count():
    def _count():
        conn = db_module.get_db()
        try:
            return conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        finally:
            conn.close()

    return _count
