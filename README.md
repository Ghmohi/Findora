# Findora — College Lost and Found Management System

Findora is a web-based College Lost and Found Management System built with Python, Flask, SQLite, and responsive HTML/CSS/JavaScript. It enables students to report lost and found belongings, search campus listings, submit ownership claims, and track recovery progress, while giving administrators centralized oversight over users, items, and claim verification.

---

## Problem Statement

On college campuses, lost items such as ID cards, electronics, keys, bags, and books are often reported across disconnected notice boards, social media groups, or physical offices. Finders lack a structured way to return items securely, and owners struggle to verify and recover their belongings without a centralized, moderated system.

---

## Objectives

- Provide a centralized campus portal for reporting lost and found belongings.
- Enable fast, multi-criteria searching and filtering across campus listings.
- Enforce verified ownership claims through administrator review and remarks.
- Protect user data, file uploads, and role-restricted actions with strong backend security.
- Deliver a clean, responsive interface usable on desktop, tablet, and mobile devices.

---

## Main Features

### Student Features
- **Authentication & Profile**: Secure registration, login, logout, profile editing (name, optional student ID & department), and password updates.
- **Student Dashboard**: Real-time summary counts (reported lost items, reported found items, active listings, submitted claims), recent reports, recent claim activity, and recent campus listings.
- **Item Reporting & Management**: Report lost or found items with category, description, location, date, and optional image upload (PNG, JPG, JPEG, GIF, WEBP up to 5 MB). Edit or delete eligible active reports.
- **Browse & Search**: Backend SQL search by item name/description combined with filters for category, Lost/Found type, location, status, and newest/oldest sorting.
- **Ownership Claims**: Submit verification claims on eligible found items (with duplicate-claim and self-claim prevention) and track status (`Pending`, `Approved`, `Rejected`) alongside administrator remarks.

### Administrator Features
- **Overview Dashboard**: Real-time counts for total users, students, administrators, total/lost/found items, and pending/approved/rejected claims.
- **Claim Verification**: Review claimant details and ownership explanations, add remarks, approve claims (automatically marking the item `Recovered` and rejecting competing pending claims), or reject claims (returning the item to `Found` if no other pending claims remain).
- **Item Moderation**: Search and filter all campus items, manually update item status across all five statuses (`Lost`, `Found`, `Claim Pending`, `Recovered`, `Closed`), and safely delete duplicate or inappropriate listings.
- **User Management**: Search registered users by name or email, inspect roles, registration dates, and activity counts, and delete student accounts safely without risking administrator accounts.

---

## Technology Stack

- **Backend**: Python, Flask, Flask Blueprints (`auth`, `items`, `claims`, `admin`), SQLite, Werkzeug Security, Flask Sessions
- **Frontend**: HTML5, CSS3, Vanilla JavaScript, Jinja2 Templates
- **Database**: SQLite (`findora.db`) with foreign keys, constraints, and indexes

---

## Project Structure

```text
Findora/
│
├── app.py                  # Flask application factory, CSRF protection, blueprint registration, error handlers
├── auth.py                 # Authentication blueprint (/register, /login, /logout, /profile, decorators)
├── items.py                # Items blueprint (/dashboard, /items, /report, /item/<id>, /my-reports)
├── claims.py               # Claims blueprint (/claim/<item_id>, /my-claims)
├── admin.py                # Admin blueprint (/admin, /admin/claims, /admin/items, /admin/users)
├── database.py             # SQLite connection helper, schema initialization, migrations, and constants
├── findora.db              # SQLite database file
├── requirements.txt        # Python dependencies
├── README.md               # Project documentation
│
├── static/
│   ├── css/
│   │   └── style.css       # Application stylesheet and responsive layout
│   ├── js/
│   │   └── main.js         # Client-side navigation toggle, upload preview, confirmations, char counter
│   └── uploads/            # Uploaded item images
│
└── templates/
    ├── base.html           # Shared layout, navigation bar, flash messages, footer
    ├── auth.html           # Login and student registration views
    ├── dashboard.html      # Student dashboard
    ├── items.html          # Browse and search items
    ├── item_detail.html    # Full item details and actions
    ├── report_item.html    # Create and edit item report form
    ├── my_reports.html     # Student's own reports
    ├── claim_item.html     # Ownership claim submission form
    ├── my_claims.html      # Student claim tracker
    ├── profile.html        # User profile and password settings
    ├── admin.html          # Admin overview dashboard
    ├── admin_claims.html   # Admin claim verification queue
    ├── admin_items.html    # Admin item moderation table
    ├── admin_users.html    # Admin user management table
    ├── 403.html            # Forbidden error page
    ├── 404.html            # Not found error page
    └── 500.html            # Internal server error page
```

---

## Database Description

`findora.db` uses SQLite with `PRAGMA foreign_keys = ON` and three core tables:

1. **`users`**: Stores registered users (`id`, `name`, `email`, `password` hash, `role` `'student'` or `'admin'`, `student_id`, `department`, `created_at`).
2. **`items`**: Stores lost and found listings (`id`, `user_id`, `item_name`, `category`, `description`, `location`, `item_date`, `item_type`, `image`, `status` in `['Lost', 'Found', 'Claim Pending', 'Recovered', 'Closed']`, `created_at`, `updated_at`).
3. **`claims`**: Stores ownership claims (`id`, `item_id`, `user_id`, `description`, `identifying_details`, `verification_info`, `status` in `['Pending', 'Approved', 'Rejected']`, `admin_remarks`, `reviewed_by`, `created_at`, `updated_at`), with a `UNIQUE (item_id, user_id)` constraint to prevent duplicate claims.

---

## Installation & Execution (Windows PowerShell)

### 1. Navigate to the Project Directory
```powershell
cd C:\Users\HIMA\Documents\Findora
```

### 2. Create and Activate a Virtual Environment
If a virtual environment (`venv`) does not already exist:
```powershell
python -m venv venv
```
Activate it in PowerShell:
```powershell
.\venv\Scripts\Activate.ps1
```

### 3. Install Dependencies
```powershell
pip install -r requirements.txt
```

### 4. Run the Application
```powershell
python app.py
```
The server starts locally at `http://127.0.0.1:5000/`.

*(Optional for production/custom secrets)*: Set a custom `SECRET_KEY` before running:
```powershell
$env:SECRET_KEY = "your-strong-random-secret-key"
python app.py
```

---

## Administrator Setup

- Public registration (`/register`) always creates accounts with the `student` role to prevent privilege escalation.
- If `findora.db` already contains an administrator account, log in directly at `/login` using that administrator's email and password.
- To promote or seed an administrator in a fresh environment, run a one-off Python snippet inside the activated virtual environment:
```powershell
python -c "from werkzeug.security import generate_password_hash; from database import get_db, init_db; init_db(); db = get_db(); db.execute('INSERT INTO users (name, email, password, role) VALUES (?, ?, ?, ?)', ('Admin', 'admin@college.edu', generate_password_hash('ChangeMe123!'), 'admin')); db.commit(); db.close()"
```

---

## Usage Instructions

### Student Usage
1. Register a student account at `/register` or log in at `/login`.
2. View your stats and recent activity on `/dashboard`.
3. Use **Report Lost Item** or **Report Found Item** (`/report`) to submit an item with an optional photo.
4. Search and filter listings on **Browse Items** (`/items`), then click **View Details** to inspect an item.
5. For eligible `Found` items reported by others, click **Submit Ownership Claim** (`/claim/<item_id>`) and provide detailed proof of ownership.
6. Track approval status and administrator remarks under **My Claims** (`/my-claims`).
7. Edit or delete your own active reports under **My Reports** (`/my-reports`), and update account details on **Profile** (`/profile`).

### Administrator Usage
1. Log in with an administrator account to access `/admin`.
2. Monitor real-time platform metrics and pending claims in **Overview** (`/admin`).
3. Verify ownership claims, enter remarks, and approve or reject requests in **Claims** (`/admin/claims`).
4. Search, filter, update item statuses (`Lost`, `Found`, `Claim Pending`, `Recovered`, `Closed`), or remove listings in **Items** (`/admin/items`).
5. Search users, review activity, and manage student accounts in **Users** (`/admin/users`).

---

## Security Features

- **Password Hashing**: Passwords hashed and verified via `werkzeug.security`.
- **CSRF Protection**: Per-session CSRF tokens validated on all `POST`/`PUT`/`PATCH`/`DELETE` requests.
- **Role-Based Access Control**: Backend `@login_required` and `@admin_required` decorators verify session state and live database user existence.
- **Ownership Verification**: Only report owners can edit/delete their eligible reports; admins cannot delete their own or other admin accounts.
- **SQL Injection Prevention**: Parameterized SQLite queries across all blueprints.
- **Secure File Uploads**: Extension allowlist (`png`, `jpg`, `jpeg`, `gif`, `webp`), 5 MB size cap, image magic-byte inspection, and UUID-randomized filenames stored inside `static/uploads/`.
- **Safe Session & Error Handling**: `HttpOnly` and `SameSite=Lax` session cookies, full session clearing on logout, generic login error messages, and styled `403`, `404`, `413`, and `500` handlers.
