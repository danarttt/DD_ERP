import json
import sqlite3
from pathlib import Path

import click
from flask import Flask, g, redirect, render_template, request, url_for

from inventory import add_part, open_database, record_movement, validate_part


def parse_whole_number(text):
    # int() also accepts "1_0", "+5" and non-ASCII digits, so check the text first.
    if text and len(text) <= 19 and text.isascii() and text.isdigit():
        return int(text)
    return None


def create_app(config=None):
    app = Flask(__name__)
    app.config.from_mapping(DATABASE=Path(app.instance_path) / "inventory.sqlite3")
    if config is not None:
        app.config.update(config)

    @app.teardown_appcontext
    def close_database(error):
        db = g.pop("db", None)
        if db is not None:
            db.close()

    def get_database():
        if "db" not in g:
            path = Path(app.config["DATABASE"])
            path.parent.mkdir(parents=True, exist_ok=True)
            g.db = open_database(path)
        return g.db

    def show_inventory(error=None, form=None):
        db = get_database()
        parts = db.execute("SELECT id, sku, name, stock FROM parts ORDER BY sku").fetchall()
        movements = db.execute("""
            SELECT parts.sku, parts.name, movements.quantity, movements.created_at
            FROM movements JOIN parts ON parts.id = movements.part_id
            ORDER BY movements.id DESC
        """).fetchall()
        return render_template(
            "inventory.html", parts=parts, movements=movements, error=error, form=form or {}
        ), 400 if error else 200

    @app.get("/")
    def index():
        return show_inventory()

    @app.post("/parts")
    def create_part():
        try:
            sku, name = validate_part(request.form.get("sku", ""), request.form.get("name", ""))
            db = get_database()
            with db:
                add_part(db, sku, name)
        except ValueError as error:
            return show_inventory(str(error), request.form)
        except sqlite3.IntegrityError as error:
            if error.sqlite_errorname != "SQLITE_CONSTRAINT_UNIQUE":
                raise
            return show_inventory("A part with this code already exists.", request.form)
        return redirect(url_for("index"), code=303)

    @app.post("/movements")
    def create_movement():
        direction = request.form.get("direction")
        if direction not in {"in", "out"}:
            return show_inventory("Choose a movement type.", request.form)
        part_id = parse_whole_number(request.form.get("part_id"))
        if part_id is None or not 1 <= part_id <= 2**63 - 1:
            return show_inventory("Choose an existing part.", request.form)
        quantity = parse_whole_number(request.form.get("quantity"))
        if quantity is None or not 1 <= quantity <= 1_000_000:
            return show_inventory("Enter a whole quantity between 1 and 1,000,000.", request.form)

        db = get_database()
        try:
            with db:
                record_movement(db, part_id, quantity if direction == "in" else -quantity)
        except ValueError as error:
            return show_inventory(str(error), request.form)
        return redirect(url_for("index"), code=303)

    @app.cli.command("seed-demo")
    @click.argument("source", type=click.Path(exists=True, dir_okay=False, path_type=Path))
    def seed_demo(source):
        """Load demo parts from a JSON file, skipping existing part codes."""
        try:
            rows = json.loads(source.read_text(encoding="utf-8-sig"))
            if not isinstance(rows, list):
                raise ValueError("Expected a JSON list of parts.")
            db = get_database()
            added = 0
            with db:
                seen = set()
                for number, row in enumerate(rows, start=1):
                    try:
                        if not isinstance(row, dict) or row.keys() - {"sku", "name", "stock"}:
                            raise ValueError("Use sku, name and optional stock fields.")
                        sku, name = validate_part(row.get("sku"), row.get("name"))
                        stock = row.get("stock", 0)
                        if type(stock) is not int or not 0 <= stock <= 1_000_000:
                            raise ValueError("Opening stock must be a whole number from 0 to 1,000,000.")
                        if sku in seen:
                            raise ValueError(f"Duplicate part code {sku}.")
                        seen.add(sku)
                    except ValueError as error:
                        raise ValueError(f"Row {number}: {error}") from error

                    existing = db.execute(
                        "INSERT INTO parts (sku, name) VALUES (?, ?) ON CONFLICT(sku) DO NOTHING "
                        "RETURNING id", (sku, name)
                    ).fetchone()
                    if existing is not None:
                        if stock:
                            record_movement(db, existing["id"], stock)
                        added += 1
        except RecursionError as error:
            raise click.ClickException("The JSON file is nested too deeply.") from error
        except (OSError, ValueError) as error:
            raise click.ClickException(str(error)) from error
        click.echo(f"Added {added} part(s). Skipped {len(rows) - added} existing part(s).")

    return app
