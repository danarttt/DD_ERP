# DD ERP

DD ERP is a small inventory app for a repair workshop. It tracks spare parts, stock on hand, and stock movements. Each issue checks that enough units are available before updating inventory.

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

A live copy runs at [dd-erp.darwins.space](https://dd-erp.darwins.space). Its data is reset every night.

![Current stock and movement history after the walkthrough](docs/screenshot.png)

| # | Action | Expected result |
|---|--------|-----------------|
| 1 | Add the part `SCR-610`, "Phone screen" | It appears in the stock list with 0 on hand |
| 2 | Receive 10 units | 10 on hand, the history shows `+10` |
| 3 | Issue 2 units | 8 on hand, the history shows `-2` |
| 4 | Try to issue 9 units | The app displays an error, 8 on hand, the history still has two entries |
| 5 | Stop the app and start it again | 8 on hand and both entries are still there |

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

## Tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

On macOS or Linux, use `.venv/bin/python`. The tests use temporary databases.

## How it works

- `app.py` handles HTML forms and the demo import command.
- `inventory.py` defines the SQLite schema and stock rules. The stock update and movement history entry are committed in one transaction.
- `templates/` and `static/` contain the HTML and CSS.
