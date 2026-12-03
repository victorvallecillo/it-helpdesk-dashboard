"""
app.py — IT Helpdesk Dashboard
Author: Victor Vallecillo

A lightweight IT helpdesk ticketing system built with Flask and SQLite.
Features: create/update/close tickets, priority levels, assignment,
dashboard metrics, and filtering.

Usage:
    pip install flask
    python app.py
    Open http://localhost:5000
"""

from flask import Flask, render_template, request, redirect, url_for, jsonify, flash, abort, Response, session
from datetime import datetime, timedelta
import csv
import hmac
import io
import secrets
import sqlite3
import os

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY") or secrets.token_hex(32)
app.config.update(
    MAX_CONTENT_LENGTH=16 * 1024,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "0") == "1",
)
DB_PATH = os.environ.get("HELPDESK_DB", os.path.join(os.path.dirname(__file__), "helpdesk.db"))
SLA_HOURS = {"Critical": 4, "High": 8, "Medium": 24, "Low": 72}

@app.before_request
def protect_state_changes():
    if request.method == "POST":
        expected = session.get("csrf_token", "")
        provided = request.form.get("csrf_token", "") or request.headers.get("X-CSRF-Token", "")
        if not expected or not provided or not hmac.compare_digest(expected, provided):
            abort(400, description="The form expired. Reload the page and try again.")

@app.context_processor
def csrf_context():
    def csrf_token():
        token = session.get("csrf_token")
        if token is None:
            token = secrets.token_urlsafe(32)
            session["csrf_token"] = token
        return token
    return {"csrf_token": csrf_token}

CATEGORIES = {"Hardware", "Software", "Network", "Access", "Onboarding", "Email", "General"}
PRIORITIES = {"Low", "Medium", "High", "Critical"}
STATUSES = {"Open", "In Progress", "Resolved", "Closed"}

# ─── Database ────────────────────────────────────────────────────────────────

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def init_db():
    with get_db() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS tickets (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            title       TEXT NOT NULL,
            description TEXT NOT NULL,
            category    TEXT NOT NULL DEFAULT 'General',
            priority    TEXT NOT NULL DEFAULT 'Medium',
            status      TEXT NOT NULL DEFAULT 'Open',
            requester   TEXT NOT NULL,
            assigned_to TEXT DEFAULT 'Unassigned',
            created_at  TEXT NOT NULL,
            updated_at  TEXT NOT NULL,
            resolved_at TEXT
        );

        CREATE TABLE IF NOT EXISTS comments (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            ticket_id  INTEGER NOT NULL,
            author     TEXT NOT NULL,
            body       TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (ticket_id) REFERENCES tickets(id)
        );
        """)

        # Seed sample data if empty
        count = db.execute("SELECT COUNT(*) FROM tickets").fetchone()[0]
        if count == 0:
            now = datetime.now().strftime("%Y-%m-%d %H:%M")
            sample_tickets = [
                ("Laptop won't boot after Windows Update", "User reports laptop stuck on spinning circle after last night's update. No BSOD.", "Hardware", "High", "Open", "Alice Johnson", "Victor V.", now, now, None),
                ("Outlook not syncing emails", "Emails not syncing since this morning. Other Office apps working fine.", "Software", "Medium", "In Progress", "Bob Martinez", "Victor V.", now, now, None),
                ("New user onboarding - Sarah Weber", "Create AD account, assign M365 licence, configure laptop, add to Sales group.", "Onboarding", "High", "Open", "HR Dept", "Unassigned", now, now, None),
                ("VPN connection dropping frequently", "VPN drops every 20-30 minutes. Affects 3 users in remote office.", "Network", "High", "In Progress", "Thomas Müller", "Victor V.", now, now, None),
                ("Printer offline in Meeting Room B", "Printer shows offline in Windows. Physical device has no error lights.", "Hardware", "Low", "Open", "Reception", "Unassigned", now, now, None),
                ("Request: Adobe Acrobat licence", "Finance team needs Acrobat Pro for PDF editing. Approval from manager attached.", "Software", "Medium", "Open", "Finance Dept", "Unassigned", now, now, None),
                ("Password reset - locked account", "User locked out after 5 failed attempts. Needs immediate reset.", "Access", "High", "Resolved", "Carlos Ruiz", "Victor V.", now, now, now),
                ("SharePoint permissions not working", "User cannot access the Q1 Reports folder despite being in the correct group.", "Access", "Medium", "Resolved", "Alice Johnson", "Victor V.", now, now, now),
            ]
            db.executemany("""INSERT INTO tickets
                (title, description, category, priority, status, requester, assigned_to, created_at, updated_at, resolved_at)
                VALUES (?,?,?,?,?,?,?,?,?,?)""", sample_tickets)
            db.commit()

# ─── Routes ──────────────────────────────────────────────────────────────────

def ticket_due_at(ticket):
    try:
        created = datetime.strptime(ticket["created_at"], "%Y-%m-%d %H:%M")
    except (ValueError, TypeError):
        return None
    return created + timedelta(hours=SLA_HOURS.get(ticket["priority"], 24))

def filter_query(args):
    status_filter = args.get("status", "")
    priority_filter = args.get("priority", "")
    category_filter = args.get("category", "")
    search = args.get("q", "").strip()[:100]
    if status_filter not in STATUSES:
        status_filter = ""
    if priority_filter not in PRIORITIES:
        priority_filter = ""
    if category_filter not in CATEGORIES:
        category_filter = ""
    query = "SELECT * FROM tickets WHERE 1=1"
    params = []
    if status_filter:
        query += " AND status = ?"
        params.append(status_filter)
    if priority_filter:
        query += " AND priority = ?"
        params.append(priority_filter)
    if category_filter:
        query += " AND category = ?"
        params.append(category_filter)
    if search:
        query += " AND (title LIKE ? OR requester LIKE ? OR description LIKE ?)"
        params.extend([f"%{search}%"] * 3)
    query += " ORDER BY CASE priority WHEN 'Critical' THEN 1 WHEN 'High' THEN 2 WHEN 'Medium' THEN 3 ELSE 4 END, created_at DESC"
    return query, params, {"status": status_filter, "priority": priority_filter, "category": category_filter, "q": search}

def enrich_tickets(tickets, now=None):
    now = now or datetime.now()
    result = []
    for ticket in tickets:
        item = dict(ticket)
        due = ticket_due_at(item)
        active = item["status"] not in ("Resolved", "Closed")
        item["sla_due"] = due.strftime("%Y-%m-%d %H:%M") if due else "Unknown"
        item["sla_overdue"] = bool(active and due and now > due)
        result.append(item)
    return result

@app.route("/")
def index():
    db = get_db()
    query, params, filters = filter_query(request.args)
    tickets = enrich_tickets(db.execute(query, params).fetchall())
    sla_filter = request.args.get("sla", "")
    if sla_filter == "overdue":
        tickets = [ticket for ticket in tickets if ticket["sla_overdue"]]
    metrics = {
        "total": db.execute("SELECT COUNT(*) FROM tickets").fetchone()[0],
        "open": db.execute("SELECT COUNT(*) FROM tickets WHERE status='Open'").fetchone()[0],
        "in_progress": db.execute("SELECT COUNT(*) FROM tickets WHERE status='In Progress'").fetchone()[0],
        "resolved": db.execute("SELECT COUNT(*) FROM tickets WHERE status='Resolved'").fetchone()[0],
        "high": db.execute("SELECT COUNT(*) FROM tickets WHERE priority IN ('High','Critical') AND status NOT IN ('Resolved','Closed')").fetchone()[0],
        "overdue": sum(ticket["sla_overdue"] for ticket in enrich_tickets(db.execute("SELECT * FROM tickets WHERE status NOT IN ('Resolved','Closed')").fetchall())),
    }
    categories = sorted(r[0] for r in db.execute("SELECT DISTINCT category FROM tickets").fetchall())
    db.close()
    return render_template("index.html", tickets=tickets, metrics=metrics, categories=categories, filters=filters, sla_filter=sla_filter)

@app.route("/tickets.csv")
def export_tickets():
    db = get_db()
    query, params, _ = filter_query(request.args)
    tickets = db.execute(query, params).fetchall()
    db.close()
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["ID", "Title", "Category", "Priority", "Status", "Requester", "Assigned To", "Created", "SLA Due", "SLA Overdue"])
    for ticket in enrich_tickets(tickets):
        values = [ticket["id"], ticket["title"], ticket["category"], ticket["priority"], ticket["status"], ticket["requester"], ticket["assigned_to"], ticket["created_at"], ticket["sla_due"], "Yes" if ticket["sla_overdue"] else "No"]
        safe_values = [f"'{value}" if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")) else value for value in values]
        writer.writerow(safe_values)
    return Response(output.getvalue(), mimetype="text/csv", headers={"Content-Disposition": "attachment; filename=helpdesk-tickets.csv"})

@app.route("/ticket/new", methods=["GET", "POST"])
def new_ticket():
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        category = request.form.get("category", "")
        priority = request.form.get("priority", "")
        requester = request.form.get("requester", "").strip()
        assigned_to = request.form.get("assigned_to", "").strip() or "Unassigned"

        if (
            not title or len(title) > 120
            or not description or len(description) > 2000
            or not requester or len(requester) > 100
            or len(assigned_to) > 100
            or category not in CATEGORIES
            or priority not in PRIORITIES
        ):
            flash("Check the required fields, text lengths, category, and priority.", "danger")
            return redirect(url_for("new_ticket"))

        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        db = get_db()
        db.execute("""INSERT INTO tickets
            (title, description, category, priority, status, requester, assigned_to, created_at, updated_at)
            VALUES (?,?,?,?,?,?,?,?,?)""", (
            title, description, category, priority, "Open",
            requester, assigned_to, now, now
        ))
        db.commit()
        flash("Ticket created successfully.", "success")
        return redirect(url_for("index"))
    return render_template("new_ticket.html")

@app.route("/ticket/<int:ticket_id>")
def view_ticket(ticket_id):
    db = get_db()
    ticket   = db.execute("SELECT * FROM tickets WHERE id=?", (ticket_id,)).fetchone()
    comments = db.execute("SELECT * FROM comments WHERE ticket_id=? ORDER BY created_at, id", (ticket_id,)).fetchall()
    if not ticket:
        flash("Ticket not found.", "danger")
        return redirect(url_for("index"))
    ticket = enrich_tickets([ticket])[0]
    return render_template("ticket.html", ticket=ticket, comments=comments)

@app.route("/ticket/<int:ticket_id>/update", methods=["POST"])
def update_ticket(ticket_id):
    db = get_db()
    ticket = db.execute(
        "SELECT id, status, resolved_at FROM tickets WHERE id=?", (ticket_id,)
    ).fetchone()
    if not ticket:
        flash("Ticket not found.", "danger")
        return redirect(url_for("index"))

    new_status = request.form.get("status", "")
    priority = request.form.get("priority", "")
    assigned_to = request.form.get("assigned_to", "").strip() or "Unassigned"
    if new_status not in STATUSES or priority not in PRIORITIES or len(assigned_to) > 100:
        flash("Choose a valid status and priority, and keep the assignee under 100 characters.", "danger")
        return redirect(url_for("view_ticket", ticket_id=ticket_id))

    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    if new_status in {"Resolved", "Closed"}:
        resolved_at = ticket["resolved_at"] or now
    else:
        resolved_at = None
    db.execute("""UPDATE tickets SET
        status=?, priority=?, assigned_to=?, updated_at=?, resolved_at=?
        WHERE id=?""", (
        new_status, priority, assigned_to, now, resolved_at, ticket_id
    ))
    db.commit()
    flash("Ticket updated.", "success")
    return redirect(url_for("view_ticket", ticket_id=ticket_id))

@app.route("/ticket/<int:ticket_id>/comment", methods=["POST"])
def add_comment(ticket_id):
    db = get_db()
    ticket = db.execute("SELECT id FROM tickets WHERE id=?", (ticket_id,)).fetchone()
    if not ticket:
        flash("Ticket not found.", "danger")
        return redirect(url_for("index"))

    author = request.form.get("author", "").strip()
    body = request.form.get("body", "").strip()
    if not author or len(author) > 100 or not body or len(body) > 2000:
        flash("Enter your name and a comment of up to 2,000 characters.", "danger")
        return redirect(url_for("view_ticket", ticket_id=ticket_id))

    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    db.execute(
        "INSERT INTO comments (ticket_id, author, body, created_at) VALUES (?,?,?,?)",
        (ticket_id, author, body, now),
    )
    db.execute("UPDATE tickets SET updated_at=? WHERE id=?", (now, ticket_id))
    db.commit()
    return redirect(url_for("view_ticket", ticket_id=ticket_id))

@app.route("/api/metrics")
def api_metrics():
    """JSON endpoint for dashboard stats — useful for future integrations."""
    db = get_db()
    by_status   = {r[0]: r[1] for r in db.execute("SELECT status, COUNT(*) FROM tickets GROUP BY status").fetchall()}
    by_priority = {r[0]: r[1] for r in db.execute("SELECT priority, COUNT(*) FROM tickets GROUP BY priority").fetchall()}
    by_category = {r[0]: r[1] for r in db.execute("SELECT category, COUNT(*) FROM tickets GROUP BY category").fetchall()}
    return jsonify({"by_status": by_status, "by_priority": by_priority, "by_category": by_category})

# ─── Run ─────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    init_db()
    print("\n  IT Helpdesk Dashboard")
    print("  Running at http://localhost:5000\n")
    app.run(host="127.0.0.1", debug=False, port=5000)
