# 🎫 IT Helpdesk Dashboard

A small local ticketing demo built with Python and Flask. It lets you practice common service desk workflows: creating, assigning, updating, and resolving support tickets.

> **Portfolio project:** IT support workflows · Google IT Support Professional Certificate · CS50 Harvard  
> **Stack:** Python · Flask · SQLite · HTML/CSS  
> **Demo:** Local Flask app with sample tickets (see below)

---

> This app is a local portfolio demo with no user accounts. Use fictional data only and keep it on your own machine; do not expose it to a network.

## 📸 Features

- **Dashboard** with live metrics: total tickets, open, in progress, resolved, high-priority count
- **Create tickets** with title, description, category, priority, requester, and assignment
- **Ticket detail view** with status updates, priority changes, reassignment, and threaded comments
- **Filter & search** by status, priority, category, or free-text search
- **Priority-sorted queue** — Critical and High tickets always surface first
- **Response targets** — illustrative priority-based timers, overdue metric, and overdue filter
- **CSV export** — export the filtered ticket list for practice reporting
- **REST API endpoint** `/api/metrics` returning JSON stats for integration
- **Sample data** pre-loaded on first run — ready to demo immediately

---

## 🚀 Quick Start

```bash
# 1. Clone the repo
git clone https://github.com/victorvallecillo/it-helpdesk-dashboard.git
cd it-helpdesk-dashboard

# 2. Install dependency
pip install flask

# 3. Run
python app.py

# 4. Open http://localhost:5000
```

The database and sample tickets are created automatically on first run. Set `FLASK_SECRET_KEY` if you want a consistent session key between restarts; otherwise a temporary local key is generated. POST forms include CSRF protection. The response targets are practice examples (Critical 4h, High 8h, Medium 24h, Low 72h), not contractual SLAs.

---

## 🗂️ Ticket Categories

| Category | Use Case |
|---|---|
| Hardware | Laptop, printer, peripheral issues |
| Software | App crashes, licence issues, updates |
| Network | VPN, Wi-Fi, connectivity problems |
| Access | Password resets, permission issues, lockouts |
| Onboarding | New user setup — AD, M365, device provisioning |
| Email | Outlook, Exchange, sync issues |

## 🎯 Priority Levels

| Priority | Example target* | Example |
|---|---|---|
| Critical | Immediate | Server down, data breach |
| High | Same day | Multiple users affected, VPN down |
| Medium | Next business day | Single user issue |
| Low | This week | Cosmetic issue, low-impact request |



*Targets are illustrative only. The app tracks elapsed time against these demo values; it does not pause timers for business hours or holidays.*

---

## Practice ticket scenarios

Try these with the sample data. They are practice examples, not real support tickets.

### Outlook sign-in problem · Access / Medium

Note the app, device, error, and time. Verify the user, check the account and sign-in record, then confirm they can get in before closing the ticket.

### New starter can't open Outlook · Onboarding / Medium

Record the start date and requested access. Check the account, group and licence assignment, mailbox, and managed device if there is one. If provisioning is still pending, say what is outstanding and who will follow up.

### VPN unavailable for several users · Network / High

Record how many people are affected, where they are, and when the problem started. Check whether the issue is shared, keep users updated, and escalate to the network owner. Close after access is restored and confirmed.

---

## 🔌 API

```bash
# Get ticket stats as JSON
curl http://localhost:5000/api/metrics
```

```json
{
  "by_status":   { "Open": 5, "In Progress": 2, "Resolved": 1 },
  "by_priority": { "High": 3, "Medium": 3, "Low": 2 },
  "by_category": { "Hardware": 2, "Network": 1, "Access": 2, "Software": 2, "Onboarding": 1 }
}
```

---

## 🏗️ Project Structure

```
it-helpdesk-dashboard/
├── app.py                  # Flask app — routes, DB logic, API
├── helpdesk.db             # SQLite database (auto-created)
├── templates/
│   ├── index.html          # Main dashboard
│   ├── ticket.html         # Ticket detail + update + comments
│   └── new_ticket.html     # Create ticket form
└── README.md
```

---

## 💡 Design Decisions

**Why SQLite?** It keeps setup simple for a local demo. The database is one file and is created automatically on first run.

**Why no JavaScript framework?** Kept deliberately simple to focus on the IT workflow logic rather than frontend complexity. The UI is clean enough to demo professionally without React overhead.

**Why a REST API endpoint?** Real helpdesk tools expose metrics APIs for integration with monitoring dashboards (Grafana, Power BI). Adding `/api/metrics` demonstrates awareness of real enterprise integration patterns.

---

## 🔮 Possible Extensions

- Email notifications on ticket creation / status change (smtplib)
- User authentication (Flask-Login)
- Integration with Microsoft Teams webhook for alerts

---

*Built as part of an IT portfolio alongside [Microsoft 365 Admin Lab](https://github.com/victorvallecillo/m365-admin-lab).*

## Tests

Run `python -m pip install Flask pytest` and `python -m pytest -q`. The tests cover ticket creation, CSRF checks, status changes, overdue targets, and safe CSV output. GitHub Actions runs these checks on pushes and pull requests.
