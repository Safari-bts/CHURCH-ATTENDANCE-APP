from flask import Flask, render_template, request, redirect, url_for, session, flash, send_file
from flask_sqlalchemy import SQLAlchemy
from flask_wtf.csrf import CSRFProtect, CSRFError
from sqlalchemy import inspect, text
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, date
from collections import defaultdict
import io
import json
import os
import secrets

app = Flask(__name__)

# The secret key signs session cookies. It must be secret and stable,
# so it comes from the environment (set SECRET_KEY on Render).
app.secret_key = os.environ.get("SECRET_KEY")
if not app.secret_key:
    app.secret_key = secrets.token_hex(32)
    print("WARNING: SECRET_KEY is not set; using a random key. "
          "Everyone will be logged out whenever the app restarts.")


def database_url():
    """DATABASE_URL from the environment (Render Postgres), else a local SQLite file."""
    url = os.environ.get("DATABASE_URL")
    if not url:
        return "sqlite:///" + os.path.join(app.instance_path, "attendance.db")
    # SQLAlchemy needs the dialect spelled out to use the psycopg 3 driver.
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


os.makedirs(app.instance_path, exist_ok=True)
app.config["SQLALCHEMY_DATABASE_URI"] = database_url()
app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {"pool_pre_ping": True}
db = SQLAlchemy(app)

# Every POST form must include {{ csrf_token() }}, so other websites
# can't submit forms (like delete) on a logged-in user's behalf.
csrf = CSRFProtect(app)

# Old JSON files, imported into the database the first time it is empty.
LEGACY_DATA_FILE = "attendance.json"
LEGACY_USERS_FILE = "users.json"

SERVICES = [
    "Wednesday Evening Service",
    "Friday Revival Service",
    "Sunday First Service",
    "Sunday Second Service",
]

# Prefixes of hashes produced by werkzeug's generate_password_hash.
HASH_PREFIXES = ("scrypt:", "pbkdf2:")


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="usher")


class Attendance(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    date = db.Column(db.Date, nullable=False, index=True)
    service = db.Column(db.String(100), nullable=False)
    males = db.Column(db.Integer, nullable=False, default=0)
    females = db.Column(db.Integer, nullable=False, default=0)
    children = db.Column(db.Integer, nullable=False, default=0)
    recorded_by = db.Column(db.String(80), nullable=False)
    timestamp = db.Column(db.DateTime, nullable=False)
    edited_by = db.Column(db.String(80), nullable=True)
    edited_at = db.Column(db.DateTime, nullable=True)

    @property
    def total(self):
        return self.males + self.females + self.children


def now():
    return datetime.now().replace(microsecond=0)


def import_legacy_data():
    """Fill an empty database from the old JSON files, or the admin env vars."""
    if User.query.first() is None:
        if os.path.exists(LEGACY_USERS_FILE):
            with open(LEGACY_USERS_FILE) as f:
                for u in json.load(f):
                    password = u["password"]
                    if not password.startswith(HASH_PREFIXES):
                        password = generate_password_hash(password)
                    db.session.add(User(username=u["username"], password_hash=password, role=u["role"]))
            print(f"Imported users from {LEGACY_USERS_FILE}.")
        else:
            admin_user = os.environ.get("ADMIN_USERNAME")
            admin_password = os.environ.get("ADMIN_PASSWORD")
            if admin_user and admin_password:
                db.session.add(User(username=admin_user,
                                    password_hash=generate_password_hash(admin_password),
                                    role="admin"))
                print(f"Created admin user {admin_user!r} from ADMIN_USERNAME.")
            else:
                print("WARNING: no users exist. Set ADMIN_USERNAME and ADMIN_PASSWORD "
                      "to create the first admin.")

    if Attendance.query.first() is None and os.path.exists(LEGACY_DATA_FILE):
        try:
            with open(LEGACY_DATA_FILE) as f:
                records = json.load(f)
        except json.JSONDecodeError:
            records = []
        for r in records:
            db.session.add(Attendance(
                date=datetime.strptime(r["date"], "%Y-%m-%d").date(),
                service=r["service"],
                males=r["males"],
                females=r["females"],
                children=r["children"],
                recorded_by=r.get("recorded_by", "unknown"),
                timestamp=datetime.strptime(r["timestamp"], "%Y-%m-%d %H:%M:%S"),
            ))
        print(f"Imported {len(records)} attendance records from {LEGACY_DATA_FILE}.")

    db.session.commit()


def add_missing_columns():
    """create_all() doesn't add new columns to tables that already exist,
    so add the ones introduced after the first release."""
    existing = {c["name"] for c in inspect(db.engine).get_columns("attendance")}
    new_columns = {"edited_by": "VARCHAR(80)", "edited_at": "TIMESTAMP"}
    with db.engine.begin() as conn:
        for name, sql_type in new_columns.items():
            if name not in existing:
                conn.execute(text(f"ALTER TABLE attendance ADD COLUMN {name} {sql_type}"))
                print(f"Added column attendance.{name}.")


with app.app_context():
    db.create_all()
    add_missing_columns()
    import_legacy_data()


@app.errorhandler(CSRFError)
def handle_csrf_error(error):
    flash("Your form expired. Please try again.", "warning")
    return redirect(request.referrer or url_for("index"))


def parse_attendance_form(form):
    """Validate the attendance form. Returns (fields, error_message)."""
    try:
        service_date = datetime.strptime(form.get("date", "").strip(), "%Y-%m-%d").date()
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

    return {"date": service_date, "service": service, **counts}, None


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "")
        password = request.form.get("password", "")

        user = User.query.filter_by(username=username).first()
        if user and check_password_hash(user.password_hash, password):
            session["user"] = user.username
            session["role"] = user.role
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

        if User.query.filter_by(username=username).first():
            flash("Username already exists.", "warning")
            return redirect(url_for("register"))

        db.session.add(User(username=username, password_hash=generate_password_hash(password), role=role))
        db.session.commit()
        flash("New user registered successfully!", "success")
        return redirect(url_for("register"))

    users = User.query.order_by(User.role, User.username).all()
    return render_template("register.html", users=users)


@app.route("/", methods=["GET", "POST"])
def index():
    if "user" not in session:
        return redirect(url_for("login"))

    if request.method == "POST":
        fields, error = parse_attendance_form(request.form)
        if error:
            flash(error, "danger")
            return redirect(url_for("index"))

        db.session.add(Attendance(**fields, recorded_by=session["user"], timestamp=now()))
        db.session.commit()
        flash("Attendance recorded successfully!", "success")
        return redirect(url_for("index"))

    all_records = Attendance.query.all()
    stats = {
        "count": len(all_records),
        "overall": sum(r.total for r in all_records),
        "latest": max(all_records, key=lambda r: (r.date, r.id), default=None),
    }
    return render_template("index.html", services=SERVICES, stats=stats)


@app.route("/records")
def records():
    if "user" not in session:
        return redirect(url_for("login"))

    data = Attendance.query.order_by(Attendance.date, Attendance.id).all()
    totals = {
        "males": sum(r.males for r in data),
        "females": sum(r.females for r in data),
        "children": sum(r.children for r in data),
        "overall": sum(r.total for r in data),
    }
    return render_template("records.html", records=data, totals=totals)


@app.route("/edit/<int:record_id>", methods=["GET", "POST"])
def edit(record_id):
    if "user" not in session or session.get("role") != "admin":
        flash("You are not authorized to edit records.", "danger")
        return redirect(url_for("records"))

    record = db.session.get(Attendance, record_id)
    if record is None:
        flash("That record no longer exists.", "warning")
        return redirect(url_for("records"))

    if request.method == "POST":
        fields, error = parse_attendance_form(request.form)
        if error:
            flash(error, "danger")
            return redirect(url_for("edit", record_id=record_id))

        for key, value in fields.items():
            setattr(record, key, value)
        # Keep who first recorded it; note who changed it.
        record.edited_by = session["user"]
        record.edited_at = now()
        db.session.commit()
        flash("Attendance updated successfully!", "info")
        return redirect(url_for("records"))

    return render_template("edit.html", record=record, record_id=record_id, services=SERVICES)


@app.route("/delete/<int:record_id>", methods=["POST"])
def delete(record_id):
    if "user" not in session or session.get("role") != "admin":
        flash("You are not authorized to delete records.", "danger")
        return redirect(url_for("records"))

    record = db.session.get(Attendance, record_id)
    if record is not None:
        db.session.delete(record)
        db.session.commit()
        flash("Record deleted successfully.", "warning")
    return redirect(url_for("records"))


@app.route("/export")
def export():
    if "user" not in session:
        return redirect(url_for("login"))

    data = Attendance.query.order_by(Attendance.date, Attendance.id).all()
    if not data:
        flash("No data to export", "warning")
        return redirect(url_for("records"))

    import pandas as pd  # only needed here; keeps app startup light

    df = pd.DataFrame([{
        "date": r.date.isoformat(),
        "service": r.service,
        "males": r.males,
        "females": r.females,
        "children": r.children,
        "total": r.total,
        "recorded_by": r.recorded_by,
        "timestamp": r.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
        "edited_by": r.edited_by or "",
        "edited_at": r.edited_at.strftime("%Y-%m-%d %H:%M:%S") if r.edited_at else "",
    } for r in data])

    # Build the file in memory so simultaneous exports can't clash.
    buffer = io.BytesIO()
    df.to_excel(buffer, index=False)
    buffer.seek(0)
    return send_file(buffer, as_attachment=True,
                     download_name=f"attendance_{date.today().isoformat()}.xlsx",
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@app.route("/chart")
def chart():
    if "user" not in session:
        return redirect(url_for("login"))

    week_data = defaultdict(lambda: {"males": 0, "females": 0, "children": 0})
    service_totals = defaultdict(list)
    for record in Attendance.query.all():
        service_totals[record.service].append(record.total)
        year, week, _ = record.date.isocalendar()
        week_data[(year, week)]["males"] += record.males
        week_data[(year, week)]["females"] += record.females
        week_data[(year, week)]["children"] += record.children

    # Group by (year, week) so the same week number in different years stays separate.
    keys = sorted(week_data)
    weeks = [f"{year} W{week:02d}" for year, week in keys]
    male_counts = [week_data[k]["males"] for k in keys]
    female_counts = [week_data[k]["females"] for k in keys]
    children_counts = [week_data[k]["children"] for k in keys]

    # Average attendance per service, in the usual order of the week.
    service_names = [s for s in SERVICES if s in service_totals]
    service_names += sorted(s for s in service_totals if s not in SERVICES)
    service_averages = [round(sum(service_totals[s]) / len(service_totals[s])) for s in service_names]

    return render_template("chart.html", weeks=weeks, males=male_counts, females=female_counts,
                           children=children_counts, service_names=service_names,
                           service_averages=service_averages)


if __name__ == "__main__":
    app.run(debug=True)
