# DD ERP

DD ERP is a small ERP and CRM for a repair workshop. It tracks spare parts and stock movements, keeps customers, deals and tasks, and connects the two: marking a deal as won issues its parts from stock.

![Dashboard](docs/dashboard.png)

A live copy runs at [dd-erp.darwins.space](https://dd-erp.darwins.space). Press "Continue as demo user" to get in. Its data is reset every night.

## Features

- Stock: parts catalog, receipts and issues, low stock warning, full movement history. An issue is rejected when there are not enough units.
- Customers with notes, deals and tasks on one page.
- Deals as a board or a list. A deal can carry parts; winning it issues them from stock in the same transaction, and a shortage stops the whole operation.
- Tasks with due dates and overdue highlighting.
- Dashboard with stock, pipeline and task summaries.
- Sign-in, registration, one-click demo account, profile and password settings.
- Workspace settings: company name, currency symbol, low stock threshold.
- Sidebar navigation, a tab bar that keeps the pages you opened, light and dark theme.

## Run locally

Requires Python 3.11 or later. Run the following from the repository root.

Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m flask --app app run
```

macOS or Linux:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m flask --app app run
```

Open [http://127.0.0.1:5000](http://127.0.0.1:5000). The app creates its SQLite database in `instance/` on first use.

## Demo walkthrough

Sign in with "Continue as demo user" and open **Stock**.

![Stock page after the walkthrough](docs/screenshot.png)

| # | Action | Expected result |
|---|--------|-----------------|
| 1 | Add the part `SCR-610`, "Phone screen" | It appears in the stock list with 0 on hand |
| 2 | Receive 10 units | 10 on hand, the history shows `+10` |
| 3 | Issue 2 units | 8 on hand, the history shows `-2` |
| 4 | Try to issue 9 units | The app displays an error, 8 on hand, the history still has two entries |
| 5 | Stop the app and start it again | 8 on hand and both entries are still there |

Then open **Deals**.

![Deals board in the dark theme](docs/deals.png)

| # | Action | Expected result |
|---|--------|-----------------|
| 6 | Open "Monthly battery restock" and press "Mark as won" | The deal is closed, `BAT-400` drops from 12 to 6, the history shows `-6` linked to the deal |
| 7 | Open "Charging ports, bulk order", set the quantity of `PRT-0C1` to 30 and press "Mark as won" | The app displays an error naming the part, the deal stays open and the stock is unchanged |

Steps 6 and 7 use the sample data from the next section.

## Demo catalog

`demo_parts.json` contains four made-up phone parts to start with. Its entries use a unique part code, a name, and optional opening stock.

```json
[
  {"sku": "SCR-01", "name": "Phone screen", "stock": 10},
  {"sku": "CBL-01", "name": "Charging cable"}
]
```

To load the catalog on Windows:

```powershell
.\.venv\Scripts\python.exe -m flask --app app seed-demo demo_parts.json
```

On macOS or Linux, use `.venv/bin/python` in the same command. Opening stock defaults to zero. Non-zero opening stock is recorded as a receipt. The import skips existing part codes, so running it again leaves their stock and history intact.

To add sample customers, deals and tasks, run the same command with `seed-crm` instead of `seed-demo demo_parts.json`. It only fills an empty CRM.

## Tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

On macOS or Linux, use `.venv/bin/python`. The tests use temporary databases.

## How it works

- `app.py` creates the Flask app, requires sign-in for every page and holds the import commands.
- `db.py` defines the SQLite schema. `inventory.py`, `pipeline.py`, `contacts.py` and `accounts.py` hold the rules for stock, deals, customers and tasks, and users.
- `views/` has one blueprint per section. They only read the form, call the rules and render a page.
- A stock update and its history entry are committed in one transaction. Winning a deal runs in one transaction too, so either every part is issued or nothing changes.
- Passwords are stored as hashes. The session key is generated on first start and kept next to the database in `instance/`.
- `templates/` and `static/` contain the HTML, CSS and a small script for the theme and the tab bar.
