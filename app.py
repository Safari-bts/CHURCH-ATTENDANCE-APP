from flask import Flask, render_template, request, redirect, url_for, session, flash, send_file
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
import pandas as pd
import json
import os
import secrets
from collections import defaultdict

app = Flask(__name__)

# The secret key signs session cookies. It must be secret and stable,
# so it comes from the environment (set SECRET_KEY on Render).
app.secret_key = os.environ.get("SECRET_KEY")
if not app.secret_key:
    app.secret_key = secrets.token_hex(32)
    print("WARNING: SECRET_KEY is not set; using a random key. "
          "Everyone will be logged out whenever the app restarts.")

DATA_FILE = 'attendance.json'
USERS_FILE = 'users.json'

SERVICES = [
    "Wednesday Evening Service",
    "Friday Revival Service",
    "Sunday First Service",
    "Sunday Second Service",
]

# Prefixes of hashes produced by werkzeug's generate_password_hash.
HASH_PREFIXES = ("scrypt:", "pbkdf2:")

def load_data():
    if not os.path.exists(DATA_FILE):
        return []
    try:
        with open(DATA_FILE, 'r') as f:
            return json.load(f)
    except json.JSONDecodeError:
        return []

def save_data(data):
    with open(DATA_FILE, 'w') as f:
        json.dump(data, f, indent=4)

def save_users(users):
    with open(USERS_FILE, "w") as f:
        json.dump(users, f, indent=4)

def load_users():
    if not os.path.exists(USERS_FILE):
        # First run: create the initial admin from environment variables.
        admin_user = os.environ.get("ADMIN_USERNAME")
        admin_password = os.environ.get("ADMIN_PASSWORD")
        if not (admin_user and admin_password):
            return []
        users = [{
            "username": admin_user,
            "password": generate_password_hash(admin_password),
            "role": "admin",
        }]
        save_users(users)
        return users

    with open(USERS_FILE) as f:
        users = json.load(f)

    # Hash any passwords still stored in plain text, and save them once,
    # so the file never keeps plain-text passwords and hashes are never re-hashed.
    changed = False
    for user in users:
        if not user["password"].startswith(HASH_PREFIXES):
            user["password"] = generate_password_hash(user["password"])
            changed = True
    if changed:
        save_users(users)
    return users

def parse_attendance_form(form):
    """Validate the attendance form. Returns (fields, error_message)."""
    date = form.get("date", "").strip()
    try:
        datetime.strptime(date, "%Y-%m-%d")
    except ValueError:
        return None, "Please enter a valid date."

    service = form.get("service", "")
    if service not in SERVICES:
        return None, "Please choose a valid service."

    counts = {}
    for field in ("males", "females", "children"):
        try:
            value = int(form.get(field, ""))
        except ValueError:
            return None, f"{field.capitalize()} must be a whole number."
        if value < 0:
            return None, f"{field.capitalize()} cannot be negative."
        counts[field] = value

    return {
        "date": date,
        "service": service,
        **counts,
        "total": sum(counts.values()),
    }, None

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]

        users = load_users()
        for user in users:
            if user["username"] == username and check_password_hash(user["password"], password):
                session["user"] = user["username"]
                session["role"] = user["role"]
                flash("Login successful!", "success")
                return redirect(url_for("index"))

        flash("Invalid username or password", "danger")
        return redirect(url_for("login"))

    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

@app.route("/register", methods=["GET", "POST"])
def register():
    if "user" not in session or session.get("role") != "admin":
        flash("Only admins can register new users.", "danger")
        return redirect(url_for("index"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        role = request.form.get("role", "")
        if not username or not password:
            flash("Username and password are required.", "danger")
            return redirect(url_for("register"))
        if role not in ("admin", "usher"):
            flash("Please choose a valid role.", "danger")
            return redirect(url_for("register"))

        users = load_users()
        if any(u["username"] == username for u in users):
            flash("Username already exists.", "warning")
            return redirect(url_for("register"))

        users.append({
            "username": username,
            "password": generate_password_hash(password),
            "role": role,
        })
        save_users(users)
        flash("New user registered successfully!", "success")
        return redirect(url_for("register"))

    return render_template("register.html")

@app.route("/", methods=["GET", "POST"])
def index():
    if "user" not in session:
        return redirect(url_for("login"))

    if request.method == "POST":
        fields, error = parse_attendance_form(request.form)
        if error:
            flash(error, "danger")
            return redirect(url_for("index"))

        data = load_data()
        data.append({
            **fields,
            "recorded_by": session["user"],
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        })
        save_data(data)
        flash("Attendance recorded successfully!", "success")
        return redirect(url_for("index"))

    return render_template("index.html", services=SERVICES)

@app.route("/records")
def records():
    if "user" not in session:
        return redirect(url_for("login"))

    data = load_data()
    totals = {
        "males": sum(d['males'] for d in data),
        "females": sum(d['females'] for d in data),
        "children": sum(d['children'] for d in data),
        "overall": sum(d['total'] for d in data)
    }
    return render_template("records.html", records=data, totals=totals)

@app.route("/edit/<int:record_id>", methods=["GET", "POST"])
def edit(record_id):
    if "user" not in session or session.get("role") != "admin":
        flash("You are not authorized to edit records.", "danger")
        return redirect(url_for("records"))

    data = load_data()
    if not 0 <= record_id < len(data):
        flash("That record no longer exists.", "warning")
        return redirect(url_for("records"))

    if request.method == "POST":
        fields, error = parse_attendance_form(request.form)
        if error:
            flash(error, "danger")
            return redirect(url_for("edit", record_id=record_id))

        data[record_id] = {
            **fields,
            "recorded_by": session["user"],
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }
        save_data(data)
        flash("Attendance updated successfully!", "info")
        return redirect(url_for("records"))

    return render_template("edit.html", record=data[record_id], record_id=record_id, services=SERVICES)

@app.route("/delete/<int:record_id>")
def delete(record_id):
    if "user" not in session or session.get("role") != "admin":
        flash("You are not authorized to delete records.", "danger")
        return redirect(url_for("records"))

    data = load_data()
    if 0 <= record_id < len(data):
        data.pop(record_id)
        save_data(data)
        flash("Record deleted successfully.", "warning")
    return redirect(url_for("records"))

@app.route("/export")
def export():
    if "user" not in session:
        return redirect(url_for("login"))

    data = load_data()
    if not data:
        flash("No data to export", "warning")
        return redirect(url_for("records"))

    df = pd.DataFrame(data)
    excel_file = "attendance_export.xlsx"
    df.to_excel(excel_file, index=False)
    return send_file(excel_file, as_attachment=True)

@app.route("/chart")
def chart():
    if "user" not in session:
        return redirect(url_for("login"))

    data = load_data()
    week_data = defaultdict(lambda: {"males": 0, "females": 0, "children": 0})

    for record in data:
        week = datetime.strptime(record["date"], "%Y-%m-%d").isocalendar()[1]
        week_data[week]["males"] += record["males"]
        week_data[week]["females"] += record["females"]
        week_data[week]["children"] += record["children"]

    weeks = sorted(week_data.keys())
    male_counts = [week_data[w]["males"] for w in weeks]
    female_counts = [week_data[w]["females"] for w in weeks]
    children_counts = [week_data[w]["children"] for w in weeks]

    return render_template("chart.html", weeks=weeks, males=male_counts, females=female_counts, children=children_counts)

if __name__ == "__main__":
    app.run(debug=True)
