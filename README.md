# CHURCH ATTENDANCE APP

A simple Flask application for recording church service attendance, with user logins, charts and Excel export.

## Features

*   **Logins with roles:** Admins and ushers. Only admins can add users and edit or delete records.
*   **Attendance tracking:** Record males, females and children for each service.
*   **Charts:** Weekly attendance as a bar chart.
*   **Excel export:** Download all records as an `.xlsx` file.

## Running locally

1. Clone the repository:

    ```bash
    git clone https://github.com/Safari-bts/CHURCH-ATTENDANCE-APP
    cd CHURCH-ATTENDANCE-APP
    ```

2. Create and activate a virtual environment. Use Python 3.12 or 3.13 (pandas has no ready-made build for newer versions yet):

    ```bash
    python3.12 -m venv venv
    source venv/bin/activate        # Windows: .\venv\Scripts\activate
    ```

3. Install dependencies:

    ```bash
    pip install -r requirements.txt
    ```

4. Create the first admin and run the app:

    ```bash
    export ADMIN_USERNAME=admin
    export ADMIN_PASSWORD='choose-a-strong-password'
    flask run
    ```

    Open `http://127.0.0.1:5000/` and log in. Add other users from the **Add User** page.

Locally, data is stored in a SQLite file at `instance/attendance.db`, so you don't need a database server.

## Deploying to Render

1. Create a **PostgreSQL** database on Render.
2. On the web service's **Environment** tab, set:

    | Variable | Value |
    | --- | --- |
    | `DATABASE_URL` | The database's **Internal Database URL** |
    | `SECRET_KEY` | A long random string, e.g. from `python3 -c "import secrets; print(secrets.token_hex(32))"` |
    | `ADMIN_USERNAME` | Username for the first admin |
    | `ADMIN_PASSWORD` | A strong password for the first admin |

3. Deploy. The app creates its tables on startup.

`ADMIN_USERNAME` and `ADMIN_PASSWORD` are only used when the database has no users yet. Changing them later does not change existing accounts.

## Moving from the old JSON files

Earlier versions stored data in `users.json` and `attendance.json`. When the app starts with an empty database, it imports these files if they exist (plain-text passwords are hashed during import). After that the JSON files are ignored.

## Technologies used

*   **Flask** and **Flask-SQLAlchemy**: web framework and database access
*   **PostgreSQL** (production) / **SQLite** (local): data storage
*   **Bootstrap** and **Chart.js**: page styling and charts
*   **pandas** and **openpyxl**: Excel export
*   **gunicorn**: production web server
