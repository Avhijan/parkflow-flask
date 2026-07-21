# ParkFlow — Smart Parking Management System

A web-based smart parking system built with Flask that lets drivers find and
reserve parking spots in real time, lets parking lot operators manage their
lots, and lets administrators configure and oversee the whole platform.

This implementation is adapted for a Nepal / Kathmandu Valley context
(Thamel, Patan, Tribhuvan International Airport) with Nepali-language UI and
NPR currency, but the underlying structure follows a standard Software
Requirement Specification (SRS) for a smart parking platform and can be
re-themed for any city or language.

---

## 1. Problem Statement

Finding parking in dense urban areas is inefficient for everyone involved:

- **Drivers** waste time and fuel circling blocks looking for an open spot,
  with no way to check availability, price, or reserve a space in advance.
- **Parking lot operators** manage availability, pricing, and reservations
  manually (or not at all), making it hard to track occupancy or revenue.
- **City/urban administrators** lack a centralized way to configure pricing
  policy, manage accounts across many lots, or control who has access to
  what.

There is no single system that connects these three groups in real time —
drivers need visibility into supply, operators need tools to manage that
supply, and administrators need oversight of the whole network.

## 2. Objectives

1. Allow **drivers** to search for parking by location and price, reserve a
   spot in advance, get directions to it, and pay for it — all in one flow.
2. Allow **parking lot operators** to manage the availability and price of
   their own spots, and to approve, modify, or cancel driver reservations.
3. Allow **administrators** to manage user accounts across all roles,
   configure system-wide settings (pricing defaults, geofencing), and
   control role-based access.
4. Keep every party informed automatically via notifications tied to key
   events (reservation requested/approved/rejected, payment confirmed).
5. Provide operators and administrators with basic analytics — occupancy
   rate, reservation status breakdown, and revenue — to support
   decision-making.
6. Deliver all of the above as a working, demonstrable web application with
   no external paid services required to run it locally.

## 3. Scope

This project implements the **functional requirements** for the three
actors that directly use the software day-to-day:

- Drivers
- Parking Lot Operators
- Administrators

The source SRS also defines two supporting actors — **Maintenance Staff**
(equipment monitoring, issue reporting, maintenance scheduling) and
**Local Government / City Officials** (regulatory compliance, data sharing
for urban planning, audit trails). These are largely backend/reporting
concerns rather than interactive end-user flows, so they are out of scope
for this version's UI. The `User.role` field and route structure are
designed so a `maintenance` or `official` role could be added later
following the same pattern as the `operator` role.

Non-functional requirements from the SRS (response time, 24/7 availability,
99.99% uptime, WCAG 2.0 AA accessibility, audit trails, etc.) describe
production-grade targets; this project is a functional prototype and does
not claim to meet those thresholds, though the architecture (stateless
Flask routes, a real relational schema) does not preclude scaling toward
them.

## 4. Actors & Functional Requirements

### 4.1 Drivers
| Req | Feature | Implemented as |
|-----|---------|-----------------|
| R1 | Register an account with personal & vehicle details | `/register` |
| R2 | Log in with email/password | `/login` |
| R3 | Search parking spots by location & price | `/driver/search` |
| R4 | Reserve a spot for a given date/time | `/driver/reserve/<id>` |
| R5 | Get navigation/directions to the reserved spot | `/driver/navigate` |
| R6 | Pay for a reservation | `/driver/payments` |
| R7 | Receive booking/payment notifications | `/driver/notifications` |

### 4.2 Parking Lot Operators
| Req | Feature | Implemented as |
|-----|---------|-----------------|
| R1 | Manage spot availability & pricing | `/operator/spots` |
| R2 | View, approve, modify, and cancel reservations | `/operator/reservations` |
| R3 | Track revenue from reservations | `/operator/revenue` |
| R4 | View usage/analytics reports | `/operator/reports` |

### 4.3 Administrators
| Req | Feature | Implemented as |
|-----|---------|-----------------|
| R1 | Add, modify, and disable user accounts | `/admin/users` |
| R2 | Configure system settings (pricing, geofencing) | `/admin/config` |
| R3 | Define roles and permissions (access control) | `/admin/access` |
| R4 | Manage security aspects (hashed passwords, session auth) | throughout `app.py` |

## 5. Tech Stack

- **Backend:** Python, Flask, Flask-SQLAlchemy
- **Database:** SQLite (file-based, zero setup — swappable for
  PostgreSQL/MySQL by changing `SQLALCHEMY_DATABASE_URI`)
- **Auth:** Server-side sessions (`flask.session`) with hashed passwords
  (`werkzeug.security`)
- **Frontend:** Server-rendered Jinja2 templates, plain HTML forms — no
  JavaScript framework required
- **Styling:** A single shared CSS file using CSS custom properties for
  theming

## 6. Setup & Running Locally

```bash
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

Then open **http://127.0.0.1:5000** in a browser.

A SQLite database (`parkflow.db`) is created and seeded automatically the
first time the app runs — three parking lots, nine spots, and one demo
account per role.

To reset all data: stop the server, delete `parkflow.db`, and restart.

## 7. Demo Accounts

| Role     | Email                       | Password     |
|----------|------------------------------|--------------|
| Driver   | driver@parkflow.com.np       | driver123    |
| Operator | operator@parkflow.com.np     | operator123  |
| Operator | operator2@parkflow.com.np    | operator123  |
| Admin    | admin@parkflow.com.np        | admin123     |

New drivers can also self-register from the login screen.

## 8. Project Structure
app.py Flask app: models, auth, all routes, seed data
templates/ Jinja2 templates (server-rendered pages)
static/style.css Shared design system
parkflow.db SQLite database (created on first run)

## 9. Design Decisions & Limitations

- **Dates use the Gregorian calendar** because HTML's native `<input
  type="date">` picker is Gregorian; a Bikram Sambat calendar could be
  layered on top with a JS date-conversion library if needed.
- **An admin cannot disable their own account, or the last remaining
  active admin account**, to prevent accidental lockout.
- **No production hardening**: the built-in Flask dev server, a fixed
  `SECRET_KEY`, and SQLite are fine for local development/demo but should
  be replaced (WSGI server, environment-based secrets, a production
  database) before any real deployment.
- **Maintenance Staff and City Official** roles from the source SRS are
  not implemented in the UI (see Scope, above).

## 10. Possible Next Steps

- Add the Maintenance Staff and City Official roles/dashboards
- Bikram Sambat calendar support for date pickers
- Real payment gateway integration (eSewa/Khalti API) instead of a mock form
- Email/SMS delivery for notifications instead of in-app only
- Map-based visual search instead of text/price filters
- Automated test suite (the routes were manually smoke-tested end-to-end)