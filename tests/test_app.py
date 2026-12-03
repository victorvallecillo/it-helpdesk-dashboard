import importlib.util
import pathlib
import sqlite3
from datetime import datetime, timedelta

import pytest

APP_DIR = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("helpdesk_app", APP_DIR / "app.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(module, "DB_PATH", str(tmp_path / "helpdesk-test.db"))
    module.app.config.update(TESTING=True, SECRET_KEY="test-secret")
    module.init_db()
    with module.app.test_client() as client:
        yield client

def csrf(client, page="/"):
    response = client.get(page)
    assert response.status_code == 200
    with client.session_transaction() as session:
        return session["csrf_token"]

def test_dashboard_filters_and_sla_overdue(client):
    old = (datetime.now() - timedelta(days=2)).strftime("%Y-%m-%d %H:%M")
    with module.get_db() as db:
        db.execute("INSERT INTO tickets (title,description,category,priority,status,requester,assigned_to,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
                   ("Old urgent request", "Details", "Network", "Critical", "Open", "Test User", "Unassigned", old, old))
    response = client.get("/?sla=overdue")
    assert response.status_code == 200
    assert b"Old urgent request" in response.data
    assert b"Past Response Target" in response.data
    assert b"Response target" in response.data

def test_ticket_create_and_csrf_protection(client):
    data = {"title": "Laptop setup", "description": "Prepare a managed device", "category": "Onboarding",
            "priority": "Medium", "requester": "Victor", "assigned_to": "", "csrf_token": csrf(client, "/ticket/new")}
    response = client.post("/ticket/new", data={key: value for key, value in data.items() if key != "csrf_token"})
    assert response.status_code == 400
    response = client.post("/ticket/new", data=data)
    assert response.status_code == 302
    assert b"Laptop setup" in client.get("/").data

def test_status_update_sets_resolved_time_and_comments_need_csrf(client):
    ticket_id = 1
    response = client.post(f"/ticket/{ticket_id}/update", data={"status": "Resolved", "priority": "High", "assigned_to": "Victor"})
    assert response.status_code == 400
    token = csrf(client, f"/ticket/{ticket_id}")
    response = client.post(f"/ticket/{ticket_id}/update", data={"csrf_token": token, "status": "Resolved", "priority": "High", "assigned_to": "Victor"})
    assert response.status_code == 302
    with module.get_db() as db:
        assert db.execute("SELECT resolved_at FROM tickets WHERE id=?", (ticket_id,)).fetchone()[0]

def test_csv_export_quotes_spreadsheet_formulas(client):
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    with module.get_db() as db:
        db.execute("INSERT INTO tickets (title,description,category,priority,status,requester,assigned_to,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
                   ("=2+2", "Description", "General", "Low", "Open", "@someone", "Unassigned", now, now))
    response = client.get("/tickets.csv")
    assert response.status_code == 200
    assert response.mimetype == "text/csv"
    assert b"'=2+2" in response.data
    assert b"'@someone" in response.data
