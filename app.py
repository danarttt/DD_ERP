import json
import os
import secrets
from datetime import date
from pathlib import Path

import click
from flask import Flask, g, redirect, render_template, request, session, url_for

import crm
import demo
from db import close_db, get_db, get_settings
from inventory import record_movement, validate_part
from views import auth, customers, dashboard, deals, inventory, settings, tasks

PUBLIC_ENDPOINTS = {"auth.login", "auth.demo", "auth.register", "static"}


def load_secret_key(directory):
    """Read the session key stored next to the database, creating it on first use."""
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "secret_key"
    if not path.exists():
        draft = directory / f"secret_key.{os.getpid()}"
        draft.write_text(secrets.token_hex(32), encoding="ascii")
        try:
            # A hard link fails if another worker has already created the file.
            os.link(draft, path)
        except FileExistsError:
            pass
        finally:
            draft.unlink()
    return path.read_text(encoding="ascii")


def create_app(config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        DATABASE=Path(app.instance_path) / "inventory.sqlite3",
        SESSION_COOKIE_SAMESITE="Lax",
    )
    if config is not None:
        app.config.update(config)
    if not app.config.get("SECRET_KEY"):
        app.config["SECRET_KEY"] = load_secret_key(Path(app.config["DATABASE"]).parent)

    app.teardown_appcontext(close_db)
    for module in (auth, dashboard, customers, deals, tasks, inventory, settings):
        app.register_blueprint(module.bp)

    @app.before_request
    def require_sign_in():
        g.user = None
        user_id = session.get("user_id")
        if user_id is not None:
            g.user = get_db().execute(
                "SELECT id, email, name FROM users WHERE id = ?", (user_id,)
            ).fetchone()
            if g.user is None:
                session.clear()
        if g.user is None and request.endpoint not in PUBLIC_ENDPOINTS:
            target = request.full_path.rstrip("?") if request.method == "GET" else None
            return redirect(url_for("auth.login", next=target))

    @app.context_processor
    def template_globals():
        workspace = get_settings(get_db())
        return {
            "current_user": g.get("user"),
            "workspace": workspace,
            "stages": crm.STAGES,
            "stage_labels": crm.STAGE_LABELS,
            "today": date.today().isoformat(),
            "money": lambda amount: f"{workspace['currency']}{amount:,}",
        }

    @app.errorhandler(404)
    def not_found(error):
        return render_template("not_found.html"), 404

    @app.cli.command("seed-demo")
    @click.argument("source", type=click.Path(exists=True, dir_okay=False, path_type=Path))
    def seed_demo(source):
        """Load demo parts from a JSON file, skipping existing part codes."""
        try:
            rows = json.loads(source.read_text(encoding="utf-8-sig"))
            if not isinstance(rows, list):
                raise ValueError("Expected a JSON list of parts.")
            db = get_db()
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

    @app.cli.command("seed-crm")
    def seed_crm():
        """Add sample customers, deals and tasks to an empty CRM."""
        db = get_db()
        with db:
            added = demo.load_crm_demo(db)
        click.echo("Added sample CRM data." if added else "The CRM already has customers, nothing added.")

    return app
