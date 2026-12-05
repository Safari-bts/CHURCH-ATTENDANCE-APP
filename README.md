# Church Attendance App

A web app for recording attendance at church services, with logins, charts and Excel export.

**Live app: https://church-attendance-app-nci3.onrender.com**

## Using the app

1. Open the [live app](https://church-attendance-app-nci3.onrender.com) and sign in with the account your admin gave you.
2. **Record:** choose the date and service, enter the number of males, females and children, and submit. The total is added up for you.
3. **Records:** see every service recorded, with totals. Use the search box to filter.
4. **Insights:** charts of weekly attendance, who attends, and the average for each service.
5. **Export:** download all records as an Excel file from the Records page.

Use the moon/sun button at the top to switch between dark and light mode.

On Render's free plan the app goes to sleep when nobody is using it, so the first visit after a quiet period can take up to a minute to load.

### Roles

| | Usher | Admin |
| --- | :---: | :---: |
| Record attendance, view records and charts, export | ✓ | ✓ |
| Edit and delete records | | ✓ |
| Add users | | ✓ |

When a record is edited, the app keeps who first recorded it and also shows who edited it.

## Deploying to Render

The live app runs on Render with a PostgreSQL database. Pushing to the `main` branch on GitHub deploys a new version automatically.

The web service needs these environment variables (**Environment** tab on Render):

| Variable | Value |
| --- | --- |
| `DATABASE_URL` | The PostgreSQL database's **Internal Database URL** |
| `SECRET_KEY` | A long random string, e.g. from `python3 -c "import secrets; print(secrets.token_hex(32))"` |
| `ADMIN_USERNAME` | Username for the first admin |
| `ADMIN_PASSWORD` | A strong password for the first admin |

`ADMIN_USERNAME` and `ADMIN_PASSWORD` are only used to create the first admin when the database has no users. Changing them later does not change existing accounts.

## Running on your own computer (for development)

You only need this to work on the code. Use Python 3.12 or 3.13.

```bash
git clone https://github.com/Safari-bts/CHURCH-ATTENDANCE-APP
cd CHURCH-ATTENDANCE-APP
python3.12 -m venv venv
source venv/bin/activate        # Windows: .\venv\Scripts\activate
pip install -r requirements.txt

export ADMIN_USERNAME=admin
export ADMIN_PASSWORD='choose-a-password'
flask run
```

Then open the address `flask run` prints (usually `http://127.0.0.1:5000`). On your own computer the data is saved in `instance/attendance.db`, separate from the live app's data.

## Built with

*   **Flask**, **Flask-SQLAlchemy** and **Flask-WTF**: web framework, database and form protection
*   **PostgreSQL** (live) / **SQLite** (development): data storage
*   **Bootstrap** and **Chart.js**: design and charts
*   **pandas** and **openpyxl**: Excel export
*   **gunicorn**: production web server
