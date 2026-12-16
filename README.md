# Seatwise · Real-time seat reservations

**v1.0 · Complete portfolio release**

Python · FastAPI · SQLite · REST · Server-Sent Events · transaction design

Two people click the last seat. A single database transaction decides who gets it, and both screens update without a manual refresh.

![Seatwise running with fictional data](examples/dashboard.png)

## Verified local output

In a local HTTP test, 20 requests competed for seats C5 and C6. Exactly one hold succeeded and 19 returned HTTP 409. The winner confirmed both seats for ₹1,300. The sample theatre takes no payment.

[Actual API output](examples/result.json) · [Confirmation and saved booking](examples/confirmed.png) · [Mobile layout](examples/mobile.png)

## Start on Windows

The launcher looks for 64-bit Python 3.11, 3.12, 3.13 or 3.14. It prefers 3.12 among registered installations. If it cannot find a usable runtime, it offers to install Python 3.12 for your user via WinGet when available. Extract the project into a writable folder. Double-click **start.bat**. The first launch installs dependencies from the internet. Once the terminal shows that the server has started, open **[http://127.0.0.1:8101](http://127.0.0.1:8101)**. Leave that window open and press Ctrl+C when finished.

If an old .venv is unusable, the launcher keeps it and uses .venv-win instead. Substitute that name in the test commands if needed.

For manual setup, run `py --list` and replace `-3.12` below with an installed compatible version, such as `-3.13`. If you have no launcher, use the full path to the installed python.exe. Open PowerShell in this folder. No activation script is required.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe serve.py
```

On macOS or Linux, use a Python 3.12 virtual environment.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python serve.py
```

The normal local server listens on loopback. The [interactive API explorer](http://127.0.0.1:8101/docs) is available in local mode. FastAPI's interactive docs may need an internet connection for their assets. The main UI uses local files.

## Try the workflow

1. Use a new database. Open the page in a normal window and a private window to create two different visitor IDs.
2. Pick **C5** and **C6** in the first window. Click **Hold seats**. The total is ₹1,300 and the two-minute timer starts. The second window sees both seats as held.
3. Release the hold and watch the seats return to inventory. Hold again, then confirm. Reload the first window to see the saved receipt.
4. Try a different seat and wait two minutes. The database uses the server clock to decide expiry. A confirmation arriving at or after expiry fails.

## Run the checks

Run these commands with the virtual environment active. In Windows PowerShell you can replace `python` with `.\.venv\Scripts\python.exe`.

```bash
python -m unittest -v
python smoke.py
```

The suite contains 8 automated tests. The smoke script starts a temporary server with production authentication on a free loopback port and removes its temporary database on exit. It checks an unauthenticated request, an authenticated request, disabled documentation and the main workflow. It does not contact external providers.

[Test output](examples/tests.txt) · [Production-mode check](examples/production-check.txt) · [OpenAPI schema](docs/openapi.json)

## Engineering notes

- [Architecture, database, complexity and API examples](docs/DESIGN.md)
- [Deployment, configuration and recovery](docs/DEPLOYMENT.md)
- `app/main.py` defines routes. `app/web.py` handles storage and request boundaries. `app/static/` contains the browser interface.
- `requirements.txt` lists direct dependencies with version ranges. `requirements.lock` records the exact packages used for the Linux Python 3.12 test run.
- Estimated independent build effort at 12 hours per week is **36 hours · 3 weeks**. This is a planning estimate. No historical employment dates or live customer usage are implied.

## Scope

- The first run creates 23 fictional confirmed seats. Set `SEED_SHOW=0` **before starting with an empty data directory** to begin with all 72 seats free.
- Visitor IDs are random UUIDv4 values stored in local browser storage. The server stores a digest. Clearing browser storage loses access to that visitor's receipts.
- This version supports a single show and no payments, refunds or user accounts. Use a new `DATA_DIR` for another clean demonstration.

The production configuration was exercised locally. This repository contains no public deployment, private credentials or customer data.
