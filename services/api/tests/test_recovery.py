"""Disposable SQLite recovery drill. Never targets a configured database."""
import sqlite3
from contextlib import closing
from fastapi.testclient import TestClient
from projectbrain.config import Settings
from projectbrain.main import create_app
from test_identity import ORIGIN, app, create, login, task, write_task


def test_offline_recovery(app,tmp_path):
    with TestClient(app) as client:
        h = login(client,"alice")
        p = create(client,h)
        original = write_task(client,h,p,1,task("PB-1")).json()
        cookies = dict(client.cookies)
    for src,dst in [("identity.db","backup.db"),("backup.db","restored.db")]:
        with closing(sqlite3.connect((tmp_path/src).as_uri()+"?mode=ro",uri=True)) as source, \
             closing(sqlite3.connect(tmp_path/dst)) as dest:
            source.backup(dest)
            dest.execute("DELETE FROM login_sessions")
            dest.commit()
            assert dest.execute("PRAGMA integrity_check").fetchall()==[("ok",)]
            assert not dest.execute("PRAGMA foreign_key_check").fetchall()
    restored = create_app(Settings(f"sqlite+aiosqlite:///{tmp_path / 'restored.db'}",False,ORIGIN))
    with TestClient(restored) as client:
        client.cookies.update(cookies)
        assert client.get(f"/projects/{p}").status_code == 401
        login(client,"alice")
        saved = client.get(f"/projects/{p}").json()
        for field in ["tasks","history","version","members","audit"]:
            assert original[field]==saved[field]
