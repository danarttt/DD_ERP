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

## Quick demo

1. Add a part with an unused code. Its starting stock is zero.
2. Receive 10 units, then issue 2. The available quantity is 8.
3. Try to issue 9. The app displays an error. The available quantity stays at 8, and the failed issue is absent from the movement history.

## Demo catalog

`demo_parts.json` contains the demo catalog. Its entries use a unique part code, a name, and optional opening stock.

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
